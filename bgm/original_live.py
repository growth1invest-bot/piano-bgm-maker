"""Independent approval and Content ID gate for the original Ver.4 piano profile."""

import os
import hashlib
import requests

from . import classical, classical_form_review as form
from .art import fingerprint, scene
from .piano import PIANOS, digest, identify
from .proof_release import check_visibility

KEY = "original-classical"
APPROVAL = "https://github.com/growth1invest-bot/piano-bgm-maker/issues/3#issuecomment-7719012957"
ARTIFACT = "https://api.github.com/repos/growth1invest-bot/piano-bgm-maker/actions/artifacts/16761051277/zip"
APPROVED = {
    "mode": "Morning Studies Ver.4",
    "piano": "yamaha",
    "version": 4,
    "approved_audio_sha256": "ad7b089552c9a3481e16000080dac4ab70d225c3d9a1f4ba2cdb18dea07ea0f3",
    "approval_source": APPROVAL,
    "approved_audio_artifact": 16761051277,
    "approved_render_commit": "67f70773f87d2c90423d284ca401d7c22e1c47a8",
    "soundfont_sha256": PIANOS["yamaha"].sha256,
}


class DistributionBlocked(RuntimeError):
    """YouTube reported a restriction affecting the original profile."""


def profile(key):
    if key != KEY:
        raise ValueError("Unknown original profile")
    return APPROVED.copy()


def prepare_proof(state, key, now):
    review = profile(key)
    saved = state.data.get("original_classical_profile")
    if saved is not None and saved != review:
        raise RuntimeError("The original classical approval does not match the saved profile")
    identifier = "5am-original-classical-proof-v4"
    if identifier in state.data["jobs"]:
        return state.data["jobs"][identifier]
    job = {"identifier": identifier, "theme": "focus", "mode": "form-proof", "stage": "planned",
           "classical_profile": key, "classical_review": review, "plan": {"identifier": identifier, "minutes": 30}}
    state.data["original_classical_profile"] = review
    state.data["jobs"][identifier] = job
    state.save()
    return job


def verify_repertoire(row):
    proof = row["mode"] == "form-proof"
    if (row.get("classical_review") != APPROVED or row.get("quality", {}).get("passed") is not True
            or row.get("license", {}).get("source_works") != []
            or row["license"].get("soundfont_sha256") != APPROVED["soundfont_sha256"]
            or (proof and row.get("audio_sha256") != APPROVED["approved_audio_sha256"])):
        raise RuntimeError("Original classical provenance or quality evidence did not match")


def check_proof(state, yt, key):
    proof = state.data["jobs"].get("5am-original-classical-proof-v4", {})
    if (state.data.get("original_classical_profile") != profile(key) or (proof.get("stage") != "verified" and not proof.get("approved_release"))
            or not proof.get("thumbnail_set") or not proof.get("video_id")):
        raise RuntimeError("The approved Morning Studies proof has not been verified privately")
    verify_repertoire(proof)
    video_id = proof["video_id"]
    video = yt.video(video_id)
    status = video["status"]
    check_visibility(yt, proof, status)
    if not yt.disclosure_confirmed(status, video_id, proof.get("disclosure_receipt")):
        raise RuntimeError("Morning Studies disclosure has not been verified")
    return proof


def clearance(state, yt, now):
    if os.environ.get("BGM_FORM_CHECKS_REVIEWED") != "true":
        raise RuntimeError("Studio Content ID and distribution confirmation is required")
    proof = check_proof(state, yt, KEY)
    check_distribution(yt, proof["video_id"])
    state.data["original_classical_clearance"] = {
        "video_id": proof["video_id"], "channel_id": yt.expected, "review": profile(KEY),
        "actor": os.environ.get("GITHUB_ACTOR"), "checked_at": now.isoformat()}
    state.save()


def eligible(state):
    return (not state.data.get("original_classical_rights_hold")
            and state.data.get("original_classical_profile") == APPROVED
            and state.data.get("original_classical_clearance", {}).get("review") == APPROVED)


def release_gate(state, yt, job):
    record = state.data.get("original_classical_clearance", {})
    if not eligible(state) or job.get("classical_review") != APPROVED:
        raise RuntimeError("Original classical publication requires independent Studio clearance")
    proof = check_proof(state, yt, KEY)
    if record.get("channel_id") != yt.expected or record.get("video_id") != proof["video_id"]:
        raise RuntimeError("Original classical clearance does not match the verified channel and proof")
    check_distribution(yt, proof["video_id"])


def check_distribution(yt, video_id):
    items = yt.data("GET", "videos", params={"part": "contentDetails", "id": video_id})["items"]
    if len(items) != 1 or items[0]["id"] != video_id:
        raise RuntimeError("Could not verify original classical distribution details")
    rights = items[0]["contentDetails"]
    if rights.get("regionRestriction") or rights.get("licensedContent"):
        raise DistributionBlocked("YouTube reported a distribution restriction or partner-claimed content")


def download_proof(path):
    token = os.environ.get("BGM_FORM_ARTIFACT_TOKEN")
    if not token:
        raise RuntimeError("An Actions artifact read token is required for the approved MP3")
    try:
        with requests.get(ARTIFACT, headers={"Authorization": f"Bearer {token}",
                                            "Accept": "application/vnd.github+json"},
                          stream=True, timeout=(15, 90)) as response:
            if response.status_code != 200:
                raise RuntimeError(f"Approved MP3 download failed (HTTP {response.status_code})")
            length = 0
            with path.open("wb") as target:
                for chunk in response.iter_content(chunk_size=1024*1024):
                    length += len(chunk)
                    if length > 38_000_000:
                        raise ValueError("Unexpected approved MP3 size")
                    target.write(chunk)
    except requests.RequestException:
        raise RuntimeError("The approved MP3 could not be downloaded") from None
    if digest(path) != APPROVED["approved_audio_sha256"]:
        raise ValueError("The downloaded MP3 differs from the owner-approved artifact")


def picture(seed, index):
    return scene(seed, index, "water" if index % 2 else "ridge", (1+index//3) % 6)


def thumbnail(job, path):
    image = picture(job["art_seed"], 0)
    if fingerprint(image)[1] != job["chapters"][0]["pixels"]:
        raise RuntimeError("Regenerated original classical artwork differs")
    classical.thumbnail(image, "Morning Studies", 30, path)


def render(job, out, bank, history):
    if job["classical_review"] != APPROVED:
        raise ValueError("Unknown original piano approval")
    piano_key, piano = identify(bank)
    if piano_key != APPROVED["piano"]:
        raise ValueError("The original profile requires the licensed and approved Yamaha SoundFont")
    identifier = job["identifier"]
    proof = job["mode"] == "form-proof"
    movements = form.MODES["suite"]
    if proof:
        out.mkdir(parents=True, exist_ok=False)
        audio = out/"approved.mp3"
        download_proof(audio)
        audio_checks = classical.inspect_audio(audio, 1800)
        references = form.audited_fragments()
        assembled = []
        for i, (key, theme, groove, seconds) in enumerate(movements):
            evidence = form.write_score(out/f"movement-{i+1:02}.mid", theme, key, groove, seconds, f"v4-{i}")
            if form.fragments(evidence["upper_voice"]) & references:
                raise ValueError("Approved musical evidence failed the reference audit")
            assembled.append(evidence)
    else:
        report = form.render(out, bank, "suite", production_id=identifier, history=history)
        audio = out/"5AM-STUDIO-Morning-Studies-30min.mp3"
        audio_checks = report["quality"]
        assembled = report["movements"]
    if any(row.get("audio_sha256") == audio_checks["sha256"] for row in history):
        raise ValueError("Identical audio was already processed")
    chapters = []
    images = []
    start = 0
    for attempt in range(24):
        seed = f"original-v4/{identifier}/{attempt}"
        visual, pixels = fingerprint(picture(seed, 0))
        try:
            classical.check_art([{"visual": visual, "pixels": pixels}], history)
        except ValueError:
            continue
        break
    else:
        raise ValueError("Could not generate distinct original classical artwork")
    for i, evidence in enumerate(assembled):
        seconds = evidence["duration_seconds"]
        image = picture(seed, i)
        visual, pixels = fingerprint(image)
        path = out/f"scene-{i:02}.png"
        image.save(path)
        images.append((path, seconds))
        chapters.append({"id": f"original-{i+1}", "start": start, "end": start+seconds,
                         "visual": visual, "pixels": pixels,
                         "composition_intervals": form.contour(evidence["upper_voice"])})
        start += seconds
    classical.thumbnail(picture(seed, 0), "Morning Studies", 30, out/"thumbnail.jpg")
    video_checks = classical.video(out, images, audio, 1800)
    (out/"review.mp4").rename(out/"video.mp4")
    title = "Morning Studies | 30 min · Original Classical Piano"
    if not proof:
        # Stable assignment keeps retries in the same experimental arm.
        variant = hashlib.sha256(identifier.encode("utf-8")).digest()[0] % 2
        if variant:
            title = f"Soft Classical Piano for Reading | Morning Studies · 30 Min 読書用ピアノBGM · {identifier[-10:]}"
        else:
            title += f" · {identifier[-10:]}"
    description = ("Original classical piano in twelve connected movements.\n"
                   "読書や作業向けの完全オリジナルピアノ全12楽章。\n"
                   f"Music is digitally generated.\n{piano.credit}\n"
                   f"Production ID: {identifier}")
    return {"title": title, "description": description, "tags": ["original piano", "5AM STUDIO", "classical"],
            "quality": {**audio_checks, "video": video_checks, "passed": True},
            "license": {"source_works": [], "soundfont_sha256": piano.sha256,
                        "soundfont_license": piano.spdx, "soundfont_credit": piano.credit},
            "chapters": chapters, "audio_sha256": audio_checks["sha256"],
            "video_sha256": video_checks["sha256"], "art_seed": seed}
