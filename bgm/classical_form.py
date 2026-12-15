"""Compose original ternary piano pieces from authored phrases and functional harmony."""

from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
import random

import mido

TPB = 480
# Relative pitches in C. The templates are original soprano sketches, one pair per bar.
OPEN = (
    ((72, 76), (79, 76), (77, 72), (76, 79), (74, 77), (78, 81), (79, 74), (74, None)),
    ((79, 76), (72, 76), (77, 81), (79, 76), (77, 74), (78, 74), (71, 74), (79, None)),
    ((76, 79), (84, 79), (81, 77), (76, 72), (74, 77), (81, 78), (79, 71), (74, None)),
)
ANSWER = (
    ((72, 76), (81, 76), (77, 72), (76, 79), (77, 74), (72, 76), (74, 71), (72, None)),
    ((76, 72), (69, 76), (77, 81), (79, 76), (74, 77), (76, 72), (77, 71), (72, None)),
    ((79, 76), (76, 72), (77, 81), (79, 76), (77, 74), (76, 72), (74, 71), (72, None)),
)
MIDDLE = (
    ((69, 72), (71, 68), (69, 76), (79, 76), (77, 72), (74, 77), (79, 74), (74, None)),
    ((76, 72), (74, 71), (72, 69), (71, 76), (72, 77), (74, 77), (79, 74), (71, None)),
    ((72, 76), (74, 71), (72, 69), (71, 76), (77, 81), (77, 74), (71, 74), (74, None)),
)
BRIDGE = (
    ((69, 72), (76, 72), (77, 81), (79, 76), (77, 74), (78, 81), (79, 74), (74, None)),
    ((76, 72), (69, 76), (77, 72), (76, 79), (74, 77), (81, 78), (79, 74), (74, None)),
    ((72, 69), (72, 76), (81, 77), (76, 72), (74, 77), (78, 81), (79, 77), (74, None)),
)
OPEN_H = ("I", "I6", "IV", "I6", "ii6", "V/V", "V", "V")
ANSWER_H = ("I", "vi", "IV", "I6", "ii6", "I64", "V7", "I")
MIDDLE_H = ("vi", "V/vi", "vi", "iii", "IV6", "ii6", "V", "V")
BRIDGE_H = ("vi", "vi", "IV", "I6", "ii6", "V/V", "V7", "V7")
# Bass scale pitch class and chord members. I64 belongs to the cadential dominant.
HARMONY = {
    "I": (0, (0, 4, 7)), "I6": (4, (0, 4, 7)), "I64": (7, (0, 4, 7)),
    "IV": (5, (5, 9, 0)), "IV6": (9, (5, 9, 0)), "ii6": (5, (2, 5, 9)),
    "vi": (9, (9, 0, 4)), "iii": (4, (4, 7, 11)),
    "V": (7, (7, 11, 2)), "V7": (7, (7, 11, 2, 5)),
    "V/V": (2, (2, 6, 9, 0)), "V/vi": (4, (4, 8, 11, 2)),
}


@dataclass(frozen=True)
class Bar:
    chord: str
    lead: tuple
    phrase: int
    position: int
    section: str


def form(theme):
    """Plan antecedent/consequent, contrasting middle, then a varied return."""
    a, b, c = theme
    return [
        Bar(chord, lead, phrase, position, section)
        for phrase, (section, progression, melody) in enumerate((
            ("A", OPEN_H, OPEN[a]), ("A", ANSWER_H, ANSWER[b]),
            ("B", MIDDLE_H, MIDDLE[c]), ("B", BRIDGE_H, BRIDGE[b]),
            ("A'", OPEN_H, OPEN[a]), ("A'", ANSWER_H, ANSWER[c]),
        ))
        for position, (chord, lead) in enumerate(zip(progression, melody, strict=True))
    ]


def accompaniment(bars, key):
    """Find a smooth bass and two independent inner voices before laying out rhythm."""
    previous = (45+key, 55+key, 62+key)
    before = None
    previous_lead = None
    for bar in bars:
        bass_class, chord = HARMONY[bar.chord]
        pcs = {(n+key) % 12 for n in chord}
        bass_pc = (bass_class+key) % 12
        bass_choices = [p for p in range(36+key, 53+key) if p % 12 == bass_pc]
        lead_start = bar.lead[0]+key

        def bass_cost(pitch):
            distance = abs(previous[0]-pitch)
            parallel = (previous_lead is not None
                        and (pitch-previous[0]) * (lead_start-previous_lead) > 0
                        and (lead_start-pitch) % 12 == (previous_lead-previous[0]) % 12 in {0,7})
            return distance + 4*parallel, distance

        cadential_fifth = previous[0]-7
        bass = (cadential_fifth if bar.position == 7 and bar.chord == "I" and cadential_fifth in bass_choices
                else min(bass_choices, key=bass_cost))
        lead = min(n for n in bar.lead if n is not None)+key
        required = {(chord[1]+key) % 12}
        if len(chord) == 4:
            required.add((chord[-1]+key) % 12)
        seen = {bass % 12, *((p+key) % 12 for p in bar.lead if p is not None)}
        choices = [
            (low, high)
            for low, high in product(range(bass+6, 63+key), range(53+key, lead-2))
            if 3 <= high-low <= 12 and low % 12 in pcs and high % 12 in pcs
            and low % 12 != high % 12 and required <= seen | {low % 12, high % 12}
        ]
        if not choices:
            raise ValueError(f"Cannot voice harmony {bar.chord}")

        def cost(pair):
            motion = [abs(old-new) for old, new in zip(previous[1:], pair)]
            weight = sum(motion) + 2*sum(max(0, distance-3) for distance in motion)
            resolutions = {
                "V": ({"I", "vi"}, 11, None), "V7": ({"I", "vi"}, 11, 5),
                "V/V": ({"V", "V7"}, 6, 0), "V/vi": ({"vi"}, 8, 2),
            }
            if before in resolutions:
                goals, leading, seventh = resolutions[before]
                if bar.chord in goals:
                    for old, new in zip(previous[1:], pair):
                        if (old-key) % 12 == leading and new != old+1:
                            weight += 7
                        if (old-key) % 12 == seventh and old-new not in {1, 2}:
                            weight += 5
            return weight + (1 if pair[0] % 12 == bass % 12 else 0), pair

        previous = (bass, *min(choices, key=cost))
        before = bar.chord
        previous_lead = next(n for n in reversed(bar.lead) if n is not None)+key
        yield previous


def vary_melody(bars, seed):
    """Create new phrase interiors without changing cadence destinations."""
    rng = random.Random(seed)
    opening_edits = {}
    result = []
    for i, bar in enumerate(bars):
        if bar.position not in {1, 2, 3, 4, 5} or bar.chord in {"V/V", "V/vi", "I64"}:
            result.append(bar)
            continue
        if 32 <= i < 40:
            result.append(replace(bar, lead=opening_edits.get(bar.position, bar.lead)))
            continue
        first, second = bar.lead
        following = bars[i+1].lead[0]
        chord = HARMONY[bar.chord][1]
        options = [p for p in range(69, 83) if p % 12 in chord and p != first
                   and abs(first-p) <= 7 and abs(following-p) <= 7]
        if options and rng.random() < 0.86:
            second = rng.choice(options)
        lead = (first, second)
        if i < 8:
            opening_edits[bar.position] = lead
        result.append(replace(bar, lead=lead))
    return result


def write_score(path: Path, theme, key, groove, seconds, seed, *, expressive=True, variation=None):
    bars = form(theme)
    if variation is not None:
        bars = vary_melody(bars, variation)
    voiced = list(accompaniment(bars, key))
    timeline = []
    lead_notes = []
    rng = random.Random(seed)
    half = TPB // 2
    meter = 3 * TPB
    if groove not in {"song", "broken"}:
        raise ValueError("Unknown piano texture")
    if not 95 <= seconds <= 185:
        raise ValueError("Unsupported duration for 48-bar piano form")

    def event(bar, step, length, pitch, velocity, lead=False):
        start = bar * meter + step * half
        end = start + round(length * half)
        timeline.extend(((start, 1, pitch, velocity), (end, 0, pitch, 0)))
        if lead:
            lead_notes.append((start, pitch))

    for i, (bar, (bass, low, high)) in enumerate(zip(bars, voiced)):
        first, second = bar.lead
        chord_notes = HARMONY[bar.chord][1]
        if any(pitch % 12 not in chord_notes for pitch in bar.lead if pitch is not None):
            raise ValueError(f"Structural melody falls outside {bar.chord}")
        arch = (0, 2, 4, 5, 4, 2, 0, -4)[bar.position]
        contrast = 2 if bar.section == "B" else 0
        end_phrase = bar.position == 7
        # The second attack moves across the bar, with held phrase endings and a varied return.
        split = (3, 4, 3, 2, 4, 3, 2, 4)[bar.position]
        if groove == "song":
            split = (2, 4, 3, 4, 2, 4, 3, 4)[bar.position]
        if bar.section == "A'" and bar.position in {1, 4, 5}:
            split = 5 - split
        passing = None
        if second is not None and i % 8 in {2, 5} and split >= 3 and abs(first-second) in {3, 4}:
            passing = next((n for n in range(min(first, second)+1, max(first, second))
                            if abs(n-first) <= 2 and abs(n-second) <= 2
                            and n % 12 in {0, 2, 4, 5, 7, 9, 11}
                            and n+key >= high+3), None)
            if bar.chord in {"V/V", "V/vi"}:
                passing = None
        held = 5.58 if second is None else split - 0.10 - int(passing is not None)
        event(i, 0, held, first+key, 64+arch+contrast, True)
        if passing is not None:
            event(i, split-1, 0.94, passing+key, 54+arch, True)
        if second is not None:
            event(i, split, 5.82-split, second+key, 61+arch+contrast, True)

        event(i, 0, 5.7 if end_phrase else 4.75, bass, 50+arch+rng.randint(-1, 1))
        if end_phrase:
            event(i, 0, 5.6, low, 46+arch)
            event(i, 0, 5.6, high, 44+arch)
        elif groove == "broken" and bar.position not in {3, 6}:
            event(i, 1, 2.45, low, 46+arch)
            event(i, 2, 3.45, high, 48+arch)
            event(i, 4, 1.65, low, 43+arch)
        else:
            event(i, 1, 3.6, low, 46+arch)
            event(i, 2 if bar.position % 2 else 1, 3.3, high, 46+arch)

    active = set()
    for _, attack, pitch, _ in sorted(timeline):
        if bool(attack) == (pitch in active):
            raise ValueError("Overlapping or unmatched piano event")
        if attack:
            active.add(pitch)
        else:
            active.remove(pitch)
    if active:
        raise ValueError("Unclosed notes")
    if any(abs(a-b) > 8 for old, new in zip(voiced, voiced[1:]) for a,b in zip(old[1:], new[1:])):
        raise ValueError("Inner voice exceeds its supported leap limit")
    if any(abs(b-a) > 12 for (_, a), (_, b) in zip(lead_notes, lead_notes[1:])):
        raise ValueError("Unprepared register jump")

    # Tempo changes are tied to phrase boundaries, with a deeper ritardando at the final cadence.
    weights = [1 + (0.095 if bar.position == 7 else 0.04 if bar.position in {0, 6} else 0) for bar in bars]
    weights[-1] += 0.10
    if not expressive:
        weights = [1] * len(weights)
    scale = (seconds - 0.45) * 1e6 / (3 * sum(weights))
    tempi = [round(scale * weight) for weight in weights]
    out = mido.MidiFile(ticks_per_beat=TPB)
    track = out.add_track(name="5AM Studio · original piano")
    track.append(mido.MetaMessage("time_signature", numerator=3 if groove == "song" else 6,
                                  denominator=4 if groove == "song" else 8))
    events = [(i*meter, -1, tempo, 0) for i, tempo in enumerate(tempi)] + timeline
    last = 0
    for tick, attack, pitch, velocity in sorted(events):
        if attack < 0:
            track.append(mido.MetaMessage("set_tempo", tempo=pitch, time=tick-last))
        else:
            track.append(mido.Message("note_on" if attack else "note_off", note=pitch,
                                      velocity=velocity, time=tick-last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=len(bars)*meter-last))
    out.save(path)
    return {
        "first_attack_seconds": 0.0, "bars": len(bars), "section_order": ["A", "B", "A'"],
        "cadences": [bars[i].chord for i in range(7, 48, 8)],
        "upper_voice": [pitch for _, pitch in lead_notes],
        "upper_voice_onsets": [tick for tick, _ in lead_notes],
        "bass_motion": [voice[0] for voice in voiced],
        "inner_voices": [voice[1:] for voice in voiced],
        "texture": groove, "expressive_timing": expressive, "duration_seconds": seconds,
        "functional_harmony": [bar.chord for bar in bars],
        "melody_attack_groups": [sum(start//meter == i for start, _ in lead_notes) for i in range(len(bars))],
        "max_inner_voice_leap": max(abs(a-b) for old, new in zip(voiced, voiced[1:])
                                   for a, b in zip(old[1:], new[1:])),

    }
