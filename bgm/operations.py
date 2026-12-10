"""GitHub Actions entry point for unattended production."""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .analytics import collect
from .art import fingerprint, scene, thumbnail
from .editorial import THEMES, choose_duration, choose_theme, plan
from .media import render
from .profile import REPO, active_profile
from .state import State
from .youtube import VIDEO_ID, YouTube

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


def check_proof(yt, video_id):
    if not video_id or not VIDEO_ID.fullmatch(video_id):
        raise RuntimeError("A valid private proof is required")
    status = yt.video(video_id)["status"]
    if (status.get("privacyStatus") != "private" or status.get("publishAt")
            or status.get("uploadStatus") != "processed"
            or status.get("containsSyntheticMedia") is not True):
        raise RuntimeError("Private proof is no longer processed, private and disclosed")


def initial_gate(state, yt):
    initial = state.data.get("private_video_id")
    approved = state.data.get("private_proof_approval") or {}
    if not initial or not (approved.get("video_id") == initial and approved.get("channel_id") == yt.expected
                           or os.environ.get("BGM_PRIVATE_VERIFIED_ID") == initial):
        raise RuntimeError("Private proof has not been verified in YouTube Studio")
    check_proof(yt, initial)


def proof_links(yt, video_id):
    check_proof(yt, video_id)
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


def approve_proof(state, yt, now):
    video_id = state.data.get("private_video_id")
    if not video_id:
        raise RuntimeError("Run verify and review its private proof first")
    jobs = state.data["jobs"].values()
    if not any(job.get("mode") == "verify" and job.get("stage") == "verified"
               and job.get("video_id") == video_id and job.get("thumbnail_set")
               and job.get("quality", {}).get("passed") is True for job in jobs):
        raise RuntimeError("Private proof did not complete the quality and thumbnail checks")
    check_proof(yt, video_id)
    saved = state.data.get("private_proof_approval")
    if not saved or saved.get("video_id") != video_id or saved.get("channel_id") != yt.expected:
        state.data["private_proof_approval"] = {
            "video_id": video_id, "channel_id": yt.expected, "approved_at": now.isoformat(),
            "actor": os.environ.get("GITHUB_ACTOR"),
        }
        state.save()
    summarize("The first private video was approved. Publication switches were left unchanged.")


def job_to_run(state, operation, now):
    records = list(state.data["jobs"].values())
    pending = [job for job in records if job["mode"] == operation and job["stage"] not in
               ("scheduled", "verified", "quality_rejected", "paused", "abandoned")]
    if pending:
        if len(pending) > 1:
            raise RuntimeError("Multiple pending productions in the state")
        return pending[0]
    if operation == "verify" and state.data.get("private_video_id"):
        return None
    slot = now.date().isoformat()
    identifier = f"5am-{operation}-{slot}"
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

def produce(state, yt, operation, now, work, bank):
    if operation == "produce":
        initial_gate(state, yt)
        reconcile_publications(state, yt, now)
    job = job_to_run(state, operation, now)
    if job is None:
        if operation == "verify" and state.data.get("private_video_id"):
            proof_links(yt, state.data["private_video_id"])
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
    confirmed = yt.wait_for_processing(video_id)
    if confirmed["status"].get("containsSyntheticMedia") is not True:
        raise RuntimeError("YouTube did not retain the synthetic music disclosure")
    if not job.get("thumbnail_set"):
        yt.set_thumbnail(video_id, path/"thumbnail.jpg")
        job["thumbnail_set"] = True
        state.save()
    if operation == "verify":
        job["stage"] = "verified"
        state.data["private_video_id"] = video_id
        state.save()
        proof_links(yt, video_id)
        return
    if not job.get("playlist_id"):
        job["playlist_id"] = yt.add_to_playlist(video_id, f"5AM STUDIO | {THEMES[job['theme']][1]}")
        state.save()
    if not job.get("publish_at") or (not existing.get("publishAt")
                                    and datetime.fromisoformat(job["publish_at"]) <= datetime.now(timezone.utc)):
        others = [row for row in state.data["jobs"].values() if row is not job]
        when = next_slot(datetime.now(timezone.utc), others)
        job["publish_at"] = when.isoformat()
        state.save()
    yt.schedule(video_id, datetime.fromisoformat(job["publish_at"]))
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
            replacement = yt.data("PUT", "videos", params={"part": "status"},
                                  json={"id": job["video_id"], "status": {
                                      "privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                      "containsSyntheticMedia": True}})
            if replacement["status"].get("publishAt") or replacement["status"]["privacyStatus"] != "private":
                raise RuntimeError("YouTube did not confirm cancellation")
        job["stage"] = "paused"
        state.save()
    summarize("Future publication dates owned by this pipeline were cleared.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("demo", "check", "verify", "approve", "produce", "weekly", "pause", "show"))
    parser.add_argument("--work", type=Path, default=Path(".bgm-build"))
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--theme", choices=THEMES, default="lofi")
    parser.add_argument("--demo-seconds", type=int)
    parser.add_argument("--seed", default="integration-demo")
    args = parser.parse_args()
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
    if profile:
        profile.bind(state, yt)
    now = datetime.now(timezone.utc)
    if args.mode == "approve":
        approve_proof(state, yt, now)
    elif args.mode == "weekly":
        weekly(state, yt, now)
    elif args.mode == "pause":
        pause(state, yt, now)
    else:
        produce(state, yt, args.mode, now, args.work, args.bank)


if __name__ == "__main__":
    main()
