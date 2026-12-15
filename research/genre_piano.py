"""Offline piano sketches. No publishing, network, or production-state dependencies."""

import argparse
import json
import random
from collections import Counter
from dataclasses import dataclass
from itertools import combinations, groupby
from pathlib import Path

import mido

from bgm.listening import analyze, encode
from bgm.media import piano_wave
from bgm.music import Note, TPB
from bgm.piano import digest, identify, manifest

# Root and intervals. Three-note comping preserves the third and seventh where present.
CHORDS = {
    "C": (0, (0, 4, 7)), "C/E": (0, (0, 4, 7)), "C6": (0, (0, 4, 7, 9)),
    "Cmaj7": (0, (0, 4, 7, 11)), "Cm": (0, (0, 3, 7)), "Cm/Eb": (0, (0, 3, 7)),
    "Cm7": (0, (0, 3, 7, 10)), "D7": (2, (0, 4, 7, 10)), "Dm7": (2, (0, 3, 7, 10)),
    "Dø": (2, (0, 3, 6, 10)), "Eb": (3, (0, 4, 7)), "Ebmaj7": (3, (0, 4, 7, 11)),
    "Em7": (4, (0, 3, 7, 10)), "F": (5, (0, 4, 7)), "Fm": (5, (0, 3, 7)),
    "Fm7": (5, (0, 3, 7, 10)), "Fmaj7": (5, (0, 4, 7, 11)), "G": (7, (0, 4, 7)),
    "G7": (7, (0, 4, 7, 10)), "Gm7": (7, (0, 3, 7, 10)), "G/B": (7, (0, 4, 7)),
    "Am": (9, (0, 3, 7)), "Am7": (9, (0, 3, 7, 10)), "A7": (9, (0, 4, 7, 10)),
    "Ab": (8, (0, 4, 7)), "Bb": (10, (0, 4, 7)), "Bb7": (10, (0, 4, 7, 10)),
}
INVERSIONS = {"C/E": 4, "Cm/Eb": 3, "G/B": 11}

# Newly authored lead cells, in a common C reference register. Each cell is one measure.
# Start and end are chord tones. Interior passing/neighbor tones belong to the written motif.
POP = {
    "verse": (
        ("C", (72, 74, 76, 79)), ("G/B", (79, 81, 79, 74)),
        ("Am", (72, 76, 74, 72)), ("F", (69, 71, 72, 77)),
        ("C/E", (76, 74, 72, 79)), ("Dm7", (77, 76, 74, 72)),
        ("F", (72, 74, 76, 77)), ("G", (79, 77, 76, 74)),
    ),
    "lift": (
        ("Am", (76, 79, 81, 84)), ("F", (81, 79, 77, 81)),
        ("C/E", (79, 76, 79, 84)), ("G", (83, 81, 79, 74)),
        ("Dm7", (77, 79, 81, 84)), ("F", (81, 84, 86, 89)),
        ("G7", (86, 84, 83, 79)), ("G", (79, 81, 83, 86)),
    ),
    "hook": (
        ("C", (84, 79, 81, 84)), ("G/B", (83, 79, 81, 86)),
        ("Am", (84, 81, 79, 76)), ("F", (77, 79, 81, 84)),
        ("Dm7", (86, 84, 81, 77)), ("F", (81, 79, 77, 72)),
        ("G7", (74, 77, 76, 71)), ("C", (72, 74, 76, 72)),
    ),
    "bridge": (
        ("Fmaj7", (76, 77, 79, 81)), ("Em7", (79, 74, 76, 71)),
        ("Dm7", (72, 74, 76, 77)), ("Am", (76, 74, 72, 69)),
        ("F", (69, 72, 74, 77)), ("C/E", (76, 79, 81, 84)),
        ("D7", (81, 78, 76, 74)), ("G7", (77, 76, 74, 71)),
    ),
}
VELOCITY = {
    "drive": (
        ("Cm", (72, 74, 75, 79)), ("Ab", (80, 79, 77, 75)),
        ("Eb", (75, 77, 79, 82)), ("Bb", (82, 84, 82, 77)),
        ("Cm/Eb", (79, 77, 75, 72)), ("Fm", (77, 79, 80, 84)),
        ("Dø", (80, 77, 75, 74)), ("G7", (77, 76, 74, 71)),
    ),
    "answer": (
        ("Cm", (72, 75, 79, 84)), ("Ab", (84, 82, 80, 87)),
        ("Fm", (84, 86, 87, 89)), ("G7", (89, 86, 84, 83)),
        ("Cm", (84, 82, 79, 87)), ("Ab", (87, 89, 91, 92)),
        ("G7", (91, 89, 86, 83)), ("Cm", (84, 79, 75, 72)),
    ),
    "glide": (
        ("Eb", (75, 77, 79, 82)), ("Bb", (77, 79, 82, 86)),
        ("Cm7", (84, 82, 79, 75)), ("Gm7", (77, 79, 82, 86)),
        ("Ab", (87, 84, 82, 80)), ("Eb", (79, 77, 75, 82)),
        ("Fm", (80, 77, 75, 72)), ("Bb7", (74, 75, 77, 80)),
    ),
    "build": (
        ("Cm", (79, 82, 84, 87)), ("Fm", (89, 87, 84, 80)),
        ("Eb", (82, 84, 87, 91)), ("Ab", (92, 91, 89, 87)),
        ("Dø", (86, 84, 82, 80)), ("G7", (79, 77, 74, 71)),
        ("Ab", (72, 75, 77, 80)), ("G7", (79, 77, 74, 71)),
    ),
}
JAZZ = {
    "head": (
        ("C6", (76, 79, 81, 79)), ("A7", (73, 76, 79, 81)),
        ("Dm7", (77, 76, 74, 72)), ("G7", (71, 74, 76, 77)),
        ("Em7", (76, 79, 81, 83)), ("Am7", (84, 81, 79, 76)),
        ("Dm7", (77, 79, 81, 84)), ("G7", (83, 81, 79, 77)),
    ),
    "reply": (
        ("Cmaj7", (76, 79, 74, 72)), ("C6", (69, 72, 74, 76)),
        ("Fmaj7", (77, 81, 79, 76)), ("Fm7", (75, 77, 78, 80)),
        ("Em7", (79, 76, 77, 74)), ("Dm7", (74, 76, 77, 81)),
        ("G7", (77, 76, 74, 71)), ("C6", (72, 74, 76, 72)),
    ),
    "bridge": (
        ("Gm7", (77, 79, 81, 82)), ("C6", (81, 84, 86, 88)),
        ("Fmaj7", (89, 88, 84, 81)), ("Bb7", (80, 82, 84, 86)),
        ("Ebmaj7", (87, 86, 84, 82)), ("D7", (78, 81, 84, 86)),
        ("Dm7", (84, 81, 79, 77)), ("G7", (77, 76, 74, 71)),
    ),
    "chorus": (
        ("Cmaj7", (72, 76, 79, 83)), ("A7", (81, 79, 76, 73)),
        ("Dm7", (74, 77, 81, 84)), ("G7", (83, 86, 84, 83)),
        ("C6", (84, 81, 79, 76)), ("Fmaj7", (77, 79, 81, 84)),
        ("D7", (81, 78, 76, 74)), ("G7", (77, 74, 72, 71)),
    ),
}


@dataclass(frozen=True)
class Sketch:
    title: str
    bpm: int
    limits: tuple
    transpose: int
    book: dict
    sections: tuple


SKETCHES = {
    "morning-boost": Sketch("Morning Boost", 112, (100, 120), 2, POP, (
        "verse", "verse", "lift", "hook", "hook", "verse",
        "bridge", "bridge", "lift", "hook", "hook", "hook",
    )),
    "focus-velocity": Sketch("Focus Velocity", 144, (130, 150), 0, VELOCITY, (
        "drive", "answer", "drive", "answer", "glide", "glide", "drive", "build",
        "answer", "glide", "build", "drive", "build", "answer", "drive", "answer",
    )),
    "morning-groove": Sketch("Morning Groove", 124, (110, 135), 3, JAZZ, (
        "head", "head", "reply", "bridge", "head", "reply", "chorus",
        "chorus", "bridge", "reply", "head", "chorus", "head", "reply",
    )),
}

ARCH = (-3, -1, 1, 3, 4, 2, 0, -3)


def bass_root(chord, key):
    root, _ = CHORDS[chord]
    return 36 + (INVERSIONS.get(chord, root)+key) % 12


def comp_voicing(chord, key, bass, lead_floor, previous):
    root, intervals = CHORDS[chord]
    pcs = {(root+i+key) % 12 for i in intervals}
    guides = {(root+intervals[1]+key) % 12}
    if intervals[-1] in {10, 11}:
        guides.add((root+intervals[-1]+key) % 12)
    pool = [p for p in range(max(50, bass+5), min(70, lead_floor-3)) if p % 12 in pcs]
    chords = [row for row in combinations(pool, 3)
              if len({p % 12 for p in row}) == 3 and row[2]-row[0] <= 15
              and min(b-a for a, b in zip(row, row[1:])) >= 3 and guides <= {p % 12 for p in row}]
    if not chords:
        # Brief lead dips leave room for a sparse two-voice shell.
        chords = [row for row in combinations(pool, 2)
                  if 3 <= row[1]-row[0] <= 12 and guides <= {p % 12 for p in row}]
    if not chords:
        raise ValueError(f"No safe voicing for {chord} under {lead_floor}")
    target = previous if len(previous) == len(chords[0]) else ((54, 59, 64) if len(chords[0]) == 3 else (55, 62))
    return min(chords, key=lambda row: (
        sum(abs(a-b) + 2*max(0, abs(a-b)-5) for a, b in zip(row, target)),
        abs(sum(row)/len(row)-59), row,
    ))


def rhythms(slug, bar, phrase, quiet, cadence):
    if cadence:
        return (0, 0.68, 1.35, 2.18)
    pick = (bar+phrase) % 3
    if slug == "morning-groove":
        return ((0.67, 1.67, 2, 2.67), (0, 0.67, 2.67, 3.67),
                (0, 1, 1.67, 3))[pick]
    if slug == "focus-velocity" and not quiet:
        return ((0, 0.50, 1.50, 2.75), (0, 0.75, 1.25, 2.50),
                (0.25, 1, 1.75, 3))[pick]
    return ((0, 0.75, 1.50, 2.5), (0, 1, 2.5, 3.25),
            (0.5, 1.5, 2, 2.75))[pick]


def accompaniment(slug, root, fifth, thirds, next_root, quiet, bar, cadence):
    low, high = thirds[0], thirds[-1]
    if cadence:
        return [(0, 2.54, root, 57), (0.12, 2.50, low, 49), (0.15, 2.45, high, 47)]
    if slug == "morning-boost":
        pairs = [(0, 1.3, root, 61), (2, 1.3, fifth, 54), (1, 0.52, low, 52),
                 (1.03, 0.56, high, 49), (2.53, 0.60, high, 51)]
        return pairs if quiet else pairs + [(3, 0.65, root, 53), (3.28, 0.55, low, 48)]
    if slug == "focus-velocity":
        if quiet:
            return [(0, 1.45, root, 57), (1, 0.77, low, 50), (2, 1.32, fifth, 53), (2.5, 1.02, high, 53)]
        pitches = (root, low, high, low, fifth, low, high, root) if bar % 2 == 0 else (
            root, fifth, low, high, root, low, fifth, high)
        return [(n/2, 0.37 if n % 2 else 0.42, pitch, (67, 52, 58, 49, 63, 51, 56, 47)[n])
                for n, pitch in enumerate(pitches)]
    if quiet:
        comp = [(1.67+j*0.02, 0.40, pitch, 48) for j, pitch in enumerate(thirds)]
        return [(0, 1.1, root, 56), (2, 1.2, fifth, 54), (3, 0.44, high, 48)] + comp
    approach = next_root-1 if next_root > root else next_root+1
    comp = [(beat+j*0.02, 0.40, pitch, 51-abs(j-1)) for beat in (0.67, 2.67)
            for j, pitch in enumerate(thirds)]
    return [(0, 0.79, root, 62), (1, 0.74, fifth, 55), (2, 0.78, root+12, 56),
            (3, 0.80, approach, 53)] + comp


def compose_score(slug, sketch, target):
    rng = random.Random("5am/research/v1/"+slug)
    cells = [cell for section in sketch.sections for cell in sketch.book[section]]
    last_bar = len(cells)-1
    notes, phrases, starts, tempi, voicings = [], [], [], [], []
    for i, (chord, cell) in enumerate(cells):
        phrase, bar = divmod(i, 8)
        section = sketch.sections[phrase]
        quiet = phrase == 0 or section in {"bridge", "glide"}
        cadence = i == last_bar
        base = sketch.bpm + (2 if section in {"hook", "build", "chorus"} and phrase > 1 else 0)
        bpm = base - (2 if bar == 7 else 0) - (2 if cadence else 0)
        tempi.append(bpm)
        # The closing bar resolves to tonic and releases a full held sonority.
        root_pc, intervals = CHORDS[chord]
        if any((pitch-root_pc) % 12 not in intervals for pitch in (cell[0], cell[-1])):
            raise ValueError(f"{slug}: structurally unanchored lead in bar {i+1}: {chord}")
        if cadence and chord not in {"C", "Cm", "C6"}:
            raise ValueError("Unresolved final cadence")
        lead = [pitch+sketch.transpose for pitch in cell]
        timings = rhythms(slug, bar, phrase, quiet, cadence)
        phrases.append(tuple((pitch, round(start*12)) for pitch, start in zip(cell, timings)))
        root = bass_root(chord, sketch.transpose)
        fifth = root+7
        if chord == "Dø":
            fifth -= 1
        if chord in INVERSIONS:
            fifth = next(p for p in range(root+3, root+9)
                         if (p-sketch.transpose-root_pc) % 12 in intervals)
        upper = comp_voicing(chord, sketch.transpose, root, min(lead), voicings[-1] if voicings else (54, 59, 64))
        voicings.append(upper)

        def event(beat, length, pitch, velocity, hand):
            start = i*4*TPB + max(0, round(beat*TPB)+rng.randint(-4, 4))
            end = min(start+round(length*TPB), (i+1)*4*TPB-18)
            notes.append(Note(start, end, pitch, velocity+rng.randint(-2, 2), hand))

        energy = ARCH[bar] + (3 if section in {"hook", "build", "chorus"} else 0) - (4 if quiet else 0)
        if phrase == 0 and bar < 4:
            energy -= 4
        for j, (on, pitch) in enumerate(zip(timings, lead)):
            length = timings[j+1]-on if j < 3 else 3.91-on
            articulation = 0.92 if slug == "morning-boost" or quiet else 0.76 if slug == "morning-groove" else 0.84
            length *= 1 if cadence else articulation
            velocity = {"morning-boost": 72, "focus-velocity": 77, "morning-groove": 70}[slug]
            accents = (1, -4, 3, -2) if slug == "morning-groove" else (2, -3, 0, -2)
            event(on, length, pitch, velocity+energy+accents[j]-(7 if cadence and j == 3 else 0), 1)
            starts.append(pitch)
        for on, length, pitch, velocity in accompaniment(
                slug, root, fifth, upper, bass_root(cells[min(i+1, last_bar)][0], sketch.transpose),
                quiet, bar, cadence):
            event(on, length, pitch, velocity+energy//2, 0)

    if not all(sketch.limits[0] <= bpm <= sketch.limits[1] for bpm in tempi):
        raise ValueError("Tempo left the requested range")
    leaps = [abs(a-b) for a, b in zip(starts, starts[1:])]
    exact_phrases = {tuple(phrases[i:i+8]) for i in range(0, len(phrases), 8)}
    if max(leaps) > 12 or len(exact_phrases) < len(sketch.book)*2 or sum(n <= 4 for n in leaps)/len(leaps) < 0.56:
        raise ValueError(f"{slug}: phrase variation or voice leading outside limits ({max(leaps)}, {len(exact_phrases)})")

    # Earlier notes release before a same-pitch reattack, including across hands.
    timeline = []
    for _, same_pitch in groupby(sorted(notes, key=lambda n: (n.pitch, n.start)), key=lambda n: n.pitch):
        ordered = list(same_pitch)
        for j, note in enumerate(ordered):
            off = min(note.end, ordered[j+1].start-1) if j+1 < len(ordered) else note.end
            if off <= note.start:
                raise ValueError("Unplayable same-pitch collision")
            timeline.extend([(note.start, 1, note.pitch, note.velocity), (off, 0, note.pitch, 0)])
    midi = mido.MidiFile(ticks_per_beat=TPB)
    track = midi.add_track(sketch.title)
    track.append(mido.Message("program_change", program=0))
    for i, bpm in enumerate(tempi):
        timeline.append((i*4*TPB, -1, mido.bpm2tempo(bpm), 0))
    tick = 0
    for when, kind, pitch, velocity in sorted(timeline):
        if kind == -1:
            track.append(mido.MetaMessage("set_tempo", tempo=pitch, time=when-tick))
        else:
            track.append(mido.Message("note_on" if kind else "note_off", note=pitch, velocity=velocity,
                                      time=when-tick))
        tick = when
    track.append(mido.MetaMessage("end_of_track", time=len(cells)*4*TPB-tick))
    midi.save(target)
    duration = mido.MidiFile(target).length + 1.8
    if not 180 <= duration <= 300:
        raise ValueError("Duration outside three to five minutes")
    counts = Counter(note.start//(4*TPB) for note in notes)
    return {
        "target_bpm": sketch.bpm, "measured_tempo_range": [min(tempi), max(tempi)],
        "bars": len(cells), "phrase_order": sketch.sections, "distinct_8_bar_pitches_and_rhythms": len(exact_phrases),
        "lead_max_leap_semitones": max(leaps), "lead_steps_up_to_4_semitones_pct": round(100*sum(n <= 4 for n in leaps)/len(leaps), 1),
        "note_attacks": len(notes), "max_attacks_per_bar": max(counts.values()),
        "cadence": cells[-1][0], "duration_target_seconds": duration, "midi_sha256": digest(target),
    }


def render_previews(out, bank):
    key, piano = identify(bank)
    if key != "yamaha":
        raise ValueError("The comparison uses the same audited Yamaha C5 for all three previews")
    out.mkdir(parents=True, exist_ok=False)
    clips = {}
    for slug, sketch in SKETCHES.items():
        score, wav, mp3 = (out/f"{slug}.{extension}" for extension in ("mid", "wav", "mp3"))
        score_result = compose_score(slug, sketch, score)
        duration = score_result["duration_target_seconds"]
        piano_wave(bank, score, wav)
        encode(wav, mp3, duration, piano.credit, f"5AM STUDIO | {sketch.title}")
        wav.unlink()
        audio = analyze(mp3, duration)
        clips[slug] = {"title": sketch.title, "file": mp3.name, "score": score_result, "audio": audio}
    result = {"piano": manifest(piano), "composition": "New authored MIDI motifs; no sourced scores, recordings or loops",
              "clips": clips}
    (out/"validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    if not all(clip["audio"]["passed"] for clip in clips.values()):
        raise ValueError("A review render failed decoded MP3 quality checks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bank", type=Path, required=True)
    args = parser.parse_args()
    render_previews(args.output, args.bank)


if __name__ == "__main__":
    main()
