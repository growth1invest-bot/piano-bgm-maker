"""Render and validate the new piano form offline, with separate audit evidence."""

import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
from random import Random
import tempfile

import mido

from .classical import inspect_audio, render_performance
from .classical_form import write_score
from .classical_score import ROOT, attack, events
from .media import ffmpeg
from .piano import digest, identify, manifest as piano_manifest

MODES = {
    "song": [(0, (0, 0, 0), "song", 108)],
    "broken": [(-2, (2, 1, 2), "broken", 115)],
    "return": [(2, (1, 2, 1), "song", 113)],
    "suite": [
        (0, (0, 0, 0), "song", 153), (-2, (2, 1, 2), "broken", 144),
        (2, (1, 2, 1), "song", 148), (-1, (2, 2, 0), "broken", 154),
        (-3, (1, 1, 2), "song", 146), (0, (0, 2, 1), "broken", 155),
        (3, (2, 0, 1), "song", 147), (-2, (0, 1, 2), "broken", 156),
        (1, (1, 0, 0), "song", 145), (-3, (2, 2, 2), "broken", 153),
        (2, (1, 1, 0), "broken", 149), (0, (0, 1, 1), "song", 150),
    ],
}


def contour(pitches):
    return tuple(b-a for a, b in zip(pitches, pitches[1:]))


def skyline(path):
    highest = {}
    for beat, _, msg in events(mido.MidiFile(path)):
        if attack(msg):
            highest[beat] = max(highest.get(beat, 0), msg.note)
    return list(highest.items())


def fragments(pitches, size=11):
    intervals = contour(pitches)
    return {intervals[i:i+size] for i in range(len(intervals)-size+1) if len(set(intervals[i:i+size])) > 3}


def audited_fragments():
    return set().union(*(fragments([pitch for _, pitch in skyline(path)])
                         for path in (ROOT / "classical_scores").glob("*.mid")))


def step_ratio(pitches):
    intervals = contour(pitches)
    return round(sum(0 < abs(i) <= 2 for i in intervals) / max(1, len(intervals)), 4)


def related_contours(first, second):
    """Guard against edits of the same passage even when the ornament count changes."""
    return first == second or SequenceMatcher(None, first, second, autojunk=False).ratio() >= 0.86


def render(out, bank, mode, *, production_id=None, history=()):
    _, piano = identify(bank)
    references = audited_fragments()
    out.mkdir(parents=True, exist_ok=False)
    movements = []
    encountered = set()
    prior = [tuple(chapter["composition_intervals"]) for row in history
             for chapter in row.get("chapters", []) if chapter.get("composition_intervals")]
    rng = Random(production_id)
    movements_plan = MODES[mode]
    if production_id:
        movements_plan = [(key, tuple(rng.randrange(3) for _ in range(3)), groove, seconds)
                          for key, _, groove, seconds in movements_plan]
    with tempfile.TemporaryDirectory(prefix="form-", dir=out) as temporary:
        scratch = Path(temporary)
        listing = []
        for index, (key, theme, groove, seconds) in enumerate(movements_plan):
            movement = scratch / str(index)
            movement.mkdir()
            score = movement / "performance.mid"
            for attempt in range(48 if production_id else 1):
                variation = f"{production_id}:{index}:{attempt}" if production_id else None
                try:
                    info = write_score(score, theme, key, groove, seconds, f"v4-{index}", variation=variation)
                except ValueError:
                    if not production_id:
                        raise
                    theme = tuple(rng.randrange(3) for _ in range(3))
                    continue
                lead = info["upper_voice"]
                shape = contour(lead)
                if (shape and len(set(lead)) >= 6 and shape not in encountered
                        and not fragments(lead) & references
                        and (not production_id or not any(related_contours(shape, old) for old in prior))):
                    break
                if production_id:
                    theme = tuple(rng.randrange(3) for _ in range(3))
            else:
                raise ValueError("Melody failed originality or variety checks")
            encountered.add(shape)
            if production_id:
                prior.append(shape)
            info["melody_step_ratio"] = step_ratio(lead)
            wav, checks = render_performance(bank, movement, f"movement {index+1}", seconds, info,
                                              excerpt=index+1 == len(movements_plan))
            info["quality"] = {name: checks[name] for name in ("lufs", "true_peak_dbtp", "dynamic_range_lu",
                                                             "detected_silence_seconds")}
            info["midi_sha256"] = digest(score)
            info["start_seconds"] = sum(row["duration_seconds"] for row in movements)
            movements.append(info)
            score.replace(out / f"movement-{index+1:02}.mid")
            listing.append(f"file '{wav.relative_to(scratch)}'\n")
        concat = scratch / "tracks.txt"
        concat.write_text("".join(listing))
        label = "Morning Studies — original piano" if mode == "suite" else f"Original piano — {mode} study"
        filename = f"5AM-STUDIO-Morning-Studies-30min.mp3" if mode == "suite" else f"5AM-STUDIO-v4-{mode}.mp3"
        audio = out / filename
        duration = sum(row["duration_seconds"] for row in movements)
        ffmpeg("-f", "concat", "-safe", 1, "-i", concat, "-t", duration, "-map_metadata", "-1",
               "-c:a", "libmp3lame", "-b:a", "160k", "-metadata", f"title={label}",
               "-metadata", "artist=5AM STUDIO", "-metadata", f"comment={piano.credit}", audio)
        report = {"quality": inspect_audio(audio, duration), "movements": movements, "piano": piano_manifest(piano),
                  "source_works": [], "publication_eligible": False, "composition": "original-phrase-form-v4",
                  "reference_check": {"scope": "repository classical scores; onset skyline heuristic",
                                      "compared_distinct_interval_fragments": len(references), "match_count": 0}}
    (out/"manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    return report


def measure(paths):
    """Measure MIDI onset contours. Highest onset is only a proxy for the written soprano."""
    summary = []
    for path in paths:
        line = skyline(path)
        beats, pitches = zip(*line)
        velocities = [msg.velocity for _, _, msg in events(mido.MidiFile(path)) if attack(msg)]
        gaps = Counter(round(b-a, 2) for a, b in zip(beats, beats[1:]))
        summary.append({"attacks": len(line), "duration_beats": round(beats[-1]-beats[0], 3),
                        "step_ratio": step_ratio(pitches), "register": max(pitches)-min(pitches),
                        "velocity_span": max(velocities)-min(velocities),
                        "onset_spacing_classes": len(gaps), "most_common_spacing": gaps.most_common(3)})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--mode", choices=MODES, required=True)
    args = parser.parse_args()
    result = render(args.out, args.bank, args.mode)
    print(json.dumps({"quality": result["quality"], "movements": len(result["movements"]),
                      "reference_check": result["reference_check"]}))


if __name__ == "__main__":
    main()
