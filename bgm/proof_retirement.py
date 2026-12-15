"""Archive and retire the three owner-approved private 5AM STUDIO proofs."""

import os

from .classical_score import ROOT, claims_ledger
from .piano import digest

TARGETS = {
    "J4I-G9Gp17I": ("Deep Focus Piano | Indigo Hillside · 30 Min 集中作業用BGM", "verify", None),
    "4wbB8qLgjcI": ("Classical Piano at Dawn | 30 min · 2026-12-14", "classical-proof", "classical-a"),
    "MBpvFMD0eC8": ("Quiet Piano for Reading | 30 min · 2026-12-14", "classical-proof", "classical-b"),
}
PROTECTED = {"-0qco7nztQ0": "Amber Quiet Harbour", "ygHT_AWXakk": "Morning Studies"}


def archived(job, yt):
    video_id = job.get("video_id")
    retirement = job.get("retirement", {})
    return (video_id in TARGETS and retirement.get("verified_absent_at")
            and retirement.get("video_id") == video_id and retirement.get("channel_id") == yt.expected
            and retirement.get("title") == TARGETS[video_id][0])


def protected_videos(state, yt):
    jobs = list(state.data["jobs"].values())
    rose = [job for job in jobs if job.get("mode") == "produce" and job.get("video_id")
            and "Rose Stone Path" in job.get("plan", {}).get("title", "")]
    if len(rose) != 1:
        raise RuntimeError("Could not identify the saved Rose Stone Path publication")
    amber = state.data.get("private_proof_approval", {}).get("video_id")
    morning = state.data.get("original_classical_clearance", {}).get("video_id")
    if (amber != "-0qco7nztQ0" or state.data.get("private_video_id") != amber
            or morning != "ygHT_AWXakk" or rose[0]["video_id"] in TARGETS or rose[0]["video_id"] in PROTECTED):
        raise RuntimeError("The protected release IDs differ from the approval records")
    observed = {}
    for video_id, title in {**PROTECTED, rose[0]["video_id"]: "Rose Stone Path"}.items():
        video = yt.video(video_id)
        status = video["status"]
        if title not in video["snippet"]["title"] or status.get("uploadStatus") != "processed":
            raise RuntimeError("The protected publication identity or processing status changed")
        privacy, publish_at = status.get("privacyStatus"), status.get("publishAt")
        if privacy != "public" and (video_id not in PROTECTED or privacy != "private" or not publish_at):
            raise RuntimeError("A protected video is neither public nor scheduled as expected")
        observed[video_id] = (privacy, publish_at)
    return observed


def retire(state, yt, now, report, *, confirmed):
    if state.data.get("channel_identity") != {"profile": "5am-studio", "channel_id": yt.expected}:
        raise RuntimeError("Proof retirement requires the existing dedicated-channel state")
    protected = protected_videos(state, yt)
    targets = []
    for video_id, (title, mode, key) in TARGETS.items():
        records = [job for job in state.data["jobs"].values() if job.get("video_id") == video_id]
        if len(records) != 1:
            raise RuntimeError("A retirement ID does not have exactly one saved job")
        job = records[0]
        if (job["mode"] != mode or job.get("classical_profile") != key or job.get("music_profile")
                or job.get("publish_at") or job.get("public_confirmed_at") or job.get("approved_release")
                or job["stage"] == "scheduled"):
            raise RuntimeError("Retirement target is an approval reference or has a publication record")
        if key and not job.get("quality"):
            raise RuntimeError("A classical proof is missing its saved quality evidence")
        receipt = job.get("retirement")
        if receipt and (receipt.get("video_id") != video_id or receipt.get("title") != title
                        or receipt.get("channel_id") != yt.expected or not receipt.get("archived_at")):
            raise RuntimeError("The retirement archive does not match the approved video")
        video = yt.video_or_none(video_id)
        if video is None:
            if not receipt:
                raise RuntimeError("A target disappeared before its evidence was archived")
        else:
            rights = video["status"]
            if (video["snippet"]["title"] != title or rights.get("privacyStatus") != "private"
                    or rights.get("publishAt") or archived(job, yt)):
                raise RuntimeError("A retirement target is not the approved unscheduled private video")
        targets.append((video_id, title, job, video))
        report(f"Checked {video_id} | saved quality report {'present' if job.get('quality') else 'unavailable'}")
    report("Verified the three protected public or scheduled videos.")
    if not confirmed:
        return

    stamp = now.isoformat()
    for video_id, title, job, video in targets:
        if not job.get("retirement"):
            job["retirement"] = {"video_id": video_id, "channel_id": yt.expected, "title": title,
                                 "archived_at": stamp, "actor": os.environ.get("GITHUB_ACTOR"),
                                 "approval": "Owner explicitly approved permanent deletion of these three proofs",
                                 "prior_stage": job["stage"], "youtube_status": video["status"],
                                 "content_details": video.get("contentDetails", {})}
    if "retired_proof_evidence" not in state.data:
        state.data["retired_proof_evidence"] = {
            "claims_ledger": claims_ledger(), "catalog_sha256": digest(ROOT / "classical_catalog.json"),
            "rights_reference": "docs/classical-content-id-hold.md",
            "legacy_quality": "Owner rejected the original Indigo Hillside arrangement",
            "verification_reference": "docs/music-classical-v3.md",
        }
    state.save()
    report("Encrypted rights and quality records were saved before any deletion.")

    for video_id, title, job, video in targets:
        if archived(job, yt):
            report(f"Verified previously deleted | {video_id} | {title}")
            continue
        if video is not None:
            yt.delete_private_proof(video_id, title)
        if yt.video_or_none(video_id) is not None:
            raise RuntimeError("YouTube has not confirmed that the deleted video is absent")
        job["retirement"]["verified_absent_at"] = stamp
        job["stage"] = "abandoned"
        state.save()
        report(f"Permanent deletion confirmed | {video_id} | {title}")
    if protected_videos(state, yt) != protected:
        raise RuntimeError("A protected video's status changed during retirement; check the schedule")
    report("All three protected video statuses and reservation times were verified after retirement.")
