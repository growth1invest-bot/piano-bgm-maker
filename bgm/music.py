"""Piano scores with planned phrases, functional harmony and restrained voicing."""

import hashlib
import itertools
import random
from collections import Counter
from dataclasses import dataclass

import mido

TPB = 480
MUSIC_VERSION = 2
STYLES = ("ambient", "lyrical", "jazz")
THEME_STYLE = {"focus": "ambient", "reading": "ambient", "morning": "lyrical", "lofi": "jazz"}
KEYS = (0, 2, 3, 5, 7, 9, 10)
TEMPOS = {"ambient": (55, 60), "lyrical": (61, 66), "jazz": (66, 71)}
# Root and upper chord tones in semitones. Selected sevenths remain above the bass.
CHORDS = {
    "I": (0, (4, 7, 12, 14)), "I6": (0, (4, 7, 9, 12)),
    "Imaj7": (0, (4, 7, 11, 12)), "I/G": (7, (0, 4, 7, 14)),
    "IV": (5, (5, 9, 12, 16)), "IVmaj7": (5, (5, 9, 12, 16)),
    "IV/A": (9, (5, 9, 12, 16)), "ii7": (2, (5, 9, 12, 16)),
    "iii7": (4, (4, 7, 11, 14)), "vi": (9, (4, 9, 12, 16)),
    "vi7": (9, (7, 9, 12, 16)), "V": (7, (7, 11, 14, 19)),
    "V7": (7, (5, 7, 11, 14)), "Vsus": (7, (7, 12, 14, 19)),
}
PHRASES = {
    "ambient": (
        ("I", "IV/A", "vi", "I/G", "IV", "I/G", "Vsus", "I"),
        ("I", "I/G", "vi", "IV", "ii7", "IV", "Vsus", "I"),
        ("I", "vi", "IV/A", "IV", "I/G", "IV", "V", "I"),
        ("I", "IV", "I/G", "vi", "IV/A", "ii7", "Vsus", "I"),
    ),
    "lyrical": (
        ("I", "I/G", "IV/A", "IV", "ii7", "I/G", "V", "I"),
        ("I6", "iii7", "vi", "IV", "ii7", "IV/A", "V", "I"),
        ("I", "IV/A", "vi", "I/G", "IV", "ii7", "V", "I6"),
        ("I6", "IV", "iii7", "vi", "IV/A", "ii7", "Vsus", "I"),
    ),
    "jazz": (
        ("Imaj7", "vi7", "ii7", "V7", "I6", "IVmaj7", "V7", "I6"),
        ("I6", "iii7", "vi7", "IVmaj7", "ii7", "V7", "Imaj7", "I6"),
        ("Imaj7", "IVmaj7", "iii7", "vi7", "ii7", "V7", "I6", "I6"),
        ("I6", "vi7", "ii7", "Vsus", "IVmaj7", "ii7", "V7", "I6"),
    ),
}
PATTERNS = {
    "ambient": (
        ((0.72, 0), (1.45, 1), (2.20, 2), (2.96, 1)),
        ((0.5, 0), (1.46, 2), (2.4, 1), (3.25, 2)),
        ((0.7, 1), (1.35, 0), (2.25, 2), (3.1, 0)),
        ((0.6, 0), (1.48, 1), (2.7, 2)),
    ),
    "lyrical": (
        ((0.65, 0), (1.5, 1), (2.56, 2)),
        ((0.52, 0), (1.58, 2), (2.65, 1)),
        ((0.75, 1), (1.71, 0), (2.55, 2)),
        ((0.5, 0), (1.5, 2), (2.5, 1), (3.24, 0)),
    ),
    "jazz": (
        ((0.58, 0), (0.65, 1), (1.86, 2), (2.59, 1)),
        ((0.89, 1), (0.96, 2), (2.26, 0), (2.85, 2)),
        ((0.58, 0), (0.64, 1), (0.71, 2), (2.54, 1)),
        ((0.82, 1), (1.59, 0), (2.66, 1), (2.73, 2)),
    ),
}


@dataclass(frozen=True)
class Note:
    start: int
    end: int
    pitch: int
    velocity: int
    hand: int


def voicing(pitches, previous):
    candidates = [
        option for option in itertools.combinations(pitches, 3)
        if len({n % 12 for n in option}) >= 2 and 6 <= option[-1]-option[0] <= 19
        and min(y-x for x, y in zip(option, option[1:])) >= 3
    ]
    return min(candidates, key=lambda option: (
        max(abs(x-y) for x, y in zip(option, previous)),
        sum(abs(x-y) for x, y in zip(option, previous)), 3-len({n % 12 for n in option}), abs(option[-1]-67),
    ))


def musical_checks(notes, harmony, voices, tempo, style):
    if not notes or not 50 <= 60_000_000/tempo <= 75:
        raise ValueError("Empty score or tempo outside the quiet-piano range")
    bass = [n for n in notes if n.hand == -1]
    lead = [n for n in notes if n.hand == 1]
    bars = len(harmony)
    moves = [abs(a-b) for x, y in zip(voices, voices[1:]) for a, b in zip(x, y)]
    jumps = [abs(a.pitch-b.pitch) for a, b in zip(lead, lead[1:])]
    density = Counter(n.start//(TPB*4) for n in notes)
    accents = Counter(n.start//(TPB//2) for n in notes)
    phrase_material = {tuple(harmony[i:i+8]) for i in range(0, bars, 8) if i+8 <= bars}
    if any(not 40 <= n.pitch <= 76 or not 32 <= n.velocity <= 67 for n in notes):
        raise ValueError("Piano register or velocity diverges from the quiet preset")
    if len(bass) != bars or any(abs(n.start % (TPB*4)) > 18 for n in bass):
        raise ValueError("Missing bass downbeat or excessive timing drift")
    if max(moves, default=0) > 7 or max(jumps, default=0) > 5:
        raise ValueError("Excessive voice-leading or melody leap")
    if max(density.values()) > 9 or max(accents.values()) > 4 or (lead and style != "lyrical"):
        raise ValueError("Note or melody density exceeds its arrangement preset")
    if not harmony[-1].startswith("I") or harmony[-1].startswith(("IV", "II")):
        raise ValueError("Unresolved final cadence")
    if bars >= 24 and len(phrase_material) < 3:
        raise ValueError("Insufficient phrase-level harmonic variation")
    for i, note in enumerate(notes):
        for previous in range(i-1, -1, -1):
            earlier = notes[previous]
            if earlier.start < note.start-3*TPB:
                break
            if earlier.end <= note.start:
                continue
            gap = abs(note.pitch-earlier.pitch)
            if gap == 0 or (gap <= 2 and min(note.pitch, earlier.pitch) >= 51):
                raise ValueError("Overlapping unison or close upper-register dissonance")
    return {"max_voice_step": max(moves, default=0), "max_melody_leap": max(jumps, default=0),
            "melody_attacks": len(lead), "max_attacks_per_bar": max(density.values()),
            "max_half_beat_attacks": max(accents.values()), "phrase_patterns": len(phrase_material),
            "min_pitch": min(n.pitch for n in notes), "max_pitch": max(n.pitch for n in notes),
            "velocity_range": [min(n.velocity for n in notes), max(n.velocity for n in notes)]}


def compose(path, seed, theme, chapter, seconds, *, style=None):
    rng = random.Random(f"v2/{seed}/{chapter}")
    style = style or THEME_STYLE[theme]
    key = rng.choice(KEYS)
    target = rng.randint(*TEMPOS[style])
    bars = max(2, round(seconds*target/240))
    tempo = round(1_000_000*seconds/(bars*4))
    if not 50 <= 60_000_000/tempo <= 75:
        raise ValueError("Chapter is too short for a complete phrase at the target tempo")
    notes, harmony, voices = [], [], []
    previous = (54, 60, 65)
    last_lead = None

    def add(bar, offset, duration, pitch, velocity, hand=0):
        start = bar*4*TPB + max(0, round(offset*TPB)+rng.randint(-7, 7))
        end = min(round(start+duration*TPB), (bar+1)*4*TPB-24)
        notes.append(Note(start, end, pitch, velocity, hand))

    remaining = []
    extended_jazz = style == "jazz" and seconds >= 1800
    pattern_sets = {}
    for bar in range(bars):
        section, beat_in_phrase = divmod(bar, 8)
        if beat_in_phrase == 0:
            if not remaining:
                remaining = list(PHRASES[style])
                rng.shuffle(remaining)
            phrase = remaining.pop()
            if extended_jazz:
                options = pattern_sets.get(phrase)
                if not options:
                    options = list(itertools.permutations(PATTERNS[style], 3))
                    rng.shuffle(options)
                    pattern_sets[phrase] = options
                pattern_a, pattern_b, answer = options.pop()
            else:
                pattern_a, pattern_b = rng.sample(PATTERNS[style], 2)
        chord = phrase[beat_in_phrase]
        if bar == bars-2:
            chord = "Vsus" if style == "ambient" else "V"
        if bar == bars-1:
            chord = "I6" if style == "jazz" else "I"
        root, intervals = CHORDS[chord]
        classes = {(key+step)%12 for step in intervals}

        low = next(n for n in range(40, 52) if n%12 == (key+root)%12)
        upper = voicing([n for n in range(max(51, low+3), 76) if n%12 in classes], previous)
        expression = (0, 2, 3, 1, 0, 2, 1, -2)[beat_in_phrase]
        add(bar, 0, 2.72, low, 48+expression+rng.randint(-2, 2), -1)
        pattern = pattern_b if beat_in_phrase in (2, 3, 6, 7) else pattern_a
        if extended_jazz and beat_in_phrase in (3, 5, 7):
            # Answer the opening accompaniment rather than repeating it for half an hour.
            pattern = answer
        if bar == bars-1:
            pattern = ((0.5, 0), (1.07, 1), (1.72, 2))
        for index, (offset, voice) in enumerate(pattern):
            duration = min((1.25 if style == "jazz" else 1.52), 3.85-offset)
            for nxt, other_voice in pattern[index+1:]:
                if other_voice == voice:
                    duration = min(duration, nxt-offset-0.045)
                    break
            add(bar, offset, duration, upper[voice], 45+expression+rng.randint(-2, 2))
        if style == "lyrical" and beat_in_phrase in (1, 2, 4, 6) and bar < bars-1:
            allowed = [n for n in range(67, 76) if n%12 in classes and n > upper[-1]
                       and all(abs(n-p) > 2 for p in upper)
                       and (last_lead is None or abs(n-last_lead) <= 5)]
            if allowed:
                target_note = (last_lead or 71) + (2, -2, -1, 0)[(beat_in_phrase//2)%4]
                pitch = min(allowed, key=lambda n: (abs(n-target_note), n))
                add(bar, 2.28 if beat_in_phrase in (1, 4) else 2.78, 0.91, pitch, 48+expression, 1)
                last_lead = pitch
        harmony.append(chord)
        voices.append(upper)
        previous = upper

    notes.sort(key=lambda note: (note.start, note.pitch))
    quality = musical_checks(notes, harmony, voices, tempo, style)
    midi = mido.MidiFile(ticks_per_beat=TPB)
    track = midi.add_track(name="Solo acoustic piano")
    track.append(mido.MetaMessage("set_tempo", tempo=tempo))
    track.append(mido.MetaMessage("time_signature", numerator=4, denominator=4))
    track.append(mido.Message("program_change", program=0))
    events = sorted(event for note in notes
                    for event in ((note.start, 1, note.pitch, note.velocity), (note.end, 0, note.pitch, 0)))
    time = 0
    for tick, on, pitch, velocity in events:
        track.append(mido.Message("note_on" if on else "note_off", note=pitch, velocity=velocity, time=tick-time))
        time = tick
    track.append(mido.MetaMessage("end_of_track", time=bars*4*TPB-time))
    midi.save(path)
    # Joint pitch intervals and metrical accents; phrase variations vary beyond transposition.
    intervals = [(b.pitch-a.pitch, round((b.start-a.start)/(TPB/8))) for a, b in zip(notes, notes[1:])]
    shingles = Counter(hashlib.sha256(repr(intervals[i:i+8]).encode()).hexdigest()[:12]
                       for i in range(len(intervals)-7))
    return {"style": style, "music_version": MUSIC_VERSION, "bpm": round(60_000_000/tempo, 2),
            "key": key, "meter": 4, "bars": bars, "notes": len(notes), "quality": quality,
            "score_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "fingerprint": [key for key, _ in shingles.most_common(240)]}
