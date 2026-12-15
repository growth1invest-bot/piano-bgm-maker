"""YouTube OAuth, private-first upload and idempotent publishing."""

import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

DATA = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
REPORTING = "https://youtubereporting.googleapis.com/v1"
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
RETRYABLE = {408, 429, 500, 502, 503, 504}
CHUNK = 8*1024*1024
BGM_SCOPES = ("https://www.googleapis.com/auth/youtube.force-ssl",
              "https://www.googleapis.com/auth/yt-analytics.readonly")


def oauth_credentials(env):
    """Refresh the existing External client independently of the encryption key."""
    credentials = {
        "client_id": env.get("BGM_OAUTH_CLIENT_ID"),
        "client_secret": env.get("BGM_EXTERNAL_CLIENT_SECRET") or env.get("BGM_OAUTH_CLIENT_SECRET"),
        "refresh_token": env.get("BGM_OAUTH_REFRESH_TOKEN"),
    }
    if not all(credentials.values()):
        raise ValueError("Missing BGM OAuth secrets")
    return credentials


class APIError(RuntimeError):
    def __init__(self, operation, status, reason=""):
        self.status = status
        self.reason = reason
        super().__init__(f"YouTube API {operation}: HTTP {status} {reason}".strip())


class PlaylistPending(RuntimeError):
    """Playlist indexing or an uncertain write requires later reconciliation."""


def allowed_url(url, hosts):
    target = urlparse(url)
    if (target.scheme != "https" or target.netloc not in hosts or target.fragment
            or not target.path.startswith("/") or target.username):
        raise ValueError("Unexpected Google API URL")
    return url


def call(session, method, url, *, operation, expected=(200,), retry=True, **kwargs):
    for attempt in range(4 if retry else 1):
        try:
            response = session.request(method, url, timeout=(15, 90), allow_redirects=False, **kwargs)
        except requests.RequestException:
            if not retry or attempt == 3:
                raise APIError(operation, 0, "networkError") from None
        else:
            if response.status_code in expected:
                return response
            if response.status_code not in RETRYABLE or not retry or attempt == 3:
                reason = ""
                try:
                    body = response.json().get("error", {})
                    raw = body.get("errors", [{}])[0].get("reason", "") if isinstance(body, dict) else body
                    if isinstance(raw, str) and re.fullmatch(r"[A-Za-z0-9_]{1,80}", raw):
                        reason = raw
                except (ValueError, IndexError, AttributeError):
                    pass
                raise APIError(operation, response.status_code, reason)
        time.sleep(2**attempt)


class YouTube:
    def __init__(self, session, expected, excluded, *, handle=None):
        self.session = session
        if not CHANNEL_ID.fullmatch(excluded):
            raise ValueError("Set a valid excluded investment channel ID")
        if expected and (not CHANNEL_ID.fullmatch(expected) or expected == excluded):
            raise ValueError("Set two distinct, valid BGM and excluded investment channel IDs")
        if handle:
            rows = self.data("GET", "channels", params={"part": "id", "forHandle": handle})["items"]
            if len(rows) != 1:
                raise ValueError("The configured BGM handle did not resolve to exactly one channel")
            resolved = rows[0]["id"]
            if not CHANNEL_ID.fullmatch(resolved) or resolved == excluded or (expected and expected != resolved):
                raise ValueError("The configured BGM handle does not match the permitted channel ID")
            expected = resolved
        if not expected:
            raise ValueError("Missing dedicated BGM channel identity")
        self.expected = expected
        items = self.data("GET", "channels", params={"part": "snippet,contentDetails,statistics", "mine": "true"})["items"]
        if [item["id"] for item in items] != [expected]:
            raise ValueError("OAuth channel does not exactly match the dedicated BGM channel")
        self.channel = items[0]

    @classmethod
    def from_env(cls, *, handle=None):
        expected = os.environ.get("BGM_CHANNEL_ID", "")
        excluded = os.environ.get("BGM_EXCLUDED_CHANNEL_ID", "")
        credentials = oauth_credentials(os.environ)
        session = requests.Session()
        response = call(session, "POST", "https://oauth2.googleapis.com/token", operation="refresh",
                        data={**credentials, "grant_type": "refresh_token"})
        token = response.json()
        if handle and not set(BGM_SCOPES).issubset(token.get("scope", "").split()):
            raise ValueError("The OAuth grant must include the two BGM upload and Analytics scopes")
        session.headers["Authorization"] = "Bearer " + token["access_token"]
        return cls(session, expected, excluded, handle=handle)

    def data(self, method, path, retry=True, **kwargs):
        return call(self.session, method, f"{DATA}/{path}", operation=path,
                    expected=(200, 201), retry=retry, **kwargs).json()

    def pages(self, path, params, limit=20):
        params = params.copy()
        for _ in range(limit):
            data = self.data("GET", path, params=params)
            yield from data.get("items", [])
            token = data.get("nextPageToken")
            if not token:
                return
            params["pageToken"] = token
        raise RuntimeError(f"Pagination limit reached for {path}")

    def video(self, video_id):
        video = self.video_or_none(video_id)
        if video is None:
            raise ValueError("Video is missing or is outside the verified channel")
        return video

    def video_or_none(self, video_id):
        if not VIDEO_ID.fullmatch(video_id):
            raise ValueError("Invalid video ID")
        result = self.data("GET", "videos", params={"part": "snippet,status,processingDetails,contentDetails",
                                                  "id": video_id})["items"]
        if not result:
            return None
        if len(result) != 1 or result[0]["id"] != video_id or result[0]["snippet"]["channelId"] != self.expected:
            raise ValueError("Video is missing or is outside the verified channel")
        return result[0]

    def delete_private_proof(self, video_id, title):
        video = self.video(video_id)
        status = video["status"]
        if (video["snippet"]["title"] != title or status.get("privacyStatus") != "private"
                or status.get("publishAt")):
            raise RuntimeError("Only the identified unscheduled private proof can be deleted")
        call(self.session, "DELETE", f"{DATA}/videos", operation="delete private proof",
             expected=(204,), retry=False, params={"id": video_id})

    def find_upload(self, identifier):
        uploads = self.channel["contentDetails"]["relatedPlaylists"]["uploads"]
        marker = f"Production ID: {identifier}"
        for item in self.pages("playlistItems", {"part": "snippet", "playlistId": uploads,
                                                "maxResults": 50}):
            if marker in item["snippet"].get("description", "").splitlines():
                video_id = item["snippet"]["resourceId"]["videoId"]
                self.video(video_id)
                return video_id
        return None

    def other_publications(self, known):
        """Include manual publications on this dedicated channel in the shared window."""
        uploads = self.channel["contentDetails"]["relatedPlaylists"]["uploads"]
        ids = list(dict.fromkeys(row["contentDetails"]["videoId"] for row in self.pages(
            "playlistItems", {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}, limit=40)
                                 if row["contentDetails"]["videoId"] not in known))
        records = []
        for start in range(0, len(ids), 50):
            batch = ids[start:start+50]
            rows = self.data("GET", "videos", params={"part": "snippet,status", "id": ",".join(batch)})["items"]
            for row in rows:
                if row["id"] not in batch or row["snippet"]["channelId"] != self.expected:
                    raise RuntimeError("Publication inventory returned a different channel or video")
                status = row["status"]
                value = status.get("publishAt")
                if status["privacyStatus"] == "public":
                    value = row["snippet"]["publishedAt"]
                if value:
                    recorded = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    records.append({"publish_at": recorded.astimezone(timezone.utc).isoformat(), "stage": "external"})
        return records

    def private_upload(self, job, manifest, path, save):
        if job.get("video_id"):
            return self.video(job["video_id"])
        if job.get("upload_url"):
            try:
                complete, position = self.resume_status(job["upload_url"], job["upload_bytes"])
            except APIError as error:
                if error.status not in (404, 410):
                    raise
                found = self.find_upload(job["plan"]["identifier"])
                if not found:
                    raise RuntimeError("Upload session expired with an uncertain outcome; inspect private uploads") from None
                complete, position = {"id": found}, 0
        else:
            response = call(self.session, "POST", f"{UPLOAD}/videos", operation="videos.insert",
                            expected=(200, 201),
                            params={"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": "false"},
                            headers={"X-Upload-Content-Type": "video/mp4",
                                     "X-Upload-Content-Length": str(path.stat().st_size)},
                            json={"snippet": {key: manifest[key] for key in ("title", "description", "tags")} |
                                  {"categoryId": "10", "defaultLanguage": "en"},
                                  "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                             "containsSyntheticMedia": True}})
            job["upload_url"] = self.upload_url(response.headers["Location"])
            job["upload_bytes"] = path.stat().st_size
            job["upload_sha256"] = manifest["video_sha256"]
            save()
            complete, position = None, 0
        if complete is None:
            if manifest["video_sha256"] != job["upload_sha256"] or path.stat().st_size != job["upload_bytes"]:
                raise RuntimeError("Regenerated binary differs from the resumable upload; inspect the stored run")
            complete = self.upload_bytes(job["upload_url"], path, position)
        job["video_id"] = complete["id"]
        self.video(job["video_id"])
        for key in ("upload_url", "upload_bytes", "upload_sha256"):
            job.pop(key, None)
        save()
        return self.video(job["video_id"])

    @staticmethod
    def upload_url(url):
        return allowed_url(url, {"www.googleapis.com", "youtube.googleapis.com", "upload.youtube.com"})

    @staticmethod
    def position(response, size):
        field = response.headers.get("Range")
        if not field:
            return 0
        match = re.fullmatch(r"bytes=0-(\d+)", field)
        if match and 0 <= int(match[1]) < size:
            return int(match[1])+1
        raise RuntimeError("Invalid upload Range header")

    def resume_status(self, url, size):
        response = call(self.session, "PUT", self.upload_url(url), operation="upload status",
                        expected=(200, 201, 308), headers={"Content-Range": f"bytes */{size}"}, data=b"")
        if response.status_code in (200, 201):
            return response.json(), size
        return None, self.position(response, size)

    def upload_bytes(self, url, path, start):
        size = path.stat().st_size
        failures = 0
        with path.open("rb") as content:
            while start < size and failures < 4:
                content.seek(start)
                body = content.read(CHUNK)
                try:
                    response = call(self.session, "PUT", self.upload_url(url), operation="upload chunk",
                                    expected=(200, 201, 308), retry=False,
                                    headers={"Content-Type": "video/mp4",
                                             "Content-Range": f"bytes {start}-{start+len(body)-1}/{size}"},
                                    data=body)
                except APIError as error:
                    if error.status not in RETRYABLE | {0}:
                        raise
                    time.sleep(2**failures)
                    complete, next_position = self.resume_status(url, size)
                    if complete is not None:
                        return complete
                else:
                    if response.status_code in (200, 201):
                        return response.json()
                    next_position = self.position(response, size)
                failures = failures+1 if next_position <= start else 0
                start = next_position
        raise RuntimeError("Upload did not confirm completion; checkpoint retained")

    def wait_for_processing(self, video_id):
        for _ in range(25):
            video = self.video(video_id)
            processing = video.get("processingDetails", {}).get("processingStatus")
            upload = video["status"].get("uploadStatus")
            if upload in ("failed", "rejected", "deleted") or processing in ("terminated", "failed"):
                raise RuntimeError("YouTube rejected or failed to process the private upload")
            if processing == "succeeded" and upload == "processed":
                return video
            time.sleep(20)
        raise RuntimeError("YouTube processing remains pending; checkpoint retained")

    def set_thumbnail(self, video_id, path):
        self.video(video_id)
        call(self.session, "POST", f"{UPLOAD}/thumbnails/set", operation="thumbnails.set",
             params={"videoId": video_id, "uploadType": "media"},
             headers={"Content-Type": "image/jpeg"}, data=path.read_bytes())

    @staticmethod
    def playlist_transient(error):
        return (error.status in RETRYABLE | {0}
                or (error.status == 404 and error.reason == "playlistNotFound"))

    def playlist_read(self, read):
        for delay in (0, 1, 2, 4):
            if delay:
                time.sleep(delay)
            try:
                return read()
            except APIError as error:
                if not self.playlist_transient(error):
                    raise
        raise PlaylistPending("Playlist lookup temporarily unavailable")

    def owned_playlist(self, playlist, title):
        snippet = playlist["snippet"]
        if (snippet["channelId"] != self.expected or snippet["title"] != title
                or playlist["status"]["privacyStatus"] != "public"):
            raise RuntimeError("Playlist ownership, title or visibility mismatch")
        return playlist["id"]

    def playlist_by_title(self, title):
        rows = [row for row in self.pages("playlists", {"part": "snippet,status", "mine": "true", "maxResults": 50})
                if row["snippet"]["title"] == title]
        if len(rows) > 1:
            raise RuntimeError("Duplicate playlist title in the dedicated channel")
        return self.owned_playlist(rows[0], title) if rows else None

    def resolve_playlist(self, title, registry, save):
        record = registry.get(title)
        if record and record.get("id"):
            playlist_id = record["id"]
            def read():
                rows = self.data("GET", "playlists", retry=False, params={
                    "part": "snippet,status", "id": playlist_id})["items"]
                if not rows:
                    raise APIError("playlists", 404, "playlistNotFound")
                if len(rows) != 1 or rows[0]["id"] != playlist_id:
                    raise RuntimeError("Unexpected playlist lookup result")
                return self.owned_playlist(rows[0], title)
            return self.playlist_read(read)
        playlist_id = self.playlist_read(lambda: self.playlist_by_title(title))
        if not playlist_id:
            if record:
                raise PlaylistPending("Playlist creation result has not become visible")
            registry[title] = {"creating": True}
            save()
            try:
                row = self.data("POST", "playlists", retry=False, params={"part": "snippet,status"},
                                json={"snippet": {"title": title}, "status": {"privacyStatus": "public"}})
            except APIError as error:
                if not self.playlist_transient(error):
                    del registry[title]
                    save()
                    raise
                playlist_id = self.playlist_read(lambda: self.playlist_by_title(title))
                if not playlist_id:
                    raise PlaylistPending("Playlist creation result is uncertain") from None
            else:
                playlist_id = self.owned_playlist(row, title)
        registry[title] = {"id": playlist_id}
        save()
        return playlist_id

    def add_to_playlist(self, video_id, title, registry, job, save):
        self.video(video_id)
        playlist_id = self.resolve_playlist(title, registry, save)
        params = {"part": "snippet", "playlistId": playlist_id, "maxResults": 50}

        def contains():
            # Listing by playlist also works while the matching video is private.
            matches = []
            for row in self.pages("playlistItems", params):
                snippet = row["snippet"]
                if snippet["playlistId"] != playlist_id:
                    raise RuntimeError("Unexpected playlist membership")
                if snippet["resourceId"].get("videoId") == video_id:
                    matches.append(row)
            if len(matches) > 1:
                raise RuntimeError("Duplicate video entries in the dedicated playlist")
            return bool(matches)

        if self.playlist_read(contains):
            return playlist_id
        if job.get("playlist_insert_pending"):
            raise PlaylistPending("Playlist item write has not become visible")
        job["playlist_insert_pending"] = playlist_id
        save()
        try:
            self.data("POST", "playlistItems", retry=False, params={"part": "snippet"},
                      json={"snippet": {"playlistId": playlist_id,
                                        "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
        except APIError as error:
            uncertain = error.status == 0 or error.status == 408 or error.status >= 500
            if not uncertain:
                job.pop("playlist_insert_pending")
                save()
            if not self.playlist_transient(error) and error.reason != "videoAlreadyInPlaylist":
                raise
        if not self.playlist_read(contains):
            raise PlaylistPending("Playlist membership could not yet be confirmed")
        return playlist_id

    @staticmethod
    def private_processed(status):
        if (status.get("privacyStatus") != "private" or status.get("publishAt")
                or status.get("uploadStatus") != "processed"):
            raise RuntimeError("Disclosure requires an unscheduled, processed, private upload")

    @staticmethod
    def disclosure_confirmed(status, video_id, receipt):
        if "containsSyntheticMedia" in status:
            return status["containsSyntheticMedia"] is True
        return receipt == {"video_id": video_id, "confirmed_by": "videos.update"}

    def replace_private_status(self, video_id, current, **updates):
        # Omitted writable fields may be reset by videos.update.
        preserved = {name: current[name] for name in ("license", "embeddable", "publicStatsViewable",
                                                      "selfDeclaredMadeForKids") if name in current}
        return self.data("PUT", "videos", params={"part": "status"},
                         json={"id": video_id, "status": {
                             **preserved, "privacyStatus": "private", **updates}})

    def ensure_disclosure(self, video_id, receipt=None):
        status = self.video(video_id)["status"]
        if (status.get("privacyStatus") == "private" and status.get("uploadStatus") == "processed"
                and self.disclosure_confirmed(status, video_id, receipt)):
            return receipt
        self.private_processed(status)
        updated = self.replace_private_status(video_id, status, containsSyntheticMedia=True)
        observed = updated.get("status", {})
        if (updated.get("id") != video_id or observed.get("privacyStatus") != "private"
                or observed.get("publishAt") or observed.get("containsSyntheticMedia") is not True):
            raise RuntimeError("YouTube did not confirm the disclosure write. Check the private video in Studio.")
        after = self.video(video_id)["status"]
        self.private_processed(after)
        if "containsSyntheticMedia" in after and after["containsSyntheticMedia"] is not True:
            raise RuntimeError("YouTube returned a conflicting disclosure value. Check Studio.")
        return {"video_id": video_id, "confirmed_by": "videos.update"}

    def schedule(self, video_id, when, receipt=None):
        status = self.video(video_id)["status"]
        if not self.disclosure_confirmed(status, video_id, receipt):
            raise RuntimeError("Synthetic music disclosure is unconfirmed")
        existing = status.get("publishAt")
        if existing:
            parsed = datetime.fromisoformat(existing.replace("Z", "+00:00"))
            if parsed == when and status["privacyStatus"] == "private":
                return
        if existing or status["privacyStatus"] != "private" or when <= datetime.now(timezone.utc):
            raise RuntimeError("Video is not unscheduled and private, or the requested date passed")
        confirmed = self.replace_private_status(video_id, status, containsSyntheticMedia=True,
                                                publishAt=when.isoformat())
        observed = confirmed.get("status", {})
        value = observed.get("publishAt")
        if (confirmed.get("id") != video_id or observed.get("privacyStatus") != "private" or not value
                or observed.get("containsSyntheticMedia") is not True
                or datetime.fromisoformat(value.replace("Z", "+00:00")) != when):
            raise RuntimeError("YouTube did not confirm the scheduled date and disclosure")
