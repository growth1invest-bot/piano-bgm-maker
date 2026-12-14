"""Review-only editions, score-aware performances and a hand-voiced jazz study."""

import hashlib
import json
import math
from pathlib import Path

import mido

from .piano import digest

ROOT = Path(__file__).parent


def catalog():
    rows = json.loads((ROOT / "classical_catalog.json").read_text())
    works = {row["id"]: row for row in rows}
    if len(works) != len(rows):
        raise ValueError("Duplicate work ID")
    return works


def claims_ledger():
    ledger = json.loads((ROOT / "classical_claims.json").read_text())
    if type(ledger["publication_hold"]) is not bool or not ledger["claims"].keys() <= catalog().keys():
        raise ValueError("Invalid classical rights hold ledger")
    return ledger


def require_no_claim(work_ids):
    blocked = claims_ledger()["claims"].keys() & set(work_ids)
    if blocked:
        raise ValueError(f"Classical source on Content ID hold: {', '.join(sorted(blocked))}")


def score(work):
    if work["license"] not in {"CC0-1.0", "CC-BY-4.0"} or set(work["original_rights"]) != {"JP", "US", "EU"}:
        raise ValueError("Score rights are incomplete")
    path = ROOT / "classical_scores" / f"{work['id']}.mid"
    if digest(path) != work["sha256"]:
        raise ValueError(f"Score failed hash verification: {work['id']}")
    return mido.MidiFile(path)


def events(midi):
    """Read the written onset/release and tempo across all source tracks."""
    position = 0
    elapsed = 0.0
    tempo = 500000
    notes = []
    for msg in mido.merge_tracks(midi.tracks):
        position += msg.time
        elapsed += mido.tick2second(msg.time, midi.ticks_per_beat, tempo)
        if msg.type == "set_tempo":
            tempo = msg.tempo
        if msg.type in {"note_on", "note_off"} or (msg.type == "control_change" and msg.control == 64):
            notes.append((position / midi.ticks_per_beat, elapsed, msg))
    return notes


def attack(msg):
    return msg.type == "note_on" and msg.velocity > 0


def note_signature(notes):
    return [(msg.type, msg.channel, msg.note, bool(attack(msg))) for _, _, msg in notes if hasattr(msg, "note")]


def fingerprint(notes):
    hits = [(round(beat * 96), msg.note) for beat, _, msg in notes if attack(msg)]
    first_beat, first_pitch = hits[0]
    contour = [(beat - first_beat, note - first_pitch) for beat, note in hits]
    return hashlib.sha256(json.dumps(contour).encode()).hexdigest()


# Gmaj9–Dmaj9 grows into Bm9–E13–Em9–A13sus–Gmaj9–Dmaj9.
# Use spaced bass and shell voicings under the source line, avoiding the melody register.
JAZZ_SHELLS = (
    (43, 54, 57, 59, 62), (38, 54, 57, 61, 64), (43, 54, 57, 59, 62), (38, 54, 57, 61, 64),
    (47, 54, 57, 61, 62), (40, 50, 56, 59, 61), (40, 50, 54, 55, 59), (45, 50, 54, 55, 59),
    (43, 54, 57, 59, 62), (38, 54, 57, 61, 64), (43, 54, 57, 59, 62), (38, 54, 57, 61, 64),
    (47, 54, 57, 61, 62), (40, 50, 56, 59, 61), (40, 50, 54, 55, 59), (45, 50, 54, 55, 59),
)


def jazz_study(notes, source):
    if source != "satie-1":
        raise ValueError("The jazz study is voiced specifically for Gymnopédie No. 1")
    beat_seconds = 1.0
    start_melody = [(beat, msg.note) for beat, _, msg in notes if attack(msg) and 13 <= beat < 23 and msg.note >= 69]
    if [pitch for _, pitch in start_melody] != [78, 81, 79, 78, 73, 71, 73, 74, 69]:
        raise ValueError("Unexpected source theme for jazz study")
    # At beat 24 and 48 the written high accompaniment/melody hands back to the original.
    kept = []
    for beat, seconds, msg in notes:
        if beat < 48 and hasattr(msg, "note") and msg.note < 69:
            if not (beat in {24, 48} and msg.note == 66):
                continue
        kept.append((beat, seconds, msg))
    for measure, shell in enumerate(JAZZ_SHELLS):
        base = measure * 3
        melody = [pitch for beat, pitch in start_melody if base % 24 <= beat < base % 24 + 3]
        if any(abs(pitch - note) <= 2 for pitch in melody for note in shell):
            raise ValueError("Jazz shell crowds the source melody")
        for index, note in enumerate(shell):
            # A bass pickup and lightly rolled voicing leave the soprano on its written beats.
            at = base + (0 if index == 0 else 1 + (index - 1) * 0.027)
            end = base + (2.55 if index == 0 else 2.92)
            for tick, name, velocity in ((at, "note_on", 59 if index == 0 else 53), (end, "note_off", 0)):
                kept.append((tick, tick * beat_seconds, mido.Message(name, channel=8, note=note, velocity=velocity)))
    kept.sort(key=lambda entry: entry[1])
    return kept


def perform(midi, destination, mode, factor=1.0, source=""):
    original = events(midi)
    if not original or mode not in {"A", "B", "C"} or not 0.9 <= factor <= 1.12:
        raise ValueError("Invalid score, mode or tempo factor")
    notes = jazz_study(original, source) if mode == "C" else original
    output = mido.MidiFile(ticks_per_beat=960)
    track = output.add_track()
    track.append(mido.MetaMessage("set_tempo", tempo=500000))
    top_at = {}
    for _, seconds, msg in notes:
        if attack(msg):
            top_at[seconds] = max(top_at.get(seconds, 0), msg.note)
    last_seconds = max(seconds for _, seconds, _ in notes)
    written_velocities = {msg.velocity for _, _, msg in original if attack(msg)}
    velocity_is_placeholder = written_velocities == {127}
    last_tick = 0
    attack_velocities = []
    for _, seconds, msg in notes:
        # A smooth phrase envelope shapes timing while preserving score order and chord onsets.
        phase = seconds / 14 * math.tau
        drift = (0.031 if mode == "A" else 0.045) * math.sin(phase)
        at = round((seconds + drift) * factor * 1920)
        if attack(msg):
            ending = min(1.0, seconds / 3, max(0.0, (last_seconds - seconds) / 5))
            voice = 3 if msg.note == top_at[seconds] and msg.note >= 65 else -1
            written_touch = 78 if velocity_is_placeholder else msg.velocity
            velocity = (written_touch * 0.56 + 15 if mode == "B" else written_touch * 0.71 + 7)
            velocity += voice + math.cos(phase) * (2 if mode == "A" else 3) - (1 - ending) * 5
            value = max(23, min(91, round(velocity)))
            msg = msg.copy(velocity=value)
            attack_velocities.append(value)
        track.append(msg.copy(time=at - last_tick))
        last_tick = at
    output.save(destination)
    regenerated = events(mido.MidiFile(destination))
    if note_signature(regenerated) != note_signature(notes):
        raise ValueError("Rendered MIDI changed score notes or their order")
    errors = [abs(out_time - ((in_time + (0.031 if mode == "A" else 0.045)
                              * math.sin(in_time / 14 * math.tau)) * factor))
              for (_, out_time, _), (_, in_time, _) in zip(regenerated, notes, strict=True)]
    if max(errors) > 0.001:
        raise ValueError("Rendered MIDI changed written rhythms beyond the performance envelope")
    if mode != "C" and note_signature(notes) != note_signature(original):
        raise ValueError("Classical rendition differs from written pitch or structure")
    onset_times = sorted({seconds for _, seconds, msg in regenerated if attack(msg)})
    max_attack_gap = max((b-a for a, b in zip(onset_times, onset_times[1:])), default=0)
    return {"source_contour": fingerprint(original), "notes": len(attack_velocities),
            "verified_note_sequence": True, "max_timing_residual_ms": round(max(errors)*1000, 3),
            "max_phrase_tempo_change_pct": round(max(0.031, 0.045 if mode != "A" else 0) * math.tau / 14 * 100, 2),
            "first_attack_seconds": round(onset_times[0], 5),
            "max_attack_gap_seconds": round(max_attack_gap, 3), "velocity_min": min(attack_velocities),
            "velocity_max": max(attack_velocities), "score_seconds": round(last_tick / 1920, 4),
            "arrangement": "source pitches and form; shaped piano touch" if mode == "A" else
                           "source pitches and form; softened and balanced melody/inner voices" if mode == "B" else
                           "voiced jazz shells and intact source soprano in opening 16 bars; written final form"}
