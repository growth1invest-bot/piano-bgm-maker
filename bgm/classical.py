"""Offline classical performances for review. This module has no publishing entry point."""

import argparse
import json
import math
import re
import random
from itertools import combinations
import tempfile
import wave
from pathlib import Path

import numpy as np

from .art import fingerprint as image_fingerprint, scene, thumbnail
from .classical_score import attack, catalog, claims_ledger, events, fingerprint, perform, require_no_claim, score
from .media import ffmpeg, piano_wave, run
from .piano import digest, identify, manifest as piano_manifest

SAMPLE_RATE = 44100
TAIL = 1.25
DURATIONS = (30, 40, 50)
PROGRAMS = {
    "A": ("satie-1", "debussy-arabesque", "beethoven-31", "schumann-15-1", "bach-849",
          "schubert-899-3", "beethoven-49-1", "schubert-899-4", "bach-855", "schumann-15-7",
          "bach-853", "schubert-935-2", "debussy-clair", "satie-3"),
    "B": ("satie-2", "bach-853", "beethoven-13", "schubert-935-2",
          "beethoven-49-2", "satie-3", "debussy-clair", "schumann-15-4", "bach-855",
          "schubert-899-4", "schubert-899-3", "schumann-15-7", "debussy-arabesque"),
}
LABELS = {"A": "Classical Piano at Dawn", "B": "Quiet Piano for Reading", "C": "Gymnopédie Jazz Study"}


def audible_seconds(work):
    clock = events(score(work))
    last_attack = max(seconds for _, seconds, msg in clock if attack(msg))
    end = clock[-1][1]
    # Retain a faded piano decay but avoid an extended silent digital hold after the final note.
    first_attack = min(seconds for _, seconds, msg in clock if attack(msg))
    return min(end, last_attack + 4.4) - first_attack


def program(mode, minutes):
    if mode not in PROGRAMS or minutes not in DURATIONS:
        raise ValueError("Only A/B classical suites of 30, 40 or 50 minutes are supported")
    works = catalog()
    ids = [key for key in PROGRAMS[mode] if key not in claims_ledger()["claims"]]
    pool = [(works[key], audible_seconds(works[key]) + TAIL) for key in ids]
    # Keep the quiet opening/ending fixed. Find a timed program without reusing any piece.
    total = minutes * 60
    candidates = {round(pool[0][1] + pool[-1][1]): ((0, len(pool)-1), pool[0][1] + pool[-1][1])}
    for index, (work, duration) in enumerate(pool[1:-1], 1):
        for selected, length in tuple(candidates.values()):
            new_duration = length + duration
            key = round(new_duration)
            new_ids = tuple(sorted((*selected, index)))
            if new_duration > total / 0.94:
                continue
            if key not in candidates or new_ids < candidates[key][0]:
                candidates[key] = new_ids, new_duration

    def rank(candidate):
        selection, length = candidate
        adjacent = sum(pool[a][0]["composer"] == pool[b][0]["composer"]
                       for a, b in zip(selection, selection[1:]))
        energy = sum(pool[i][0]["energy"] == 2 for i in selection)
        return adjacent * 18 + energy * 6 + abs(length - total), selection

    selection, length = min(candidates.values(), key=rank)
    factor = (total - len(selection)*TAIL) / (length - len(selection)*TAIL)
    if not 0.94 <= factor <= 1.07:
        raise ValueError("No curated program fits duration without excessive tempo changes")
    return [(pool[i][0], (pool[i][1] - TAIL)*factor + TAIL, factor) for i in selection]


def varied_program(mode, minutes, identifier, history):
    """Choose a distinct repertoire before spending runner time on synthesis."""
    works = catalog()
    keys = tuple(dict.fromkeys(PROGRAMS[mode] + PROGRAMS["A" if mode == "B" else "B"]))
    blocked = claims_ledger()["claims"]
    pool = []
    for key in keys:
        if key in blocked:
            continue
        work = works[key]
        pool.append((work, audible_seconds(work), fingerprint(events(score(work)))))
    old = [{c["source_contour"] for c in row.get("chapters", []) if "source_contour" in c} for row in history]
    old = [contours for contours in old if contours]
    rng = random.Random(identifier)
    desired = minutes * 60
    eligible = []
    for size in range(6, min(13, len(pool))+1):
        for selected in combinations(pool, size):
            total = sum(duration for _, duration, _ in selected)
            factor = (desired - size*TAIL) / total
            if not 0.975 <= factor <= 1.025:
                continue
            contours = {contour for _, _, contour in selected}
            if any(len(contours & earlier) / min(len(contours), len(earlier)) >= 0.8 for earlier in old):
                continue
            energy = sum(work["energy"] for work, _, _ in selected)
            if energy / size > 1.35 or sum(work["energy"] == 0 for work, _, _ in selected) < 2:
                continue
            preferred = sum(work["id"] in PROGRAMS[mode] for work, _, _ in selected)
            eligible.append((abs(factor-1)*150 + 2*(size-preferred) + rng.random()*7, factor, selected))
    if not eligible:
        raise ValueError("No sufficiently distinct reviewed classical suite fits the requested duration")
    _, factor, selected = min(eligible, key=lambda row: row[0])
    selected = list(selected)
    quiet = [entry for entry in selected if entry[0]["energy"] == 0]
    first, last = rng.sample(quiet, 2)
    middle = [entry for entry in selected if entry not in (first, last)]
    rng.shuffle(middle)
    return [(work, duration*factor + TAIL, factor) for work, duration, _ in (first, *middle, last)]


def stats(path):
    _, log = ffmpeg("-i", path, "-af",
                    "silencedetect=noise=-52dB:d=2.8,loudnorm=I=-18:TP=-2:LRA=12:print_format=json",
                    "-f", "null", "-")
    data = json.loads(re.findall(r'\{\s*"input_i".*?\}', log, re.S)[-1])
    return {"lufs": float(data["input_i"]), "true_peak_dbtp": float(data["input_tp"]),
            "dynamic_range_lu": float(data["input_lra"]),
            "detected_silence_seconds": [float(x) for x in re.findall(r"silence_duration: ([0-9.]+)", log)]}


def inspect_audio(path, expected):
    data = stats(path)
    info = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path))[0])
    audio = info["streams"][0]
    duration = float(info["format"]["duration"])
    if (audio["codec_name"] != "mp3" or int(audio["sample_rate"]) != SAMPLE_RATE or audio["channels"] != 2
            or abs(expected-duration) > 0.15 or not -21.5 <= data["lufs"] <= -15.5
            or not -28 <= data["true_peak_dbtp"] <= -0.8
            or data["detected_silence_seconds"] or not 0 <= data["dynamic_range_lu"] <= 15):
        raise ValueError(f"Audio quality gate failed: {data}, duration {duration}")
    return {**data, "duration_seconds": duration, "codec": "mp3", "sample_rate": SAMPLE_RATE,
            "channels": 2, "sha256": digest(path)}


def render_piece(bank, directory, work, seconds, factor, mode, excerpt):
    require_no_claim([work["id"]])
    performance = perform(score(work), directory / "performance.mid", mode, factor, work["id"])
    return render_performance(bank, directory, work["id"], seconds, performance, excerpt)


def render_performance(bank, directory, name, seconds, performance, excerpt):
    raw = directory / "piano.wav"
    piano_wave(bank, directory / "performance.mid", raw)
    trimmed = directory / "trimmed.wav"
    fade_at = max(0, seconds - (1.6 if excerpt else 0.65))
    lead = performance["first_attack_seconds"]
    ffmpeg("-i", raw, "-af", f"atrim=start={lead:.6f},asetpts=PTS-STARTPTS,apad,"
           f"atrim=duration={seconds:.6f},afade=d=0.15,"
           f"afade=t=out:st={fade_at:.6f}:d={seconds-fade_at:.6f}", "-c:a", "pcm_s16le", trimmed)
    raw.unlink()
    measured = stats(trimmed)
    gain = -18.5 - measured["lufs"]
    peak_reduction = max(0.0, gain + measured["true_peak_dbtp"] + 2.4)
    if not math.isfinite(gain) or not -22 <= gain <= 28:
        raise ValueError(f"Invalid gain for {name}: {gain}")
    normalized = directory / "normalized.wav"
    filters = f"volume={gain}dB"
    if peak_reduction > 0:
        filters += ",aresample=88200,alimiter=limit=0.7586:attack=5:release=55:level=0:latency=1,aresample=44100"
    ffmpeg("-i", trimmed, "-af", filters, "-c:a", "pcm_s16le", normalized)
    trimmed.unlink()
    measured = stats(normalized)
    if (not -22 <= measured["lufs"] <= -16.5 or measured["true_peak_dbtp"] > -2
            or measured["detected_silence_seconds"]):
        raise ValueError(f"Chapter failed audio quality gate: {name} {measured}")
    with wave.open(str(normalized), "rb") as wav:
        first = np.frombuffer(wav.readframes(1), dtype="<i2").astype(int)
        wav.setpos(wav.getnframes()-1)
        last = np.frombuffer(wav.readframes(1), dtype="<i2").astype(int)
    if max(np.max(np.abs(first)), np.max(np.abs(last))) > 65:
        raise ValueError("Chapter boundary has a waveform discontinuity")
    return normalized, {**performance, **measured, "gain_db": round(gain, 2), "predicted_peak_reduction_db": round(peak_reduction, 2)}


def chapter_time(seconds):
    seconds = int(seconds)
    return f"{seconds//60:02d}:{seconds%60:02d}"


def metadata(mode, minutes, chapters, piano, excerpt):
    title = f"{LABELS[mode]} | {minutes} min · 5AM STUDIO" if not excerpt else f"{LABELS[mode]} | Listening study"
    composer_lines = "\n".join(f"{chapter_time(ch['start'])} {ch['composer']} — {ch['title']}" for ch in chapters)
    credit_lines = "\n".join(ch["credit"] for ch in chapters)
    soundfont_credit = piano.credit.replace("rendered from original MIDI", "rendered from adapted score MIDI")
    treatment = {"A": "Score-faithful phrasing and touch", "B": "Softened dynamics and rebalanced piano voicing",
                 "C": "Original jazz voicings beneath Satie’s written melody"}[mode]
    description = (f"作業・読書用のクラシックピアノ。楽譜をもとに独自の演奏データを制作しました。\n"
                   f"{treatment}. Piano performances are digitally generated.\n\n"
                   f"{composer_lines}\n\n{credit_lines}\n"
                   f"Changes: {treatment}. Audio rendered, gain-matched and faded for continuous listening.\n"
                   f"{soundfont_credit}")
    if len(title.encode("utf-16-le")) > 200 or len(description.encode()) > 5000:
        raise ValueError("YouTube metadata length exceeded")
    return {"title": title, "description": description, "containsSyntheticMedia": True,
            "tags": ["classical piano", "reading music", "作業用BGM", "5AM STUDIO"],
            "playlist": "Classical Piano for Focus | 作業用クラシック",
            "publication_eligible": False, "approval": "required",
            "rights_geographies_reviewed": ["JP", "US", "EU"]}


def check_similarity(chapters, history):
    contours = {chapter["source_contour"] for chapter in chapters}
    if len(contours) != len(chapters):
        raise ValueError("Repeated source structure in the same suite")
    for prior in history:
        previous = {chapter["source_contour"] for chapter in prior.get("chapters", []) if "source_contour" in chapter}
        if previous and len(contours & previous) / min(len(previous), len(contours)) >= 0.8:
            raise ValueError("Source repertoire overlaps substantially with a previous suite")


def video(out, artwork, audio, total):
    entries = "".join(f"file '{image.name}'\nduration {seconds:.6f}\n" for image, seconds in artwork)
    listing = out / "pictures.txt"
    listing.write_text(entries + f"file '{artwork[-1][0].name}'\n")
    target = out / "review.mp4"
    ffmpeg("-f", "concat", "-safe", 1, "-i", listing, "-i", audio, "-vf", "fps=1,format=yuv420p",
           "-t", total, "-c:v", "libx264", "-preset", "ultrafast", "-crf", 23, "-threads", 2,
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", target)
    info = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(target))[0])
    visuals, sound = info["streams"]
    if (visuals["codec_name"] != "h264" or (visuals["width"], visuals["height"]) != (1920, 1080)
            or sound["codec_name"] != "aac" or sound["channels"] != 2
            or abs(float(info["format"]["duration"]) - total) > 0.2):
        raise ValueError("Video format or duration failed validation")
    ffmpeg("-v", "error", "-xerror", "-i", target, "-f", "null", "-")
    return {"duration_seconds": float(info["format"]["duration"]), "resolution": "1920x1080",
            "video_codec": "h264", "audio_codec": "aac", "sha256": digest(target)}


def classical_image(mode, work, index, production_id=None):
    seed = f"classical-{mode}-{work}"
    if production_id:
        seed = f"{seed}-{production_id}"
    return scene(seed, index, "water" if mode == "B" else "ridge",
                 (index//2 + (1 if mode == "B" else 0)) % 6)


def check_art(chapters, history):
    opening = int(chapters[0]["visual"], 16)
    for row in history:
        previous = row.get("chapters", [])
        if previous and previous[0].get("visual"):
            if (opening ^ int(previous[0]["visual"], 16)).bit_count() < 11:
                raise ValueError("Opening image is too similar to an earlier dedicated-channel video")


def render(out, bank, mode, minutes=30, excerpt=False, with_video=False, history=(),
           production_id=None, *, approved_repertoire=False):
    _, piano = identify(bank)
    pieces = [(catalog()["satie-1"], 69.0, 1.0)] if excerpt else program(mode, minutes)
    if production_id and not approved_repertoire:
        pieces = varied_program(mode, minutes, production_id, history)
    art_seed = production_id
    if production_id:
        first = pieces[0][0]["id"]
        for attempt in range(24):
            art_seed = f"{production_id}-{attempt}"
            visual, _ = image_fingerprint(classical_image(mode, first, 0, art_seed))
            try:
                check_art([{"visual": visual}], history)
            except ValueError:
                continue
            break
        else:
            raise ValueError("Could not find an opening image distinct from the channel history")
    out.mkdir(parents=True, exist_ok=False)
    chapters = []
    artwork = []
    start = 0.0
    name = f"5AM-STUDIO-classical-{mode}-{'study' if excerpt else f'{minutes}min'}.mp3"
    output = out / name
    with tempfile.TemporaryDirectory(prefix="classical-", dir=out) as temporary:
        tmp = Path(temporary)
        paths = []
        for index, (work, seconds, factor) in enumerate(pieces):
            part = tmp / str(index)
            part.mkdir()
            wav, report = render_piece(bank, part, work, seconds, factor, mode, excerpt)
            paths.append(wav)
            (part / "performance.mid").replace(out / f"{index:02}-{work['id']}.mid")
            image = classical_image(mode, work["id"], index, art_seed)
            visual, pixels = image_fingerprint(image)
            if index == 0:
                thumbnail(image, LABELS[mode], minutes if not excerpt else 1, out / "thumbnail.jpg")
            if with_video:
                picture = out / f"art-{index:02}.png"
                image.save(picture)
                artwork.append((picture, seconds))
            chapters.append({**report, "id": work["id"], "title": work["title"], "composer": work["composer"],
                             "credit": work["credit"], "edition_sha256": work["sha256"],
                             "start": round(start, 4), "end": round(start+seconds, 4),
                             "visual": visual, "pixels": pixels})
            start += seconds
        check_similarity(chapters, history)
        if production_id:
            check_art(chapters, history)
        manifest = metadata(mode, minutes, chapters, piano, excerpt)
        if production_id:
            manifest["identifier"] = production_id
            manifest["art_seed"] = art_seed
            manifest["title"] = f"{LABELS[mode]} | {minutes} min · {production_id[-10:]}"
            manifest["description"] += f"\nProduction ID: {production_id}"
            if len(manifest["description"].encode()) > 5000:
                raise ValueError("YouTube metadata length exceeded")
        listing = tmp / "audio.txt"
        listing.write_text("".join(f"file '{path.relative_to(tmp)}'\n" for path in paths))
        total = 69 if excerpt else minutes * 60
        ffmpeg("-f", "concat", "-safe", 1, "-i", listing, "-t", total, "-map_metadata", "-1",
               "-metadata", f"title={manifest['title']}", "-metadata", "artist=5AM STUDIO",
               "-metadata", f"comment={manifest['description']}", "-c:a", "libmp3lame", "-b:a", "160k", output)
        report = inspect_audio(output, total)
        if with_video:
            report["video"] = video(out, artwork, output, total)
        result = {**manifest, "mode": mode, "excerpt": excerpt, "chapters": chapters,
                  "piano": piano_manifest(piano), "quality": report,
                  "qa_scope": "Offline structure and signal gates. Listening and release clearance are pending."}
        (out / "manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--mode", required=True, choices=list(LABELS))
    parser.add_argument("--minutes", type=int, choices=DURATIONS, default=30)
    parser.add_argument("--excerpt", action="store_true")
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--history", action="append", type=Path, default=[])
    args = parser.parse_args()
    if args.mode == "C" and not args.excerpt:
        parser.error("C is a jazz study only and requires --excerpt")
    history = [json.loads(path.read_text()) for path in args.history]
    result = render(args.out, args.bank, args.mode, args.minutes, args.excerpt, args.video, history)
    print(json.dumps({"mode": args.mode, "quality": result["quality"],
                      "chapters": [ch["id"] for ch in result["chapters"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
