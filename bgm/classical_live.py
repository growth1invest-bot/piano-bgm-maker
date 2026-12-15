"""The approved classical styles and their independent private proof gates."""

import os

from . import classical
from .classical_score import ROOT, claims_ledger, require_no_claim
from .piano import digest
from .proof_retirement import archived

APPROVAL_SOURCE = "https://github.com/growth1invest-bot/piano-bgm-maker/issues/3#issuecomment-7688973361"
APPROVED = {
    "classical-a": ("A", "8de97396d2403173f85d22c5b8f7e1ea13e597e8eb293376ca70b34b0483c076"),
    "classical-b": ("B", "112bf461a6a9d099417ef549d529ce08bae19dfe9316389608c9d09e3edfe4a9"),
}


def require_publication_open():
    if claims_ledger()["publication_hold"]:
        raise RuntimeError("Classical A/B are on Content ID hold")


def audit_hold(state, yt):
    if not claims_ledger()["publication_hold"]:
        return False
    for row in state.data["jobs"].values():
        if row.get("classical_profile") in APPROVED and row.get("video_id"):
            if archived(row, yt) and yt.video_or_none(row["video_id"]) is None:
                continue
            status = yt.video(row["video_id"])["status"]
            if status.get("privacyStatus") != "private" or status.get("publishAt"):
                raise RuntimeError("Classical video is public or scheduled during the Content ID hold")
    return True


def profile(key):
    mode, audio = APPROVED[key]
    return {"mode": mode, "piano": "yamaha", "version": 3,
            "approved_audio_sha256": audio, "approval_source": APPROVAL_SOURCE,
            "catalog_sha256": digest(ROOT / "classical_catalog.json")}


def prepare_proof(state, key, now):
    require_publication_open()
    row = profile(key)
    profiles = state.data.setdefault("classical_profiles", {})
    stored = profiles.get(key)
    if stored and stored != row:
        raise RuntimeError("Classical profile or rights catalog changed after approval")
    identifier = f"5am-proof-{key}-{now.date().isoformat()}"
    existing = proof(state, key)
    if existing:
        return existing
    job = {"identifier": identifier, "theme": "focus", "mode": "classical-proof", "stage": "planned",
           "classical_profile": key, "classical_review": row, "plan": {"minutes": 30}}
    profiles[key] = row
    state.data["jobs"][identifier] = job
    state.save()
    return job


def proof(state, key):
    rows = [job for job in state.data["jobs"].values()
            if job.get("mode") == "classical-proof" and job.get("classical_profile") == key]
    if len(rows) > 1:
        raise RuntimeError("More than one private proof is recorded for the classical profile")
    return rows[0] if rows else None


def check_proof(state, yt, key):
    review = profile(key)
    job = proof(state, key)
    if (state.data.get("classical_profiles", {}).get(key) != review
            or not job or job.get("classical_review") != review or job.get("stage") != "verified"
            or job.get("quality", {}).get("passed") is not True or not job.get("thumbnail_set")):
        raise RuntimeError("Missing processed private proof for the approved classical profile")
    require_no_claim(chapter["id"] for chapter in job.get("chapters", []))
    video_id = job["video_id"]
    status = yt.video(video_id)["status"]
    yt.private_processed(status)
    if not yt.disclosure_confirmed(status, video_id, job.get("disclosure_receipt")):
        raise RuntimeError("Classical private proof disclosure unconfirmed")
    return job


def clearance(state, yt, now):
    require_publication_open()
    if os.environ.get("BGM_CLASSICAL_CHECKS_REVIEWED") != "true":
        raise RuntimeError("Explicit Studio and distribution rights confirmation is required")
    receipts = {}
    for key in APPROVED:
        job = check_proof(state, yt, key)
        receipts[key] = {"video_id": job["video_id"], "channel_id": yt.expected,
                         "actor": os.environ.get("GITHUB_ACTOR"), "checked_at": now.isoformat(),
                         "review": job["classical_review"]}
    state.data["classical_clearance"] = receipts
    state.save()


def eligible(state):
    if claims_ledger()["publication_hold"]:
        return []
    return [key for key in APPROVED if state.data.get("classical_clearance", {}).get(key, {}).get("review") == profile(key)]


def release_gate(state, yt, job):
    require_publication_open()
    require_no_claim(chapter["id"] for chapter in job.get("chapters", []))
    key = job["classical_profile"]
    verified = check_proof(state, yt, key)
    receipt = state.data.get("classical_clearance", {}).get(key, {})
    if (job.get("classical_review") != profile(key) or receipt.get("review") != profile(key)
            or receipt.get("video_id") != verified["video_id"] or receipt.get("channel_id") != yt.expected):
        raise RuntimeError("The classical profile has no matching public release clearance")


def render(job, out, bank, history):
    require_publication_open()
    key = job["classical_profile"]
    if job["classical_review"] != profile(key):
        raise RuntimeError("Classical production differs from its approved profile and rights catalog")
    result = classical.render(out, bank, APPROVED[key][0], job["plan"]["minutes"],
                              with_video=True, history=history, production_id=job["identifier"],
                              approved_repertoire=job["mode"] == "classical-proof")
    (out / "review.mp4").rename(out / "video.mp4")
    result["video_sha256"] = result["quality"]["video"]["sha256"]
    result["quality"]["passed"] = True
    result["license"] = {"piano": result["piano"], "catalog_sha256": profile(key)["catalog_sha256"],
                         "rights_geographies_reviewed": result["rights_geographies_reviewed"],
                         "editions": [chapter["edition_sha256"] for chapter in result["chapters"]]}
    return result


def thumbnail(job, path):
    first = job["chapters"][0]
    mode = APPROVED[job["classical_profile"]][0]
    image = classical.classical_image(mode, first["id"], 0, job.get("art_seed", job["identifier"]))
    if classical.image_fingerprint(image)[1] != first["pixels"]:
        raise RuntimeError("Regenerated thumbnail background differs from the saved classical scene")
    classical.thumbnail(image, classical.LABELS[mode], job["plan"]["minutes"], path)
