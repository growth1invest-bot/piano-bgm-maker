"""Research masters for approved pop expansion and a paired Focus arrangement."""

import argparse
import json
import math
import random
import wave
from collections import Counter
from dataclasses import replace
from pathlib import Path

import mido
import numpy as np

from bgm.listening import analyze, encode, loudnorm_json
from bgm.media import piano_wave
from bgm.music import Note, TPB
from bgm.piano import digest, identify, manifest
from .genre_piano import bass_root, comp_voicing
from .genre_piano_v2 import METER, Piece, compose, fifth_for, nearby, render, tones, write_midi

BOOST = (
    ("Ready for Daylight", 2, 112, "C6 C/E Fmaj7 C/E Dm7 F G7 C6",
     "Am7 Fmaj7 C Dm7 Em7 F Dm7 G7", "C6 Fmaj7 C/E Am7 Dm7 F G7 C6",
     "AABCABACBCCABCABC", (-2, 1, 2, 0, 1, 2, 0, -1)),
    ("From the Landing", 5, 112, "C6 Fmaj7 Em7 Am7 Dm7 G7 C6 C6",
     "Fmaj7 Em7 Am7 C/E Dm7 F Dm7 G7", "C6 G/B Am7 C/E Fmaj7 Dm7 G7 C6",
     "ABAACBCCABABCCABCC", (0, 3, 1, 0, -1, 0, 2, 1)),
    ("Lemon Paper", 0, 112, "Cmaj7 G/B Am7 F Em7 Dm7 G7 C6",
     "Em7 Am7 Fmaj7 C/E F D7 Dm7 G7", "C6 C/E Fmaj7 G Am7 Dm7 G7 C6",
     "ABABCABCABACCABBC", (1, -1, 2, 3, 1, -1, 2, 0)),
    ("Open Blinds", 3, 114, "C6 C/E Dm7 Fmaj7 Em7 Am7 G7 C6",
     "Fmaj7 Dm7 C/E Am7 Fmaj7 D7 Dm7 G7", "Cmaj7 F Am7 G/B Fmaj7 Dm7 G7 C6",
     "ACABBACBACCAABCACC", (2, 0, -1, 2, 1, 0, 3, 0)),
    ("Letters in the Sun", -2, 111, "C6 Fmaj7 C/E G/B Am7 Dm7 G7 C6",
     "Am7 Em7 F Dm7 C/E F Dm7 G7", "C6 C/E Am7 Em7 Fmaj7 Dm7 G7 C6",
     "AABCCABABCAABCCBC", (0, 1, 3, 2, 1, 2, -1, 0)),
    ("The Good Hour", 1, 112, "Cmaj7 Em7 Fmaj7 C/E Am7 Dm7 G7 C6",
     "Fmaj7 Am7 Dm7 G C/E Em7 Dm7 G7", "C6 G/B Em7 Am7 Dm7 Fmaj7 G7 C6",
     "ABCABACABCCABABACC", (1, -1, 0, 2, 3, 0, 1, -1)),
)

FOCUS_FORM = "AABDCBCADBABCDBC"
FOCUS_HARMONY = {
    "A": "Cm Ab Eb Bb Cm/Eb Fm Dø G7",
    "B": "Eb Bb Cm7 Gm7 Ab Eb Fm G7",
    "C": "Cm Fm Ab Eb Bb Dø G7 Cm",
    "D": "Ab Eb Fm Cm/Eb Bb Ab Dø G7",
}
ROLE = ("bass", "pulses", "inner", "upper", "brush")
PROGRAM_CREDIT = (
    "Strings, bass and brush: original 5AM STUDIO additive/noise synthesis, no recorded samples. "
    "Arrangement and MIDI: original 5AM STUDIO research score."
)
RATE = 44100


def check_audio(path, duration):
    result = analyze(path, duration)
    if not result["passed"]:
        raise ValueError(f"Audio verification failed for {path.name}: {result}")
    return result


def render_boost(out, bank, piano):
    title = "Morning Boost Ver.2 - 30min"
    path, seconds, data, (notes, tempi) = compose(
        "pop", [Piece(*row) for row in BOOST], 0.50, out, title, 1800)
    data["audio"] = render(path, seconds, bank, piano, title)
    # Sample the same sixteen bars of each movement for a matched stem comparison.
    # Keep the actual MIDI timing and the original synth velocities.
    sampled, sampled_tempi = [], []
    for movement in data["movements"]:
        first = movement["first_bar"]+16
        shift = (len(sampled_tempi)-first)*METER
        sampled.extend(replace(n, start=n.start+shift, end=n.end+shift)
                       for n in notes if first <= n.start//METER < first+16)
        sampled_tempi.extend(tempi[first:first+16])
    full = mido.MidiFile(path).length
    nominal = sum(mido.bpm2tempo(bpm)*4 for bpm in tempi)/1e6
    sampled_seconds = 1.8 + full/nominal*sum(mido.bpm2tempo(bpm)*4 for bpm in sampled_tempi)/1e6
    levels = []
    for hand in (0, 1):
        midi = out/f"boost-check-{hand}.mid"
        wav = midi.with_suffix(".wav")
        write_midi(midi, sampled, sampled_tempi, sampled_seconds, hand=hand)
        piano_wave(bank, midi, wav)
        levels.append(float(loudnorm_json(wav, sampled_seconds)["input_i"]))
        wav.unlink()
        midi.unlink()
    gap = round(levels[0]-levels[1], 2)
    if not 8 <= gap <= 14:
        raise ValueError(f"Pop balance differs from the approved profile: {gap} LU")
    data.update(filename=path.with_suffix(".mp3").name, stem_sample_seconds=round(sampled_seconds, 1),
                stem_sample_bars=len(sampled_tempi), backing_lufs=levels[0], melody_lufs=levels[1],
                backing_minus_melody_lu=gap, pulse=0.50, piano=manifest(piano), source_works=[])
    return data


def focus_score(form=FOCUS_FORM, harmony=None, shape=(0, 2, 4, 3, 5, 3, 1, 0),
                seed="5am/focus/dialogue", tempo_offset=0):
    harmony = FOCUS_HARMONY if harmony is None else harmony
    chords = [chord for section in form for chord in harmony[section].split()]
    rng = random.Random(seed)
    lines = {"inner": 62, "upper": 72}
    notes, tempi, owners, phrases = [], [], Counter(), set()
    cells = []
    voicing = (50, 55, 59)
    for i, chord in enumerate(chords):
        phrase, bar = divmod(i, 8)
        section = form[phrase]
        final = i == len(chords)-1
        pc = tones(chord, 0)
        bass = bass_root(chord, 0)
        fifth = fifth_for(chord, bass, 0)
        if fifth >= 51:
            fifth -= 12
        voicing = comp_voicing(chord, 0, bass, 70, voicing)
        contour = shape[(bar+(phrase % 4 if section != "A" else 0)) % 8]
        if section == "D":
            contour = 5-contour
        first = "inner" if (bar//2+phrase)%2 == 0 else "upper"
        second = "upper" if first == "inner" else "inner"
        owners[first] += 1

        def add(role, beat, length, pitch, velocity):
            start = i*METER+max(0, round(beat*TPB)+rng.randint(-3, 3))
            end = min(start+round(length*TPB), (i+1)*METER-32)
            notes.append(Note(start, end, pitch, velocity+rng.randint(-1, 1), ROLE.index(role)))

        if final:
            add("bass", 0, 3.55, bass, 62)
            add("inner", 0.02, 3.47, 63, 58)
            add("upper", 0.08, 3.4, 72, 59)
            add("pulses", 0.16, 3.38, 55, 57)
            signature = (chord, first, 63, 72)
        else:
            relaxed = section == "B" or phrase == 0
            for beat, pitch in ((0, bass), (1.5, fifth), (2.5, bass), (3.5, fifth)):
                if not relaxed or beat in (0, 2.5):
                    add("bass", beat, 0.43 if not relaxed else 0.73, pitch, 63 if beat == 0 else 59)
            pattern = (0.5, 1, 2.5, 3) if relaxed else (0.5, 1, 1.5, 2.5, 3, 3.5)
            pulse_notes = tuple(pitch for pitch in voicing if pitch < 60) or (voicing[0]-12,)
            for j, beat in enumerate(pattern):
                add("pulses", beat, 0.38, pulse_notes[(j+bar) % len(pulse_notes)], 61 if j % 2 == 0 else 57)
            motif = {}
            for j, role in enumerate((first, second)):
                floor, top = (60, 68) if role == "inner" else (72, 79)
                goal = floor+contour+(1 if j else 0)
                start = nearby(pc, round(0.55*lines[role]+0.45*goal), floor, top)
                direction = 2 if shape[(bar+1)%8] >= contour else -2
                end = nearby(pc, start+direction, floor, top)
                if max(abs(start-lines[role]), abs(end-start)) > 7:
                    raise ValueError("A Focus line moved more than a fifth")
                lines[role] = end
                beat = ((0.25, 0.99) if relaxed else (0, 0.75)) if j == 0 else (2, 2.75)
                add(role, beat[0], 0.55, start, 62 if j == 0 else 61)
                add(role, beat[1], 1.85 if j == 0 else 0.83, end, 61 if j == 0 else 62)
                motif[role] = (start, end)
            signature = (chord, first, motif["inner"], motif["upper"])
            if not relaxed and bar % 2 == 0:
                add("brush", 1, 0.14, 42, 42)
                add("brush", 3, 0.14, 42, 40)
        cells.append(signature)
        if bar == 7:
            phrases.add(tuple(cells))
            cells = []
        bpm = (140 if section == "B" else 144)+(1 if section == "C" else 0)
        tempi.append(bpm+tempo_offset-(2 if bar == 7 else 0))
    by_bar = {role: {} for role in ("inner", "upper")}
    for note in notes:
        role = ROLE[note.hand]
        if role in by_bar:
            by_bar[role].setdefault(note.start//METER, []).append(note)
    overlap = sum(any(min(a.end, b.end)-max(a.start, b.start) >= TPB//2
                      for a in by_bar["inner"][bar] for b in by_bar["upper"][bar])
                  for bar in range(len(chords)))
    if len(phrases) < 9 or min(owners.values()) < 0.44*len(chords) or overlap < 0.9*len(chords):
        raise ValueError(f"Focus voice interactions: {len(phrases)} phrases, {owners} handoffs, {overlap} overlaps")
    return notes, tempi, {
        "form": form, "bars": len(tempi), "first_voice_bars": dict(owners),
        "bars_with_inner_and_upper_overlap_at_least_half_beat": overlap,
        "distinct_eight_bar_phrases": len(phrases), "bpm_range": [min(tempi), max(tempi)],
        "voice_ranges": {name: [min(p), max(p)] for name in ROLE for p in [[n.pitch for n in notes if
                        n.hand == ROLE.index(name)]]}, "source_works": [],
    }


def ensemble_roles(notes):
    result = {"piano": [], "strings": [], "bass": [], "brush": []}
    for note in notes:
        role = ROLE[note.hand]
        phrase = note.start//(METER*8)
        if role in {"bass", "brush"}:
            destination = role
        elif role == ("inner" if phrase%2 else "upper"):
            destination = "strings"
        else:
            destination = "piano"
        result[destination].append(note)
    return result


def synth_note(instrument, note, duration, rng):
    tail = {"strings": 0.13, "bass": 0.09, "brush": 0.04}[instrument]
    t = np.arange(round((duration+tail)*RATE))/RATE
    f = 440*2**((note.pitch-69)/12)
    if instrument == "strings":
        phi = 2*np.pi*f*t + 0.10*np.sin(2*np.pi*5.2*t)
        raw = (np.sin(phi)+0.30*np.sin(2*phi)+0.16*np.sin(3*phi)+0.09*np.sin(4*phi)
               +0.17*np.sin(2*np.pi*f*1.0028*t))
        opening = np.minimum(t/0.072, 1)**1.2
    elif instrument == "bass":
        phi = 2*np.pi*f*t
        raw = (np.sin(phi)+0.48*np.sin(2*phi)*np.exp(-5*t)+0.19*np.sin(3*phi)*np.exp(-9*t))*np.exp(-2.8*t)
        opening = np.minimum(t/0.010, 1)
    else:
        white = rng.standard_normal(len(t))
        raw = np.diff(white, prepend=0)*0.24*np.exp(-22*t)
        opening = np.minimum(t/0.017, 1)
    envelope = opening*np.clip((duration+tail-t)/tail, 0, 1)**1.4
    return (raw*envelope*(note.velocity/65)**1.3).astype(np.float32)


def mix_ensemble(piano_wav, wav, instruments, tempo_map):
    with wave.open(str(piano_wav), "rb") as reader:
        if (reader.getsampwidth(), reader.getnchannels(), reader.getframerate()) != (2, 2, RATE):
            raise ValueError("Unexpected synthesized piano format")
        piano = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2").reshape(-1, 2)
    mixture = piano.astype(np.float32)/32768
    del piano
    starts = np.concatenate(([0.], np.cumsum([4*tempo/1e6 for tempo in tempo_map])))
    rng = np.random.default_rng(5923)
    rms = {"piano": round(20*math.log10(float(np.linalg.norm(mixture))/math.sqrt(mixture.size)), 2)}
    for name in ("strings", "bass", "brush"):
        stem = np.zeros(len(mixture), dtype=np.float32)
        for note in instruments[name]:
            bar, offset = divmod(note.start, METER)
            seconds_per_tick = tempo_map[bar]/(TPB*1e6)
            sample = round((starts[bar]+offset*seconds_per_tick)*RATE)
            signal = synth_note(name, note, (note.end-note.start)*seconds_per_tick, rng)
            stem[sample:sample+len(signal)] += signal
        gain = {"strings": 0.020, "bass": 0.028, "brush": 0.095}[name]
        stem *= gain
        rms[name] = round(20*math.log10(float(np.linalg.norm(stem))/math.sqrt(stem.size)), 2)
        pan = {"strings": (0.65, 1.0), "bass": (1.0, 1.0), "brush": (1.0, 0.73)}[name]
        mixture[:, 0] += stem*pan[0]
        mixture[:, 1] += stem*pan[1]
    peak = max(float(mixture.max()), -float(mixture.min()))
    mixture *= min(1., 0.95/peak)
    with wave.open(str(wav), "wb") as output:
        output.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        for start in range(0, len(mixture), 8*RATE):
            output.writeframesraw(np.round(mixture[start:start+8*RATE]*32767).astype("<i2").tobytes())
    return rms


def render_focus(out, bank, piano, score=None, total_seconds=None):
    notes, tempi, data = focus_score() if score is None else score
    suffix = " - 30min" if total_seconds else ""
    a = f"Focus Velocity Ver.2 A{suffix}"
    b = f"Focus Velocity Ver.2 B{suffix}"
    a_score, b_score = (out/f"{name}.mid" for name in (a, b))
    seconds, tempo_map = write_midi(a_score, [n for n in notes if ROLE[n.hand] != "brush"], tempi, total_seconds)
    data["A"] = {"filename": f"{a}.mp3", "audio": render(a_score, seconds, bank, piano, a),
                 "midi_sha256": digest(a_score)}
    instruments = ensemble_roles(notes)
    write_midi(b_score, instruments["piano"], tempi, total_seconds)
    piano_wav = out/"focus-b-piano.wav"
    merged = out/"focus-b-mix.wav"
    piano_wave(bank, b_score, piano_wav)
    rms = mix_ensemble(piano_wav, merged, instruments, tempo_map)
    pitched = [rms[role] for role in ("piano", "strings", "bass")]
    if max(pitched)-min(pitched) > 4 or not 12 <= rms["piano"]-rms["brush"] <= 23:
        raise ValueError(f"Focus ensemble stems are unbalanced: {rms}")
    encoded = out/f"{b}.mp3"
    encode(merged, encoded, seconds, f"{piano.credit} {PROGRAM_CREDIT}", f"5AM STUDIO | {b}")
    data["B"] = {"filename": encoded.name, "audio": check_audio(encoded, seconds),
                 "piano_midi_sha256": digest(b_score), "pre_master_stem_dbfs_rms": rms,
                 "instrument_note_counts": {name: len(events) for name, events in instruments.items()},
                 "credit": PROGRAM_CREDIT}
    piano_wav.unlink()
    merged.unlink()
    data["piano"] = manifest(piano)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--only", choices=("boost", "focus"), required=True)
    args = parser.parse_args()
    key, piano = identify(args.bank)
    if key != "yamaha":
        raise ValueError("Use the approved Yamaha SoundFont")
    args.output.mkdir(parents=True, exist_ok=True)
    result = (render_boost if args.only == "boost" else render_focus)(args.output, args.bank, piano)
    (args.output/f"{args.only}-validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    print(args.only, "passed", flush=True)


if __name__ == "__main__":
    main()
