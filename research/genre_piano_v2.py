"""Render groove-led pop and two original piano suites for offline review."""

import argparse
import json
import random
from collections import Counter
from dataclasses import dataclass, replace
from itertools import groupby
from pathlib import Path
from statistics import mean

import mido

from bgm.listening import analyze, encode, loudnorm_json
from bgm.media import piano_wave
from bgm.music import Note, TPB
from bgm.piano import digest, identify, manifest

from .genre_piano import CHORDS, accompaniment, bass_root, comp_voicing

METER = 4 * TPB
SCALE = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10, 11),
}
# Chord progressions are chord names relative to each piece's key. Every piece
# has an eight-bar theme, an eight-bar contrast, and a separately planned return.
POP_A = "C6 C/E Fmaj7 C/E Dm7 F G7 C6"
POP_B = "Am7 Fmaj7 C Dm7 Em7 F Dm7 G7"
POP_RETURN = "C6 Fmaj7 C/E Am7 Dm7 F G7 C6"

# These progressions and contours are written here for the suites.
FOCUS = (
    ("First Motion", -2, 142, "Cm Ab Eb Bb Cm/Eb Fm Dø G7",
     "Eb Bb Cm7 Gm7 Ab Eb Fm G7", "Cm Fm Eb Ab Dø Ab G7 Cm", "AABACBBCACBC", (0, 2, 4, 6, 5, 3, 2, 1)),
    ("Glass Relay", 0, 147, "Cm Gm7 Ab Eb Fm Cm/Eb Dø G7",
     "Ab Eb Bb Cm7 Fm Ab Dø G7", "Cm Ab Fm Bb Eb Dø G7 Cm", "ABABACCABCBC", (3, 1, 0, 2, 4, 3, 5, 2)),
    ("Copper Current", 3, 138, "Cm Fm Cm/Eb Bb Ab Eb Dø G7",
     "Eb Ab Fm Bb Cm7 Ab Fm G7", "Cm Bb Eb Fm Dø Ab G7 Cm", "AABCABBCBACC", (1, 3, 6, 4, 2, 3, 1, 2)),
    ("Open Switchback", 2, 146, "Cm Eb Bb Ab Fm Cm/Eb Ab G7",
     "Ab Cm7 Fm Eb Bb Gm7 Dø G7", "Cm Fm Ab Eb Fm Dø G7 Cm", "ABCABCAABCCC", (4, 3, 1, 2, 0, 4, 3, 1)),
    ("Parallel Tracks", -3, 144, "Cm Ab Fm G7 Cm/Eb Bb Dø G7",
     "Eb Gm7 Ab Bb Cm7 Fm Ab G7", "Cm Eb Bb Ab Fm Ab G7 Cm", "ABCCBAABACBC", (2, 5, 4, 1, 2, 4, 6, 3)),
    ("Horizon Line", 5, 141, "Cm Bb Eb Gm7 Cm/Eb Ab Fm G7",
     "Ab Eb Fm Cm7 Ab Bb Dø G7", "Cm Ab Eb Fm Cm/Eb Dø G7 Cm", "AABBCACBABCC", (5, 3, 4, 6, 4, 2, 1, 0)),
)
GROOVE = (
    ("Window Seat", 3, 122, "C6 A7 Dm7 G7 Em7 Am7 Dm7 G7",
     "Gm7 C6 Fmaj7 Bb7 Ebmaj7 D7 Dm7 G7", "Cmaj7 Am7 Fmaj7 Fm7 Em7 Dm7 G7 C6", "AABACBBCACBC", (1, 3, 4, 2, 5, 4, 1, 0)),
    ("Early Espresso", 5, 128, "Cmaj7 Em7 Fmaj7 Fm7 Em7 A7 Dm7 G7",
     "Am7 D7 Gm7 C6 Fmaj7 Dm7 D7 G7", "C6 Am7 Dm7 G7 Em7 Dm7 G7 C6", "ABABACCABCBC", (4, 2, 0, 1, 3, 2, 4, 1)),
    ("Sidewalk Light", 0, 118, "C6 Fmaj7 Em7 A7 Dm7 G7 Cmaj7 G7",
     "Fm7 Bb7 Ebmaj7 Ebmaj7 Am7 D7 Dm7 G7", "Cmaj7 A7 Dm7 Fm7 Em7 Dm7 G7 C6", "AABCABBCBACC", (2, 5, 3, 4, 2, 1, 3, 0)),
    ("Pocket Change", -2, 129, "Cmaj7 D7 Dm7 G7 C6 Fmaj7 Fm7 G7",
     "Em7 A7 Dm7 G7 Gm7 C6 Dm7 G7", "C6 Am7 Fmaj7 Bb7 Em7 Dm7 G7 C6", "ABCABCAABCCC", (3, 1, 2, 4, 5, 2, 0, 1)),
    ("Corner Table", 2, 125, "C6 Am7 Fmaj7 D7 Gm7 C6 Dm7 G7",
     "Fmaj7 Fm7 Em7 A7 Dm7 Bb7 Em7 G7", "Cmaj7 Fmaj7 Em7 Am7 Dm7 Fm7 G7 C6", "ABCCBAABACBC", (0, 2, 5, 4, 1, 3, 4, 2)),
    ("Second Cup", -3, 121, "Cmaj7 Fm7 C6 Am7 Dm7 G7 Em7 A7",
     "Dm7 G7 Em7 Am7 Gm7 C6 Fmaj7 G7", "C6 Fmaj7 Fm7 C/E Am7 Dm7 G7 C6", "AABBCACBABCC", (5, 3, 1, 2, 4, 5, 3, 0)),
)

BOOST_VARIANTS = (
    ("straight-push", 112, 0.50),
    ("light-lilt", 118, 0.60),
    ("quick-step", 123, 0.55),
)


@dataclass(frozen=True)
class Piece:
    title: str
    key: int
    bpm: int
    theme: str
    contrast: str
    return_chords: str
    form: str
    contour: tuple


def suite_pieces(style, rows):
    focus_development = ("BABACCBABC", "CCABCABABC", "BCABAACABC", "BABCCABABC", "ABCABBCABC", "CABABCABBC")
    jazz_development = ("BACBACBC", "CBABCABC", "BCABACBC", "BABCCABC", "ABCACBBC", "CABABACC")
    developments = focus_development if style == "focus" else jazz_development
    result = []
    for row, development in zip(rows, developments, strict=True):
        piece = Piece(*row)
        result.append(replace(piece, form=piece.form[:8]+development+piece.form[8:]))
    return result


def tones(chord, key):
    root, intervals = CHORDS[chord]
    return {(root+interval+key) % 12 for interval in intervals}


def nearby(pcs, target, low, high):
    notes = [pitch for pitch in range(low, high+1) if pitch % 12 in pcs]
    return min(notes, key=lambda pitch: (abs(pitch-target), pitch))


def fifth_for(chord, root, key):
    pcs = tones(chord, key)
    return nearby(pcs, root+7, root+3, root+9)


def pop_backing(root, fifth, voicing, next_root, pulse, bar, section, final):
    """Bass anticipates the downbeat; upper chords land in the bass gaps."""
    if final:
        return [(0, 3.56, root, 65)] + [(0.12+i*0.014, 3.38, p, 57) for i, p in enumerate(voicing)]
    if section == "B":
        bass = [(0, 1.29, root, 64), (2, 0.67, fifth, 59), (3+pulse, 0.31, next_root, 56)]
        hits = (1+pulse, 2+pulse)
    else:
        bass = [(0, 0.71, root, 68), (1+pulse, 0.36, root, 61),
                (2, 0.72, fifth, 64), (3+pulse, 0.30, next_root, 60)]
        hits = (pulse, 1, 2+pulse, 3) if bar % 2 else (pulse, 1, 2+pulse)
    chords = [(beat+i*0.014, 0.29 if beat % 1 else 0.41, pitch, 65-2*i-(int(beat % 1 != 0)*2))
              for beat in hits for i, pitch in enumerate(voicing)]
    return bass + chords


def pop_reply(bar, section, key, chord, pulse, contour=()):
    if (section == "B" and bar not in {2, 5}) or (section != "B" and bar not in {1, 2, 5, 6}):
        return []
    pcs = tones(chord, key)
    phrase_offset = contour[bar] if contour else 0
    start = nearby(pcs, 73+key+phrase_offset+(2 if section == "C" else 0), 70+key, 80+key)
    direction = (3 if bar in {1, 5} else -3) if not contour else (3 if contour[bar+1] >= phrase_offset else -3)
    end = nearby(pcs, start+direction, 68+key, 81+key)
    scale = {(pc+key) % 12 for pc in SCALE["major"]}
    inside = [pitch for pitch in range(min(start, end)+1, max(start, end)) if pitch % 12 in scale]
    # A compact chord tone reply, with at most one stepwise passing note.
    if inside and bar in {1, 5}:
        return [(1+pulse, 0.29, start, 52), (2, 0.22, inside[(len(inside)-1)//2], 49),
                (2+pulse, 0.73, end, 53)]
    return [(2, 0.30, start, 52), (3+pulse, 0.34, end, 51)]


def suite_reply(style, piece, chord, section, phrase, bar, previous, final):
    pcs = tones(chord, piece.key)
    scale = {(pc+piece.key) % 12 for pc in SCALE["minor" if style == "focus" else "major"]} | pcs
    # Vary the register and direction of development passages. Theme
    # repetitions recall the original shape without copying all its attacks.
    turn = (3+phrase % 4 if section == "B" else 1+phrase % 3 if section == "C" else 0)
    offset = piece.contour[(bar+turn) % 8]
    contour = 7-offset if section == "B" and phrase % 2 else offset
    goal = 71+piece.key+contour+(2 if section == "C" and phrase > 2 else 0)
    first = nearby(pcs, round(goal*0.65+previous*0.35), 72+piece.key, 84+piece.key)
    if final:
        target = nearby({piece.key % 12}, first, 72+piece.key, 83+piece.key)
        return [(0, 0.89, first, 63), (1.63, 1.60, target, 60)]
    direction = 1 if piece.contour[(bar+turn+1) % 8] >= offset else -1
    end = nearby(pcs, first+(direction*(3 if section != "B" else 2)), 72+piece.key, 84+piece.key)
    middle = nearby(scale, (first+end)//2+(direction if first == end else 0), 72+piece.key, 84+piece.key)
    if style == "groove":
        pulse = ((0.67, 1.67, 2.67), (0, 1, 2.67), (0.67, 2, 3.67))[(phrase+bar) % 3]
        if bar in {3, 7}:
            return [(pulse[0], 0.44, first, 66), (pulse[1], 0.86, end, 64)]
        return [(pulse[0], 0.37, first, 67), (pulse[1], 0.25, middle, 61), (pulse[2], 0.30, end, 66)]
    if section == "B":
        return [(0.25, 1.20, first, 68), (2, 1.14, end, 65)]
    pulse = ((0, 0.75, 1.5, 2.75), (0.25, 1, 1.75, 2.5))[(phrase+bar) % 2]
    passing = nearby(scale, end-direction*2, 72+piece.key, 84+piece.key)
    return [(beat, 0.49 if i < 3 else 0.74, note, 71 if i % 2 == 0 else 66)
            for i, (beat, note) in enumerate(zip(pulse, (first, middle, passing, end)))]


def piece_events(style, piece, pulse, start_bar, rng):
    progressions = dict(zip("ABC", (piece.theme.split(), piece.contrast.split(), piece.return_chords.split())))
    chords = [chord for section in piece.form for chord in progressions[section]]
    voicing = (54, 59, 64)
    previous = 72+piece.key
    notes, tempi, signatures = [], [], []
    for index, chord in enumerate(chords):
        phrase, bar = divmod(index, 8)
        section = piece.form[phrase]
        final = index == len(chords)-1
        root = bass_root(chord, piece.key)
        fifth = fifth_for(chord, root, piece.key)
        next_root = bass_root(chords[min(index+1, len(chords)-1)], piece.key)
        ceiling = 72+piece.key
        voicing = comp_voicing(chord, piece.key, root, ceiling, voicing)

        if style == "pop":
            backing = pop_backing(root, fifth, voicing, next_root, pulse, bar, section, final)
            lead = [] if final or (phrase == 0 and bar < 4) else pop_reply(
                bar, section, piece.key, chord, pulse, piece.contour)
        else:
            backing = accompaniment("focus-velocity" if style == "focus" else "morning-groove",
                                    root, fifth, voicing, next_root, section == "B" or phrase == 0,
                                    bar, final)
            lead = suite_reply(style, piece, chord, section, phrase, bar, previous, final)
        if lead:
            if max(abs(a-b) for a, b in zip((previous, *(p for _, _, p, _ in lead)),
                                             (p for _, _, p, _ in lead))) > 12:
                raise ValueError(f"Sudden melodic leap in {piece.title}")
            previous = lead[-1][2]
        signatures.append((chord, tuple((round(beat*12), pitch-piece.key) for beat, _, pitch, _ in lead)))

        arc = (-2, 0, 1, 3, 2, 1, 0, -2)[bar]
        for hand, events in enumerate((backing, lead)):
            for beat, length, pitch, velocity in events:
                offset = max(0, round(beat*TPB)+rng.randint(-3, 3))
                tick = (start_bar+index)*METER
                end = min(tick+offset+round(length*TPB), tick+METER-18)
                notes.append(Note(tick+offset, end, pitch, velocity+arc+rng.randint(-1, 1), hand))
        tempo = piece.bpm+(1 if section == "C" else -1 if section == "B" else 0)
        tempo -= (2 if bar == 7 else 0)+(1 if final else 0)
        tempi.append(max(110, tempo) if style == "pop" else tempo)
    cadences = ("C", "C6", "Cm")
    if chords[-1] not in cadences or chords[-2] != "G7":
        raise ValueError(f"No dominant–tonic ending in {piece.title}")
    return notes, tempi, {tuple(signatures[i:i+8]) for i in range(0, len(chords), 8)}


def write_midi(path, notes, tempi, total_seconds=None, hand=None):
    beats = sum(mido.bpm2tempo(bpm)*4 for bpm in tempi)/1e6
    ratio = (total_seconds-1.8)/beats if total_seconds else 1.0
    tempos = [round(mido.bpm2tempo(bpm)*ratio) for bpm in tempi]
    timeline = [(bar*METER, -1, tempo, 0) for bar, tempo in enumerate(tempos)]
    for _, grouped in groupby(sorted((n for n in notes if hand is None or hand == n.hand),
                                     key=lambda n: (n.pitch, n.start)), key=lambda n: n.pitch):
        repeated = list(grouped)
        for i, note in enumerate(repeated):
            off = min(note.end, repeated[i+1].start-1) if i+1 < len(repeated) else note.end
            if off <= note.start:
                raise ValueError("Simultaneous same-pitch attacks")
            timeline.extend(((note.start, 1, note.pitch, note.velocity), (off, 0, note.pitch, 0)))
    midi = mido.MidiFile(ticks_per_beat=TPB)
    track = midi.add_track("5AM STUDIO - original piano")
    track.append(mido.Message("program_change", program=0))
    cursor, active = 0, set()
    for tick, kind, value, velocity in sorted(timeline):
        if kind == -1:
            track.append(mido.MetaMessage("set_tempo", tempo=value, time=tick-cursor))
        else:
            if bool(kind) == (value in active):
                raise ValueError("Invalid note lifecycle")
            active.symmetric_difference_update({value})
            track.append(mido.Message("note_on" if kind else "note_off", note=value, velocity=velocity,
                                      time=tick-cursor))
        cursor = tick
    if active:
        raise ValueError("Unresolved MIDI notes")
    track.append(mido.MetaMessage("end_of_track", time=len(tempi)*METER-cursor))
    midi.save(path)
    seconds = total_seconds or round(mido.MidiFile(path).length+1.8, 2)
    return seconds, tempos


def compose(style, pieces, pulse, directory, filename, seconds=None):
    notes, tempi, signatures, sections = [], [], set(), []
    for piece in pieces:
        events, piece_tempi, patterns = piece_events(style, piece, pulse, len(tempi),
                                                     random.Random(f"5am/v2/{style}/{piece.title}"))
        if len(patterns) < 3 or patterns & signatures:
            raise ValueError("A movement shares an entire eight-bar melodic and harmonic phrase with another")
        sections.append({"title": piece.title, "key_shift_semitones": piece.key, "form": piece.form,
                         "bars": len(piece_tempi), "first_bar": len(tempi),
                         "unique_eight_bar_phrases": len(patterns)})
        notes.extend(events)
        tempi.extend(piece_tempi)
        signatures.update(patterns)
    midi = directory/f"{filename}.mid"
    duration, tempo_map = write_midi(midi, notes, tempi, seconds)
    limits = {"pop": (110, 125), "focus": (130, 150), "groove": (110, 135)}[style]
    observed = [round(mido.tempo2bpm(tempo), 2) for tempo in tempo_map]
    if min(observed) < limits[0]-0.01 or max(observed) > limits[1]+0.01:
        raise ValueError(f"{style} has tempo outside its limits: {min(observed)}, {max(observed)}")
    clock = [0.0]
    for tempo in tempo_map:
        clock.append(clock[-1]+4*tempo/1e6)
    for movement in sections:
        movement["start_seconds"] = round(clock[movement["first_bar"]], 2)
    lead = Counter(n.start//METER for n in notes if n.hand == 1)
    data = {"style": style, "duration_target": duration, "bpm_range": [min(observed), max(observed)],
            "movements": sections, "total_bars": len(tempi), "eight_bar_phrases": len(signatures),
            "melody_note_share": round(sum(lead.values())/len(notes), 3),
            "lead_active_bar_share": round(len(lead)/len(tempi), 3),
            "max_melody_attacks_per_bar": max(lead.values()), "midi_sha256": digest(midi)}
    if style == "pop":
        melody = mean(n.velocity for n in notes if n.hand == 1)
        rhythm = mean(n.velocity for n in notes if n.hand == 0)
        if data["lead_active_bar_share"] > 0.52 or rhythm-melody < 8 or max(lead.values()) > 3:
            raise ValueError("Melody dominates the pop arrangement")
        data.update(lead_mean_velocity=round(melody, 1), backing_mean_velocity=round(rhythm, 1))
    return midi, duration, data, (notes, tempi)


def render(path, duration, bank, piano, title):
    wave = path.with_suffix(".wav")
    mp3 = path.with_suffix(".mp3")
    piano_wave(bank, path, wave)
    encode(wave, mp3, duration, piano.credit, f"5AM STUDIO | {title}")
    result = analyze(mp3, duration)
    wave.unlink()
    if not result["passed"]:
        raise ValueError(f"Decoded MP3 failed quality checks: {title}: {result}")
    return result


def stem_lufs(path, notes, tempi, duration, bank, hand):
    midi, wave = (path.with_name(f"{path.stem}-{hand}.{ext}") for ext in ("mid", "wav"))
    # Same MIDI timing as the candidate. Measure the original synth mix before mastering.
    write_midi(midi, notes, tempi, hand=hand)
    piano_wave(bank, midi, wave)
    result = float(loudnorm_json(wave, duration)["input_i"])
    wave.unlink()
    midi.unlink()
    return result


def boosts(out, bank, piano):
    variants = []
    for name, bpm, pulse in BOOST_VARIANTS:
        key = 2
        piece = Piece("Morning Boost Ver.2", key, bpm, POP_A, POP_B, POP_RETURN, "AABC", ())
        midi, duration, data, (notes, tempi) = compose("pop", (piece,), pulse, out, name)
        data["audio"] = render(midi, duration, bank, piano, f"Morning Boost {name}")
        lead = stem_lufs(midi, notes, tempi, duration, bank, 1)
        backing = stem_lufs(midi, notes, tempi, duration, bank, 0)
        data.update(variant=name, pulse=pulse, base_bpm=bpm, lead_lufs=lead, backing_lufs=backing,
                    backing_lead_gap_lu=round(backing-lead, 2))
        if backing-lead < 7:
            raise ValueError("Pop melody stem is too loud relative to the groove")
        variants.append(data)
    # Favor a compact dynamic spread and sufficient transient headroom for the BGM use case.
    selected = min(variants, key=lambda item: (abs(item["audio"]["lra"]-4), -item["backing_lead_gap_lu"],
                                               item["audio"]["true_peak"]))
    piece = Piece("Morning Boost Ver.2", 2, selected["base_bpm"], POP_A,
                  POP_B, POP_RETURN, "AAABACABABAC", ())
    midi, duration, data, (notes, tempi) = compose("pop", (piece,), selected["pulse"], out, "Morning Boost Ver.2")
    if not 180 <= duration <= 300:
        raise ValueError("Final pop render is not in the three-to-five-minute range")
    data["audio"] = render(midi, duration, bank, piano, piece.title)
    lead = stem_lufs(midi, notes, tempi, duration, bank, 1)
    backing = stem_lufs(midi, notes, tempi, duration, bank, 0)
    if backing-lead < 7:
        raise ValueError("Final pop melody stem is too loud relative to the groove")
    data.update(selected_variant=selected["variant"], lead_lufs=lead, backing_lufs=backing,
                backing_lead_gap_lu=round(backing-lead, 2))
    return data, variants


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--only", choices=("boost", "focus", "groove"))
    args = parser.parse_args()
    key, piano = identify(args.bank)
    if key != "yamaha":
        raise ValueError("Keep the verified Yamaha C5 instrument used in the listening comparison")
    args.output.mkdir(parents=True, exist_ok=True)
    targets = (args.only,) if args.only else ("boost", "focus", "groove")
    for style in targets:
        if style == "boost":
            data, variants = boosts(args.output, args.bank, piano)
            data["candidates"] = variants
        else:
            title, spec = ("Focus Velocity", FOCUS) if style == "focus" else ("Morning Groove", GROOVE)
            midi, duration, data, _ = compose(style, suite_pieces(style, spec), 0,
                                                args.output, title, 1800)
            data["audio"] = render(midi, duration, args.bank, piano, title)
        data["piano"] = manifest(piano)
        data["source_works"] = []
        (args.output/f"{style}-validation.json").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
        print(style, data["audio"], flush=True)


if __name__ == "__main__":
    main()
