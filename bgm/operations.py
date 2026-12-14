"""GitHub Actions entry point for unattended production."""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .analytics import PACIFIC, collect, query, reporting
from .art import fingerprint, scene, thumbnail
from .editorial import THEMES, choose_duration, choose_theme, plan
from .media import render
from .music import MUSIC_VERSION, STYLES
from .piano import PIANOS, identify
from .profile import REPO, active_profile
from .state import State
from .youtube import VIDEO_ID, PlaylistPending, YouTube

DAYS = {0, 1, 3, 4, 5}  # Monday, Tuesday, Thursday, Friday and Saturday.
PUBLISH_HOUR = 10  # 19:00 JST.
PILOT_LIMIT = 20
TIME_BUDGET = 24*60  # Reserved GitHub-hosted runner minutes per calendar month.
RUN_MINUTES = 45


def summarize(message):
    print(message, flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(message+"\n\n")


def next_slot(now, records):
    occupied = {row.get("publish_at", "")[:10] for row in records if row.get("publish_at")}
    earliest = now+timedelta(hours=2)
    for offset in range(32):
        day = earliest+timedelta(days=offset)
        candidate = day.replace(hour=PUBLISH_HOUR, minute=0, second=0, microsecond=0)
        if candidate >= earliest and candidate.weekday() in DAYS and candidate.date().isoformat() not in occupied:
            return candidate
    raise RuntimeError("No unoccupied publication slot")


def reserve(state, now, run_key):
    usage = state.data["production_reservations"]
    month = now.strftime("%Y-%m")
    current = usage.setdefault(month, [])
    if run_key in current:
        return True
    if len(current)*RUN_MINUTES+RUN_MINUTES > TIME_BUDGET:
        return False
    current.append(run_key)
    for key in list(usage):
        if key != month:
            del usage[key]
    state.save()
    return True


def listening_profile(state, *, readonly=False):
    review = {"style": os.environ.get("BGM_LISTENING_STYLE"), "piano": os.environ.get("BGM_LISTENING_PIANO"),
              "approved_audio_sha256": os.environ.get("BGM_LISTENING_APPROVED_SHA256"), "version": MUSIC_VERSION}
    if (review["style"] not in STYLES or review["piano"] not in PIANOS
            or not re.fullmatch("[0-9a-f]{64}", review["approved_audio_sha256"] or "")):
        raise RuntimeError("Owner approval of the 30-minute Ver.2 listening render is required")
    stored = state.data.get("music_profile")
    if stored and stored != review:
        raise RuntimeError("The approved music profile changed. Review is required before changing it.")
    if not stored:
        if readonly:
            raise RuntimeError("The approved music profile is missing from the encrypted state")
        state.data["music_profile"] = review
        state.save()
    return review


def proof_job(state, video_id):
    return next((job for job in state.data["jobs"].values()
                 if job.get("mode") == "verify" and job.get("video_id") == video_id), None)


def check_proof(yt, video_id, job):
    if not video_id or not VIDEO_ID.fullmatch(video_id):
        raise RuntimeError("A valid private proof is required")
    status = yt.video(video_id)["status"]
    yt.private_processed(status)
    if not yt.disclosure_confirmed(status, video_id, job.get("disclosure_receipt")):
        raise RuntimeError("Private proof disclosure is unconfirmed")


def initial_gate(state, yt, review):
    initial = state.data.get("private_video_id")
    approved = state.data.get("private_proof_approval") or {}
    job = proof_job(state, initial) if initial else None
    if (not job or job.get("music_profile") != review or approved.get("video_id") != initial
            or approved.get("channel_id") != yt.expected):
        raise RuntimeError("The Ver.2 private proof has not been approved in YouTube Studio")
    check_proof(yt, initial, job)



def launch_check(state, yt, profile, now):
    """Read-only launch preflight. Do not initialize, bind, publish or expose state."""
    if profile is None or state.data.get("channel_identity") != {
            "profile": profile.slug, "channel_id": yt.expected}:
        raise RuntimeError("Encrypted state does not match the authenticated BGM channel")
    summarize("The authenticated BGM channel matches the existing encrypted state.")
    review = listening_profile(state, readonly=True)
    initial_gate(state, yt, review)
    summarize("The stored music profile and owner approval match the processed private proof and its disclosure.")
    for job in state.data["jobs"].values():
        if (job.get("mode") == "verify" and not job.get("music_profile") and job.get("video_id")):
            status = yt.video(job["video_id"])["status"]
            if status.get("privacyStatus") != "private" or status.get("publishAt"):
                raise RuntimeError("An earlier rejected proof is not unscheduled and private")
    summarize("Earlier rejected proof uploads on record remain private and unscheduled.")
    end = now.astimezone(PACIFIC).date()-timedelta(days=3)
    query(yt, end-timedelta(days=6), end, "views")
    reporting(yt, "GET", "/jobs", params={"pageSize": 1})
    summarize("YouTube Analytics and Reporting API read access succeeded.")
    summarize("Studio is the source for current copyright claim status; this check does not alter a video.")

def proof_links(yt, video_id, job):
    check_proof(yt, video_id, job)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("### 初回動画の試聴と承認\n\n")
            out.write(f"1. [YouTube Studio で非公開動画を試聴](https://studio.youtube.com/video/{video_id}/edit) "
                      "して、音声・映像・サムネイル・権利チェック・合成開示を確認します。\n")
            out.write(f"2. [同じワークフロー](https://github.com/{REPO}/actions/workflows/bgm-operations.yml) "
                      "を開き、`Run workflow → approve` を選び、試聴済みのチェックを入れます。"
                      "この承認だけで予約・公開は始まりません。\n")
    summarize("Private proof is ready for owner review in the workflow summary.")


def approve_proof(state, yt, now, review):
    video_id = state.data.get("private_video_id")
    job = proof_job(state, video_id) if video_id else None
    if (not job or job.get("music_profile") != review or job.get("stage") != "verified"
            or not job.get("thumbnail_set") or job.get("quality", {}).get("passed") is not True):
        raise RuntimeError("Run verify and review the new Ver.2 proof before approving")
    check_proof(yt, video_id, job)
    saved = state.data.get("private_proof_approval")
    if not saved or saved.get("video_id") != video_id or saved.get("channel_id") != yt.expected:
        state.data["private_proof_approval"] = {
            "video_id": video_id, "channel_id": yt.expected, "approved_at": now.isoformat(),
            "actor": os.environ.get("GITHUB_ACTOR"),
        }
        state.save()
    summarize("The first private video was approved. Publication switches were left unchanged.")


def repair_legacy_disclosure(state, yt):
    jobs = [job for job in state.data["jobs"].values() if job.get("mode") == "verify"
            and not job.get("music_profile") and job.get("video_id")]
    if len(jobs) != 1:
        raise RuntimeError("Could not locate exactly one saved legacy private proof; no upload attempted")
    job = jobs[0]
    video_id = job["video_id"]
    yt.private_processed(yt.video(video_id)["status"])
    job["disclosure_receipt"] = yt.ensure_disclosure(video_id, job.get("disclosure_receipt"))
    job["stage"] = "quality_rejected"
    job["quality_rejection"] = "Owner rejected the original arrangement"
    state.save()
    summarize("Legacy disclosure repaired; existing proof remains private and ineligible for approval.")


def job_to_run(state, operation, now, review=None):
    records = list(state.data["jobs"].values())
    if review and any(job["mode"] == operation and job.get("music_profile") != review
                      and job.get("upload_url") and not job.get("video_id") for job in records):
        raise RuntimeError("An unconfirmed earlier upload must be reconciled before creating a new video")
    pending = [job for job in records if job["mode"] == operation and job.get("music_profile") == review
               and job["stage"] not in
               ("scheduled", "verified", "quality_rejected", "paused", "abandoned")]
    if pending:
        if len(pending) > 1:
            raise RuntimeError("Multiple pending productions in the state")
        return pending[0]
    existing = proof_job(state, state.data.get("private_video_id")) if state.data.get("private_video_id") else None
    if operation == "verify" and existing and existing.get("music_profile") == review:
        return None
    slot = now.date().isoformat()
    identifier = f"5am-{operation}-{slot}" if review is None else f"5am-v{MUSIC_VERSION}-{operation}-{slot}"
    if identifier in state.data["jobs"]:
        return None
    recent = sum(row["stage"] == "scheduled" and
                 datetime.fromisoformat(row["publish_at"]).date() > now.date()-timedelta(days=30)
                 for row in records)
    if operation == "produce" and recent >= PILOT_LIMIT:
        return None
    history = state.data["analytics"]
    scheduled = [row for row in records if row["stage"] == "scheduled"]
    analytics = history.get("first_14_days", {})
    theme = "focus" if operation == "verify" else choose_theme(scheduled, analytics, now.date())
    duration = 30 if operation == "verify" else choose_duration(scheduled, analytics, theme)
    titles = [row["plan"]["title"] for row in records]
    metadata = plan(identifier, theme, duration, titles, history.get("search_terms", ()))
    job = {"identifier": identifier, "theme": theme, "mode": operation, "stage": "planned", "plan": metadata}
    if review:
        job["music_profile"] = review
        metadata["music_style"] = review["style"]
    state.data["jobs"][identifier] = job
    state.save()
    return job



def reconcile_publications(state, yt, now):
    """Confirm actual visibility after the platform's scheduled transition."""
    stalled = False
    changed = False
    for record in state.data["jobs"].values():
        if record["stage"] != "scheduled" or record.get("public_confirmed_at"):
            continue
        if datetime.fromisoformat(record["publish_at"]) > now-timedelta(hours=1):
            continue
        status = yt.video(record["video_id"])["status"]
        record["last_visibility_check"] = {"time": now.isoformat(),
                                           "privacy": status.get("privacyStatus"),
                                           "upload_status": status.get("uploadStatus")}
        changed = True
        if status.get("privacyStatus") == "public" and status.get("uploadStatus") == "processed":
            record["public_confirmed_at"] = now.isoformat()
        else:
            stalled = True
    if changed:
        state.save()
    if stalled:
        raise RuntimeError("A scheduled video did not become public. Verify YouTube Studio and the API project audit.")

def register_playlist(state, yt, job):
    title = job.setdefault("playlist_title", f"5AM STUDIO | {THEMES[job['theme']][1]}")
    try:
        playlist_id = yt.add_to_playlist(job["video_id"], title,
                                        state.data.setdefault("playlist_registry", {}), job, state.save)
    except PlaylistPending as error:
        job["playlist_pending"] = True
        state.save()
        summarize(f"Playlist registration deferred. {error}")
    else:
        job["playlist_id"] = playlist_id
        job.pop("playlist_pending", None)
        job.pop("playlist_insert_pending", None)
        state.save()
        summarize("Playlist membership was confirmed by YouTube.")


def repair_playlists(state, yt):
    pending = [job for job in state.data["jobs"].values()
               if job["stage"] == "scheduled" and job.get("playlist_pending")]
    for job in pending[-3:]:
        register_playlist(state, yt, job)


def produce(state, yt, operation, now, work, bank, review, *, resume_only=False):
    actual, _ = identify(bank)
    if actual != review["piano"]:
        raise RuntimeError("Rendered piano differs from the approved 30-minute profile")
    if operation == "produce":
        initial_gate(state, yt, review)
        reconcile_publications(state, yt, now)
        repair_playlists(state, yt)
    if resume_only:
        pending = [row for row in state.data["jobs"].values()
                   if row.get("mode") == "produce" and row.get("music_profile") == review
                   and row.get("video_id") and row.get("stage") in {"planned", "uploaded"}]
        if len(pending) != 1:
            raise RuntimeError("Resume requires exactly one unfinished saved upload")
        job = pending[0]
        status = yt.video(job["video_id"])["status"]
        if status.get("privacyStatus") != "private" or status.get("publishAt"):
            raise RuntimeError("Resume requires an unscheduled private upload")
        summarize("Resuming the saved dedicated-channel private upload; no new upload will be made.")
    else:
        job = job_to_run(state, operation, now, review)
    if job is None:
        if operation == "verify" and state.data.get("private_video_id"):
            video_id = state.data["private_video_id"]
            previous = proof_job(state, video_id)
            if previous and previous.get("music_profile") == review and previous.get("stage") == "verified":
                proof_links(yt, video_id, previous)
                return
        summarize("No new production slot. The proof, daily slot or rolling 30-day cap is already accounted for.")
        return
    run_key = os.environ.get("GITHUB_RUN_ID", now.isoformat())+"."+os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    if not reserve(state, now, run_key):
        summarize("Monthly production runtime reserve reached. No render or upload started.")
        return
    path = work/job["identifier"]
    if job.get("video_id"):
        uploaded = yt.video(job["video_id"])
        if not job.get("thumbnail_set"):
            path.mkdir(parents=True, exist_ok=False)
            metadata = job["plan"]
            image = scene(metadata["identifier"], 0, metadata["motif"], metadata["palette"])
            if fingerprint(image)[1] != job["chapters"][0]["pixels"]:
                raise RuntimeError("Regenerated thumbnail background differs from the approved scene")
            thumbnail(image, metadata["thumbnail_label"], metadata["minutes"], path/"thumbnail.jpg")
    else:
        history = [row for row in state.data["jobs"].values() if row is not job and row.get("quality")]
        started = datetime.now(timezone.utc)
        try:
            manifest = render(job["plan"], path, bank, history)
        except ValueError as error:
            if job.get("upload_url") or job.get("video_id"):
                raise
            job.update(stage="quality_rejected", failure=str(error))
            state.save()
            raise
        job.update({key: manifest[key] for key in ("quality", "license", "chapters", "video_sha256")})
        job["production_cost"] = {"paid_api_requests": 0, "runner": "standard Linux / public GitHub Actions",
                                  "render_seconds": round((datetime.now(timezone.utc)-started).total_seconds()),
                                  "reserved_runner_minutes": RUN_MINUTES, "billed_amount": None}
        state.save()
        uploaded = yt.private_upload(job, manifest, path/"video.mp4", state.save)
    video_id = job["video_id"]
    existing = uploaded["status"]
    if existing["privacyStatus"] != "private":
        if (operation == "produce" and job.get("publish_at")
                and datetime.fromisoformat(job["publish_at"]) <= now
                and existing["privacyStatus"] == "public"):
            job["stage"] = "scheduled"
            state.save()
            return
        raise RuntimeError("Unexpected visibility of the existing upload")
    if job.get("quality", {}).get("passed") is not True:
        raise RuntimeError("The saved video has no passing quality report")
    yt.wait_for_processing(video_id)
    receipt = yt.ensure_disclosure(video_id, job.get("disclosure_receipt"))
    if receipt != job.get("disclosure_receipt"):
        job["disclosure_receipt"] = receipt
        state.save()
    if not job.get("thumbnail_set"):
        yt.set_thumbnail(video_id, path/"thumbnail.jpg")
        job["thumbnail_set"] = True
        state.save()
    if operation == "verify":
        job["stage"] = "verified"
        state.data["private_video_id"] = video_id
        state.save()
        proof_links(yt, video_id, job)
        return
    if not job.get("playlist_id"):
        register_playlist(state, yt, job)
    if not job.get("publish_at") or (not existing.get("publishAt")
                                    and datetime.fromisoformat(job["publish_at"]) <= datetime.now(timezone.utc)):
        others = [row for row in state.data["jobs"].values() if row is not job]
        when = next_slot(datetime.now(timezone.utc), others)
        job["publish_at"] = when.isoformat()
        state.save()
    yt.schedule(video_id, datetime.fromisoformat(job["publish_at"]), receipt)
    job["stage"] = "scheduled"
    state.save()
    summarize(f"Quality passed. A dedicated-channel video was scheduled for {job['publish_at']}.")


def weekly(state, yt, now):
    reconcile_publications(state, yt, now)
    records = [job for job in state.data["jobs"].values() if job.get("public_confirmed_at")]
    snapshot = collect(yt, records, now, state.data["analytics"].get("first_14_days", {}))
    snapshot["production"] = {
        "render_seconds": sum(job.get("production_cost", {}).get("render_seconds", 0)
                              for job in state.data["jobs"].values()
                              if job["identifier"][-10:] >= (now.date()-timedelta(days=7)).isoformat()),
        "reserved_runner_minutes_this_month": RUN_MINUTES*len(
            state.data["production_reservations"].get(now.strftime("%Y-%m"), [])),
        "paid_api_requests": 0, "billed_amount": None,
    }
    state.data["analytics"] = snapshot
    subscribers = snapshot["subscriber_count"]
    annual_minutes = snapshot["annual_analytics_watch_minutes"]
    ypp_signal = (subscribers is not None and annual_minutes is not None
                  and subscribers >= 1000 and annual_minutes >= 240_000)
    notify = ypp_signal and not state.data.get("ypp_signal_sent")
    if notify:
        state.data["ypp_signal_sent"] = True
    state.save()
    summarize("Weekly first-party metrics were refreshed in the encrypted state.")
    if notify:
        raise RuntimeError("Potential YouTube Partner Program milestone. Check qualified public hours in Studio > Earn.")


def pause(state, yt, now):
    for job in state.data["jobs"].values():
        when = job.get("publish_at")
        if not when or datetime.fromisoformat(when) <= now or job["stage"] == "paused":
            continue
        status = yt.video(job["video_id"])["status"]
        if status["privacyStatus"] != "private":
            raise RuntimeError("Cannot unschedule a video already made public")
        if status.get("publishAt"):
            replacement = yt.replace_private_status(job["video_id"], status)
            if replacement["status"].get("publishAt") or replacement["status"]["privacyStatus"] != "private":
                raise RuntimeError("YouTube did not confirm cancellation")
        job["stage"] = "paused"
        state.save()
    summarize("Future publication dates owned by this pipeline were cleared.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("demo", "check", "launch-check", "verify", "approve", "produce", "weekly", "pause", "repair-disclosure", "repair-playlists", "show"))
    parser.add_argument("--work", type=Path, default=Path(".bgm-build"))
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--resume-only", action="store_true")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--theme", choices=THEMES, default="lofi")
    parser.add_argument("--demo-seconds", type=int)
    parser.add_argument("--seed", default="integration-demo")
    args = parser.parse_args()
    if args.resume_only and args.mode != "produce":
        parser.error("--resume-only requires produce")
    if args.mode == "demo":
        if not re.fullmatch(r"[\w-]{1,80}", args.seed):
            raise ValueError("Invalid seed")
        result = render(plan(args.seed, args.theme, args.minutes), args.work, args.bank,
                        demo_seconds=args.demo_seconds)
        print(json.dumps(result["quality"], ensure_ascii=False))
        return
    profile = active_profile()
    if args.mode == "approve" and os.environ.get("BGM_PROOF_REVIEWED") != "true":
        raise RuntimeError("Explicitly confirm the private Studio review before recording approval")
    if args.mode != "show":
        yt = YouTube.from_env(handle=profile.handle if profile else None)
        if args.mode == "check":
            summarize("OAuth is authorized for the intended BGM channel. No video was created.")
            return
    key = profile.state_key(os.environ) if profile else os.environ["BGM_STATE_KEY"]
    state = State(args.state, key, remote=args.remote,
                  **({"remote_ref": profile.state_ref} if profile else {}))
    if args.mode == "show":
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise RuntimeError("Encrypted state must only be read locally")
        print(json.dumps(state.data, indent=2, ensure_ascii=False))
        return
    now = datetime.now(timezone.utc)
    if args.mode == "launch-check":
        if not args.state.is_file():
            raise RuntimeError("Launch check requires existing encrypted state")
        summarize("OAuth slot: existing External client.")
        launch_check(state, yt, profile, now)
        return
    if profile:
        profile.bind(state, yt)
    if args.mode == "approve":
        approve_proof(state, yt, now, listening_profile(state))
    elif args.mode == "weekly":
        weekly(state, yt, now)
    elif args.mode == "pause":
        pause(state, yt, now)
    elif args.mode == "repair-playlists":
        repair_playlists(state, yt)
    elif args.mode == "repair-disclosure":
        repair_legacy_disclosure(state, yt)
    else:
        produce(state, yt, args.mode, now, args.work, args.bank, listening_profile(state),
                resume_only=args.resume_only)


if __name__ == "__main__":
    main()
