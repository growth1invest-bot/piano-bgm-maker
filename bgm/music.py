"""Deterministic original scores using the repository's MIDI / FluidSynth format."""

import hashlib
import random
from collections import Counter

import mido

TPB = 480
SCALE = (0, 2, 4, 5, 7, 9, 11)
PROGRESSIONS = (
    (0, 3, 5, 4, 1, 3, 4, 0),
    (5, 3, 0, 4, 5, 1, 4, 0),
    (0, 2, 5, 3, 1, 5, 4, 0),
    (3, 0, 1, 5, 3, 2, 4, 0),
    (0, 5, 1, 4, 2, 5, 3, 0),
    (5, 1, 3, 0, 2, 3, 4, 5),
)
STYLES = {
    "focus": ("arpeggio", "pulse", "broken"),
    "morning": ("broken", "waltz", "arpeggio"),
    "reading": ("open", "waltz", "broken"),
    "lofi": ("swing", "pulse", "open"),
}
RHYTHMS = (
    (1.0, 0.5, 0.5, 2.0), (0.5, 0.5, 1.0, 2.0),
    (1.5, 0.5, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0),
    (0.75, 0.75, 0.5, 2.0), (1.0, 0.5, 1.0, 1.5),
)
ACCOMPANIMENT = {
    "arpeggio": (0, 0.5, 1.5, 2.5, 3.5),
    "pulse": (0, 1.5, 2.5),
    "broken": (0, 1, 2, 3),
    "open": (0, 0.12, 0.25),
    "waltz": (0, 1, 2),
    "swing": (0, 0.67, 1.67, 2, 3.33),
}
BPM = {"focus": (72, 84), "morning": (80, 98), "reading": (60, 74), "lofi": (66, 79)}


def degree(key, n):
    octave, step = divmod(n, 7)
    return key + 12 * octave + SCALE[step]


def compose(path, seed, theme, chapter, seconds):
    rng = random.Random(f"{seed}/{chapter}")
    style = STYLES[theme][chapter % len(STYLES[theme])]
    beats = 3 if style == "waltz" else 4
    tempo = rng.randint(*BPM[theme])
    key = rng.randrange(12)
    bars = max(2, round(seconds * tempo / (60 * beats)))
    # Fit whole measures to the chapter, preserving a cadence before each fade.
    tempo = round(1_000_000 * seconds / (bars * beats))
    tracks = [[], []]
    melody = []

    def note(hand, start, span, pitch, velocity):
        start = round(start * TPB)
        stop = start + max(1, round(span * TPB))
        tracks[hand].extend([(start, 1, pitch, velocity), (stop, 0, pitch, 0)])

    order = list(PROGRESSIONS)
    rng.shuffle(order)
    for bar in range(bars):
        section, measure = divmod(bar, 8)
        if measure == 0:
            progression = order[section % len(order)]
            motif = [rng.choice((-2, -1, 0, 1, 2, 3)) for _ in range(4)]
            rhythm = rng.choice(RHYTHMS)
            register = rng.choice((0, 0, 3, 7))
            phrase_gain = rng.randint(-6, 5)
        root = progression[measure]
        if bar == bars - 1:
            root = 0
        start = bar * beats
        chord = (root, root + 4, root + 9, root + 14, root + 6)
        offsets = ACCOMPANIMENT[style]
        for index, offset in enumerate(offsets):
            span = beats - offset if style == "open" else min(beats - offset, 1.35)
            pitch = degree(36 + key, chord[index % len(chord)])
            note(0, start + offset, span * 0.91, pitch, 43 + phrase_gain + rng.randint(-4, 4))
        offsets = rhythm[::-1] if measure in (3, 6) else rhythm
        contour = motif if measure in (0, 1, 4) else motif[::-1]
        anchor = root + register
        if measure in (2, 5):
            anchor += 2
        position = 0
        for i, (step, length) in enumerate(zip(contour, offsets)):
            span = length * beats / 4
            lag = rng.uniform(0, 0.035)
            pitch = degree(60 + key, anchor + step)
            if bar == bars - 1:
                pitch = degree(60 + key, (4, 2, 1, 0)[i])
            if (i != 0 and rng.random() < 0.16) or (style == "open" and i == 1):
                position += span
                continue
            velocity = 67 + phrase_gain + (4 if i == 0 else 0) + rng.randint(-5, 5)
            note(1, start + position + lag, span * (0.93 if theme == "reading" else 0.8), pitch, velocity)
            melody.append((pitch, round((start + position) * 8)))
            position += span

    midi = mido.MidiFile(ticks_per_beat=TPB)
    for channel, events in enumerate(tracks):
        track = midi.add_track(name=("Accompaniment", "Melody")[channel])
        if channel == 0:
            track.append(mido.MetaMessage("set_tempo", tempo=tempo))
        track.append(mido.Message("program_change", channel=channel, program=0))
        clock = 0
        active = set()
        for tick, on, pitch, velocity in sorted(events):
            if (pitch in active) == bool(on):
                raise ValueError("Overlapping or orphaned MIDI note")
            if on:
                active.add(pitch)
            else:
                active.remove(pitch)
            track.append(mido.Message("note_on" if on else "note_off", channel=channel,
                                      note=pitch, velocity=velocity, time=tick-clock))
            clock = tick
        track.append(mido.MetaMessage("end_of_track", time=bars * beats * TPB - clock))
    midi.save(path)
    intervals = [(p2-p1, t2-t1) for (p1, t1), (p2, t2) in zip(melody, melody[1:])]
    shingles = Counter(
        hashlib.sha256(repr(intervals[i:i+4]).encode()).hexdigest()[:12]
        for i in range(len(intervals)-3)
    )
    return {"style": style, "bpm": round(60_000_000/tempo, 2), "key": key, "meter": beats,
            "bars": bars, "notes": len(melody), "score_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "fingerprint": [key for key, _ in shingles.most_common(240)]}
