"""Produce offline piano miniatures from harmony, without score or audio imports."""

import argparse
import json
import random
import tempfile
from pathlib import Path

import mido

from .classical import inspect_audio, render_performance
from .media import ffmpeg
from .piano import digest, identify, manifest as piano_manifest

TPB = 480
SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
}
# Four-bar harmonic functions. Each eight-bar phrase takes two different paths.
PERIODS = {
    "period": ((0, 4, 5, 2, 3, 1, 4, 0), (5, 2, 3, 0, 1, 5, 3, 4),
               (0, 3, 2, 5, 1, 3, 4, 0)),
    "chamber-jazz": ((0, 5, 1, 4, 2, 5, 1, 4), (5, 3, 2, 5, 1, 4, 0, 4),
                     (0, 3, 2, 5, 1, 4, 0, 0)),
}


def compose(path, style, seed, bars=24, seconds=None):
    if style not in PERIODS or bars not in (24, 32, 40):
        raise ValueError("Choose a supported miniature style and 24, 32 or 40 bars")
    rng = random.Random(f"original-miniature-v1:{style}:{seed}")
    jazz = style == "chamber-jazz"
    mode = rng.choice(("major", "minor")) if not jazz else "major"
    scale = SCALES[mode]
    key = rng.choice((0, 2, 5, 7, 9))
    meter = 4 if jazz else 3
    if seconds is None:
        tempo = mido.bpm2tempo(rng.randrange(62, 68))
    else:
        tempo = round((seconds - 0.7) * 1e6 / (bars*meter))
        if tempo <= 0 or not 60 <= mido.tempo2bpm(tempo) <= 70:
            raise ValueError("Target duration exceeds the miniature tempo range")
    notes = []
    soprano = []
    functions = []
    previous = 72 + key % 3
    motif = [1, rng.choice((1, 2)), -1, rng.choice((-2, -1))]
    layout = PERIODS[style]

    def note(bar, beat, duration, pitch, velocity):
        beginning = bar * meter * TPB + round(beat * TPB)
        end = beginning + round(duration * TPB)
        notes.append((beginning, end, pitch, velocity))

    for bar in range(bars):
        phrase, position = divmod(bar, 8)
        shape = 2 if phrase == bars//8-1 else 0 if phrase == 0 else 1 + (phrase-1) % 2
        function = layout[shape][position]
        final = bar == bars-1
        pcs = {(key + scale[(function + offset) % 7]) % 12 for offset in ((0, 2, 4, 6, 8) if jazz else (0, 2, 4))}
        if function == 4:
            # Raised leading tone creates the dominant in the minor mode.
            pcs.discard((key + scale[6]) % 12)
            pcs.add((key + 11) % 12)
        bass = next(n for n in range(40, 52) if n % 12 == (key + scale[function]) % 12)
        thirds = [n for n in range(52, 65) if n % 12 in pcs and n > bass + 3]
        first = thirds[(bar // 2) % min(2, len(thirds))]
        second = next(n for n in range(first+3, 70) if n % 12 in pcs)
        accent = (0, 1, 3, 4, 2, 1, 0, -2)[position]
        note(bar, 0, meter - 0.24 if final else 1.58, bass, 45 + accent)
        if jazz:
            offset = 0.65 if position % 2 else 0.85
            note(bar, offset, 1.5, first, 42 + accent)
            note(bar, offset + 0.08, 1.4, second, 40 + accent)
            if not final:
                note(bar, 2.57, 1.12, bass + 12, 37 + accent)
        else:
            note(bar, 0.82, 1.48, first, 43 + accent)
            note(bar, 1.74, 1.08, second, 42 + accent)
        motion = motif[position % len(motif)] * (1 if shape != 1 else -1)
        anchor = previous + motion * 2
        allowed = [n for n in range(max(66, second + 3), 83) if n % 12 in pcs]
        if final:
            allowed = [n for n in allowed if n % 12 == key]
            if not allowed:
                allowed = [next(n for n in range(83, 95) if n % 12 == key)]
        pitch = min(allowed, key=lambda n: (abs(n-anchor), abs(n-74)))
        note(bar, 0, meter - 0.16 if final else 1.18, pitch, 59 + accent)
        soprano.append(pitch)
        functions.append(function)
        if position in (0, 2, 3, 5, 6) and not final:
            # The answer starts from scale neighbors generated for this miniature.
            direction = 1 if motion > 0 else -1
            passing = next((n for n in (pitch + direction, pitch + 2*direction)
                            if (n-key) % 12 in scale and n >= second+3), pitch)
            note(bar, 2.12 if jazz else 1.62, 0.78, passing, 52 + accent)
        previous = pitch

    if max(abs(b-a) for a, b in zip(soprano, soprano[1:])) > 12:
        raise ValueError("Melody exceeded the register-leap limit")
    by_pitch = {}
    for start, end, pitch, velocity in sorted(notes):
        if start < by_pitch.get(pitch, -1) or not 24 <= velocity <= 85 or end <= start:
            raise ValueError("Invalid or overlapping piano articulation")
        by_pitch[pitch] = end
    midi = mido.MidiFile(ticks_per_beat=TPB)
    track = midi.add_track(name="5AM STUDIO original piano")
    track.append(mido.MetaMessage("set_tempo", tempo=tempo))
    track.append(mido.MetaMessage("time_signature", numerator=meter, denominator=4))
    track.append(mido.Message("program_change", program=0))
    last = 0
    messages = sorted(event for start, end, pitch, velocity in notes
                      for event in ((start, 1, pitch, velocity), (end, 0, pitch, 0)))
    for tick, on, pitch, velocity in messages:
        track.append(mido.Message("note_on" if on else "note_off", note=pitch, velocity=velocity, time=tick-last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=bars*meter*TPB-last))
    midi.save(path)
    return {"first_attack_seconds": 0.0, "duration_seconds": round(bars*meter*tempo/1e6 + 0.7, 6),
            "meter": meter, "bars": bars, "bpm": round(mido.tempo2bpm(tempo), 2),
            "harmony_functions": functions, "soprano": soprano, "notes": len(notes), "mode": mode,
            "midi_sha256": digest(path)}


def render(out, bank, style, seed, bars=24, *, suite=False):
    _, piano = identify(bank)
    out.mkdir(parents=True, exist_ok=False)
    count = (12 if style == "chamber-jazz" else 16) if suite else 1
    scores = []
    shapes = set()
    paths = []
    with tempfile.TemporaryDirectory(prefix="audio-", dir=out) as temporary:
        root = Path(temporary)
        for index in range(count):
            work = root / f"{index:02}"
            work.mkdir()
            length = 1800/count if suite else None
            for variation in range(24):
                movement_seed = f"{seed}:{index+1}:{variation}" if suite else seed
                score = compose(work/"performance.mid", style, movement_seed, 40 if suite else bars, length)
                shape = tuple(b-a for a, b in zip(score["soprano"], score["soprano"][1:]))
                if shape not in shapes:
                    shapes.add(shape)
                    break
            else:
                raise ValueError("Could not compose a distinct movement melody")
            score["seed"] = movement_seed
            score["start_seconds"] = round(sum(row["duration_seconds"] for row in scores), 4)
            audio, _ = render_performance(bank, work, style, score["duration_seconds"], score, True)
            paths.append(audio)
            scores.append(score)
            midi = out/(f"original-{index+1:02}.mid" if suite else "original.mid")
            (work/"performance.mid").replace(midi)
        listing = root/"audio.txt"
        listing.write_text("".join(f"file '{path.relative_to(root)}'\n" for path in paths))
        output = out/f"5AM-STUDIO-{style}.mp3"
        length = 1800 if suite else scores[0]["duration_seconds"]
        ffmpeg("-f", "concat", "-safe", 1, "-i", listing, "-t", length,
               "-c:a", "libmp3lame", "-b:a", "160k", "-map_metadata", "-1",
               "-metadata", "artist=5AM STUDIO", "-metadata", f"comment={piano.credit}", output)
        quality = inspect_audio(output, length)
    result = {"composition_method": "original-miniature-v1", "style": style, "seed": seed,
              "source_works": [], "source_recordings": [], "publication_eligible": False,
              "movements": scores, "quality": quality, "piano": piano_manifest(piano),
              "generated_music_disclosure": True}
    (out/"manifest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--style", choices=PERIODS, required=True)
    parser.add_argument("--seed", required=True)
    parser.add_argument("--bars", type=int, choices=(24, 32, 40), default=24)
    parser.add_argument("--suite", action="store_true", help="Compose a full 30-minute multi-movement suite")
    args = parser.parse_args()
    result = render(args.out, args.bank, args.style, args.seed, args.bars, suite=args.suite)
    print(json.dumps(result["quality"]))


if __name__ == "__main__":
    main()
