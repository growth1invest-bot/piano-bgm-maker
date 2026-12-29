"""GitHub Actions entry point for unattended production."""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import classical, classical_live, original_live, proof_retirement, packaging_trial
from .analytics import PACIFIC, collect, query, reporting
from .art import fingerprint, scene, planned_thumbnail
from .editorial import THEMES, choose_duration, choose_theme, plan
from .media import render
from .music import MUSIC_VERSION, STYLES
from .piano import PIANOS, identify
from .profile import REPO, active_profile
from .proof_release import check_visibility
from .scheduling import TARGETS, allocation, dated_records, fits
from .state import State
from .youtube import VIDEO_ID, PlaylistPending, YouTube

DAYS = {0, 1, 3, 4, 5}  # Monday, Tuesday, Thursday, Friday and Saturday.
PUBLISH_HOUR = 10  # 19:00 JST.
TIME_BUDGET = 24*60  # Reserved GitHub-hosted runner minutes per calendar month.
RUN_MINUTES = 45


def summarize(message):
    print(message, flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(message+"\n\n")


def next_slot(now, records):
    occupied = {when.date() for when, _ in dated_records(records)}
    earliest = now+timedelta(hours=2)
    for offset in range(32):
        day = earliest+timedelta(days=offset)
        candidate = day.replace(hour=PUBLISH_HOUR, minute=0, second=0, microsecond=0)
        if (candidate >= earliest and candidate.weekday() in DAYS and candidate.date() not in occupied
                and fits(candidate, records)):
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
    check_visibility(yt, job, status)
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
            if proof_retirement.archived(job, yt) and yt.video_or_none(job["video_id"]) is None:
                continue
            status = yt.video(job["video_id"])["status"]
            if status.get("privacyStatus") != "private" or status.get("publishAt"):
                raise RuntimeError("An earlier rejected proof is not unscheduled and private")
    summarize("Earlier rejected proof uploads are private and unscheduled or archived and verified absent.")
    if classical_live.audit_hold(state, yt):
        summarize("Classical A/B Content ID hold is active; proofs are private and unscheduled or archived and verified absent.")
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
    if proof_retirement.archived(job, yt) and yt.video_or_none(video_id) is None:
        summarize("The rejected legacy proof is archived and verified absent.")
        return
    yt.private_processed(yt.video(video_id)["status"])
    job["disclosure_receipt"] = yt.ensure_disclosure(video_id, job.get("disclosure_receipt"))
    job["stage"] = "quality_rejected"
    job["quality_rejection"] = "Owner rejected the original arrangement"
    state.save()
    summarize("Legacy disclosure repaired; existing proof remains private and ineligible for approval.")


def classical_backend(key):
    return original_live if key == original_live.KEY else classical_live


def job_to_run(state, operation, now, review=None):
    records = list(state.data["jobs"].values())
    hold = operation == "produce" and classical_live.claims_ledger()["publication_hold"]
    held_profiles = set(classical_live.APPROVED) if hold else set()
    if operation == "produce" and not original_live.eligible(state):
        held_profiles.add(original_live.KEY)
    active_records = [job for job in records if job.get("classical_profile") not in held_profiles
                      or job["stage"] == "scheduled"]
    pending = [job for job in active_records if job["mode"] == operation
               and job["stage"] not in ("scheduled", "verified", "quality_rejected", "rights_held", "paused", "abandoned")]
    if operation != "produce":
        if review and any(job.get("music_profile") != review and job.get("upload_url")
                          and not job.get("video_id") for job in pending):
            raise RuntimeError("An unconfirmed earlier upload must be reconciled before creating a new video")
        pending = [job for job in pending if job.get("music_profile") == review]
    if pending:
        if len(pending) > 1:
            raise RuntimeError("Multiple pending productions in the state")
        if not pending[0].get("classical_profile") and pending[0].get("music_profile") != review:
            raise RuntimeError("Pending production differs from the approved jazz profile")
        return pending[0]
    existing = proof_job(state, state.data.get("private_video_id")) if state.data.get("private_video_id") else None
    if operation == "verify" and existing and existing.get("music_profile") == review:
        return None
    slot = now.date().isoformat()
    identifier = f"5am-{operation}-{slot}" if review is None else f"5am-v{MUSIC_VERSION}-{operation}-{slot}"
    if identifier in state.data["jobs"] and state.data["jobs"][identifier].get("classical_profile") in held_profiles:
        identifier = f"5am-v{MUSIC_VERSION}-produce-jazz-{slot}"
    if identifier in state.data["jobs"] or any(
            row["mode"] == "produce" and row["identifier"].endswith(slot) for row in active_records if operation == "produce"):
        return None
    key = "jazz"
    if operation == "produce" and review:
        candidate = next_slot(now, active_records)
        keys = ["jazz"]
        if original_live.eligible(state) and review.get("piano") == "yamaha":
            keys.append(original_live.KEY)
        key = allocation(records, keys, candidate)
    if key != "jazz":
        job = {"identifier": identifier, "theme": "focus", "mode": operation, "stage": "planned",
               "plan": {"identifier": identifier, "minutes": 30}, "classical_profile": key,
               "classical_review": classical_backend(key).profile(key)}
        if key == original_live.KEY and operation == "produce":
            job["plan"].update(packaging_trial.assign(records, state.data["analytics"].get("first_14_days", {})))
        state.data["jobs"][identifier] = job
        state.save()
        return job
    history = state.data["analytics"]
    scheduled = [row for row in records if row["stage"] == "scheduled" and not row.get("classical_profile")]
    analytics = history.get("first_14_days", {})
    theme = "focus" if operation == "verify" else choose_theme(scheduled, analytics, now.date())
    duration = 30 if operation == "verify" else choose_duration(scheduled, analytics, theme)
    titles = [row["plan"]["title"] for row in records if row.get("plan", {}).get("title")]
    metadata = plan(identifier, theme, duration, titles, history.get("search_terms", ()))
    if operation == "produce":
        metadata.update(packaging_trial.assign_jazz_thumbnail(records, analytics, theme))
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
    if job.get("classical_profile") == original_live.KEY:
        name = "5AM STUDIO | Original Classical Piano"
    elif job.get("classical_profile"):
        name = "Classical Piano for Focus | 作業用クラシック"
    else:
        name = f"5AM STUDIO | {THEMES[job['theme']][1]}"
    title = job.setdefault("playlist_title", name)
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


def produce(state, yt, operation, now, work, bank, review, *, resume_only=False, proof_profile=None):
    actual, _ = identify(bank)
    if actual != ("yamaha" if proof_profile else review["piano"]):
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
    elif proof_profile:
        backend = classical_backend(proof_profile)
        job = backend.prepare_proof(state, proof_profile, now)
        if job["stage"] == "verified":
            proof_summary(backend.check_proof(state, yt, proof_profile), yt)
            return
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
    key = job.get("classical_profile")
    is_classical = bool(key)
    backend = classical_backend(key)
    if is_classical:
        if actual != "yamaha":
            raise RuntimeError("The classical profile requires the approved Yamaha piano")
        if operation == "produce":
            if key == original_live.KEY:
                if not original_rights_ready(state, yt, job):
                    return
            else:
                backend.release_gate(state, yt, job)
    run_key = os.environ.get("GITHUB_RUN_ID", now.isoformat())+"."+os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    if not reserve(state, now, run_key):
        summarize("Monthly production runtime reserve reached. No render or upload started.")
        return
    path = work/job["identifier"]
    if job.get("video_id"):
        uploaded = yt.video(job["video_id"])
        if not job.get("thumbnail_set"):
            path.mkdir(parents=True, exist_ok=False)
            if is_classical:
                backend.thumbnail(job, path/"thumbnail.jpg")
            else:
                metadata = job["plan"]
                image = scene(metadata["identifier"], 0, metadata["motif"], metadata["palette"])
                if fingerprint(image)[1] != job["chapters"][0]["pixels"]:
                    raise RuntimeError("Regenerated thumbnail background differs from the approved scene")
                planned_thumbnail(image, metadata, path/"thumbnail.jpg")
    else:
        history = [row for row in state.data["jobs"].values() if row is not job and row.get("quality")]
        started = datetime.now(timezone.utc)
        try:
            if is_classical:
                manifest = backend.render(job, path, bank, history)
                job["art_seed"] = manifest["art_seed"]
                job["plan"]["title"] = manifest["title"]
            else:
                manifest = render(job["plan"], path, bank, [row for row in history if not row.get("classical_profile")])
                classical.check_art(manifest["chapters"], [row for row in history if row.get("classical_profile")])
        except ValueError as error:
            if job.get("upload_url") or job.get("video_id"):
                raise
            job.update(stage="quality_rejected", failure=str(error))
            state.save()
            raise
        job.update({key: manifest[key] for key in ("quality", "license", "chapters", "video_sha256")})
        if "audio_sha256" in manifest:
            job["audio_sha256"] = manifest["audio_sha256"]
        if key == original_live.KEY:
            original_live.verify_repertoire(job)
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
    if key == original_live.KEY:
        original_live.verify_repertoire(job)
    yt.wait_for_processing(video_id)
    receipt = yt.ensure_disclosure(video_id, job.get("disclosure_receipt"))
    if receipt != job.get("disclosure_receipt"):
        job["disclosure_receipt"] = receipt
        state.save()
    if not job.get("thumbnail_set"):
        yt.set_thumbnail(video_id, path/"thumbnail.jpg")
        job["thumbnail_set"] = True
        state.save()
    if proof_profile:
        job["stage"] = "verified"
        state.save()
        proof_summary(backend.check_proof(state, yt, proof_profile), yt)
        return
    if operation == "verify":
        job["stage"] = "verified"
        state.data["private_video_id"] = video_id
        state.save()
        proof_links(yt, video_id, job)
        return
    if key == original_live.KEY and not original_rights_ready(state, yt, job, video_id):
        return
    if not job.get("playlist_id"):
        register_playlist(state, yt, job)
    others = [row for row in state.data["jobs"].values() if row is not job]
    known = {row["video_id"] for row in state.data["jobs"].values() if row.get("video_id")}
    others += yt.other_publications(known)
    clock = datetime.now(timezone.utc)
    saved = datetime.fromisoformat(job["publish_at"]) if job.get("publish_at") else None
    if existing.get("publishAt"):
        if saved != datetime.fromisoformat(existing["publishAt"].replace("Z", "+00:00")):
            raise RuntimeError("Saved and YouTube publication dates do not match")
    elif not saved or saved <= clock or not fits(saved, others) or any(
            when.date() == saved.date() for when, _ in dated_records(others)):
        job["publish_at"] = next_slot(clock, others).isoformat()
        state.save()
    yt.schedule(video_id, datetime.fromisoformat(job["publish_at"]), receipt)
    job["stage"] = "scheduled"
    state.save()
    summarize(f"Quality passed. A dedicated-channel video was scheduled for {job['publish_at']}.")


def original_rights_ready(state, yt, job, video_id=None):
    try:
        original_live.release_gate(state, yt, job)
        if video_id:
            original_live.check_distribution(yt, video_id)
    except original_live.DistributionBlocked as error:
        job["stage"] = "rights_held"
        state.data["original_classical_rights_hold"] = str(error)
        state.save()
        summarize("Original classical publication held due to a YouTube restriction. Jazz remains eligible.")
        return False
    return True


def proof_summary(job, yt):
    if job.get("classical_profile") == original_live.KEY:
        try:
            original_live.check_distribution(yt, job["video_id"])
        except original_live.DistributionBlocked as error:
            summarize(str(error))
        else:
            summarize("No API-visible regional restriction or partner claim. Studio Content ID is pending.")

    mode = job["classical_review"]["mode"]
    summarize(f"Classical {mode} passed private upload, audio/video quality and AI disclosure checks.")
    summarize(f"[Classical {mode}: Studio copyright checks](https://studio.youtube.com/video/{job['video_id']}/edit)")


def release_audit(state, yt):
    for job in state.data["jobs"].values():
        video_id = job.get("video_id")
        if not video_id or job.get("mode") not in {"verify", "classical-proof", "form-proof"}:
            continue
        if proof_retirement.archived(job, yt) and yt.video_or_none(video_id) is None:
            summarize(f"Archived proof remains deleted | {video_id}")
            continue
        row = yt.video(video_id)
        status = row["status"]
        title = row["snippet"]["title"].replace("\n", " ")
        summarize(f"Reviewed video {video_id} | {title} | {status['privacyStatus']} | "
                  f"{status.get('publishAt') or 'unscheduled'} | saved stage {job['stage']}")


def release_saved_proof(state, yt, now, job, approval):
    video_id = job["video_id"]
    if job.get("quality", {}).get("passed") is not True or not job.get("thumbnail_set"):
        raise RuntimeError("The saved release is missing passing quality or thumbnail evidence")
    original_live.check_distribution(yt, video_id)
    status = yt.video(video_id)["status"]
    check_proof(yt, video_id, job)
    binding = {"channel_id": yt.expected, "video_id": video_id, "approval": approval}
    old = job.get("approved_release")
    if old and any(old.get(k) != v for k, v in binding.items()):
        raise RuntimeError("The saved reservation has a different release approval")
    if status["privacyStatus"] == "public":
        if not old:
            raise RuntimeError("An existing public video has no managed release")
        job["stage"] = "scheduled"
        state.save()
        summarize(f"Already public | {video_id} | recorded release {job['publish_at']}")
        return
    if job["stage"] == "scheduled" and status.get("publishAt"):
        summarize(f"Already scheduled | {video_id} | {job['publish_at']}")
        return
    records = [row for row in state.data["jobs"].values() if row is not job]
    known = {row["video_id"] for row in state.data["jobs"].values() if row.get("video_id")}
    records += yt.other_publications(known)
    if status.get("publishAt"):
        # Reconcile a completed API write if the runner stopped before its final checkpoint.
        when = datetime.fromisoformat(job["publish_at"])
    else:
        now = max(now, datetime.now(timezone.utc))
        when = datetime.fromisoformat(job["publish_at"]) if old else None
        if not when or when < now+timedelta(hours=2) or not fits(when, records) or any(
                occupied.date() == when.date() for occupied, _ in dated_records(records)):
            when = next_slot(now, records)
        job["publish_at"] = when.isoformat()
        job["approved_release"] = {**binding, "publish_at": when.isoformat()}
        state.save()
    if not job.get("playlist_id"):
        register_playlist(state, yt, job)
    yt.schedule(video_id, when, job.get("disclosure_receipt"))
    job["stage"] = "scheduled"
    state.save()
    summarize(f"Approved existing video scheduled | {video_id} | {when.isoformat()}")


def release_approved(state, yt, now):
    reconcile_publications(state, yt, now)
    review = listening_profile(state, readonly=True)
    initial_gate(state, yt, review)
    morning = original_live.check_proof(state, yt, original_live.KEY)
    original_live.release_gate(state, yt, morning)
    if morning["video_id"] != "ygHT_AWXakk":
        raise RuntimeError("Morning Studies ID differs from the owner-approved Studio record")
    release_saved_proof(state, yt, now, morning,
                        "https://github.com/growth1invest-bot/piano-bgm-maker/issues/3#issuecomment-7720138573")
    amber = proof_job(state, state.data["private_video_id"])
    if amber["video_id"] != "-0qco7nztQ0":
        raise RuntimeError("The approved Jazz proof ID differs from the reviewed Amber Quiet Harbour video")
    release_saved_proof(state, yt, now, amber,
                        "https://github.com/growth1invest-bot/piano-bgm-maker/issues/3#issuecomment-7687802070")
    release_audit(state, yt)


def weekly(state, yt, now):
    reconcile_publications(state, yt, now)
    records = [job for job in state.data["jobs"].values() if job.get("public_confirmed_at")]
    snapshot = collect(yt, records, now, state.data["analytics"].get("first_14_days", {}),
                       state.data["analytics"].get("first_7_days", {}),
                       state.data["analytics"].get("daily_reach", {}))
    snapshot["packaging_comparison"] = {str(days): packaging_trial.group_metrics(records, snapshot[f"first_{days}_days"])
                                        for days in (7, 14)}
    snapshot["jazz_thumbnail_comparison"] = {str(days): packaging_trial.jazz_thumbnail_comparison(records, snapshot[f"first_{days}_days"])
                                             for days in (7, 14)}
    snapshot["intent_comparison"] = {str(days): packaging_trial.intent_comparison(records, snapshot[f"first_{days}_days"])
                                     for days in (7, 14)}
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
    parser.add_argument("mode", choices=("demo", "check", "launch-check", "verify", "approve", "produce", "weekly", "pause", "repair-disclosure", "repair-playlists", "classical-proof", "classical-clear", "form-proof", "form-clear", "release-approved", "release-audit", "retire-proofs", "reconcile", "show"))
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
        if profile and profile.slug == "5am-studio" and yt.expected != "UCMUnU0PuqLxUZ4c7xgFP4Mg":
            raise RuntimeError("Dedicated 5AM STUDIO channel ID mismatch")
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
    if args.mode == "retire-proofs":
        proof_retirement.retire(state, yt, now, summarize,
                                confirmed=os.environ.get("BGM_RETIRE_CONFIRMED") == "true")
        return
    if profile:
        profile.bind(state, yt)
    if args.mode == "approve":
        approve_proof(state, yt, now, listening_profile(state))
    elif args.mode == "weekly":
        weekly(state, yt, now)
    elif args.mode == "pause":
        pause(state, yt, now)
    elif args.mode == "form-proof":
        produce(state, yt, args.mode, now, args.work, args.bank, listening_profile(state, readonly=True),
                proof_profile=original_live.KEY)
    elif args.mode == "form-clear":
        original_live.clearance(state, yt, now)
        summarize("Studio Content ID and distribution clearance was recorded for Morning Studies.")
    elif args.mode == "classical-proof":
        review = listening_profile(state, readonly=True)
        for key in classical_live.APPROVED:
            produce(state, yt, args.mode, now, args.work, args.bank, review, proof_profile=key)
    elif args.mode == "classical-clear":
        classical_live.clearance(state, yt, now)
        summarize("Private Studio and distribution rights clearance recorded for classical A and B.")
    elif args.mode == "release-approved":
        release_approved(state, yt, now)
    elif args.mode == "release-audit":
        release_audit(state, yt)
    elif args.mode == "reconcile":
        reconcile_publications(state, yt, now)
        summarize("Scheduled publications were reconciled against current YouTube status.")
    elif args.mode == "repair-playlists":
        repair_playlists(state, yt)
    elif args.mode == "repair-disclosure":
        repair_legacy_disclosure(state, yt)
    else:
        produce(state, yt, args.mode, now, args.work, args.bank, listening_profile(state),
                resume_only=args.resume_only)


if __name__ == "__main__":
    main()
