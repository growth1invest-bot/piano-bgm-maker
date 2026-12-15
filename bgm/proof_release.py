"""Validate the saved release of an approved private proof against YouTube."""

from datetime import datetime, timezone


def check_visibility(yt, job, status):
    release = job.get("approved_release")
    if not release:
        yt.private_processed(status)
        return
    if (release.get("channel_id") != yt.expected or release.get("video_id") != job.get("video_id")
            or release.get("publish_at") != job.get("publish_at")
            or status.get("uploadStatus") != "processed"):
        raise RuntimeError("The approved release record does not match the verified video")
    when = datetime.fromisoformat(release["publish_at"])
    observed = status.get("publishAt")
    if status.get("privacyStatus") == "private":
        if observed and datetime.fromisoformat(observed.replace("Z", "+00:00")) == when:
            return
        if not observed and job["stage"] in {"verified", "paused"}:
            return
    if status.get("privacyStatus") == "public" and when <= datetime.now(timezone.utc):
        return
    raise RuntimeError("The approved proof has unexpected visibility or a different reservation")
