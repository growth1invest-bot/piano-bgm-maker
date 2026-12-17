"""Create matched 30-minute Focus Velocity masters from seven new pieces and the approved score."""

import argparse
import json
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import mido

from bgm.piano import identify
from .genre_followup import METER, ROLE, focus_score, render_focus, ensemble_roles

NEW_PIECES = (
    ("Glass Circuit", 2, 1, "AABDACBBCDABDCABC", (1, 4, 2, 5, 3, 1, 4, 0),
     "Cm Gm7 Ab Eb Fm Cm/Eb Dø G7", "Ab Eb Bb Cm7 Fm Ab Dø G7",
     "Cm Ab Fm Bb Eb Dø G7 Cm", "Eb Bb Ab Cm/Eb Fm Eb Dø G7"),
    ("Paper Bridges", -2, -1, "ABADCBACDBACABCDC", (4, 1, 3, 0, 2, 5, 3, 1),
     "Cm Fm Cm/Eb Bb Ab Eb Dø G7", "Eb Ab Fm Bb Cm7 Ab Fm G7",
     "Cm Bb Eb Fm Dø Ab G7 Cm", "Fm Ab Eb Gm7 Cm/Eb Ab Dø G7"),
    ("Parallel Windows", 3, 0, "ABACDBDACBBADCBCC", (0, 3, 5, 4, 2, 1, 3, 2),
     "Cm Eb Bb Ab Fm Cm/Eb Ab G7", "Ab Cm7 Fm Eb Bb Gm7 Dø G7",
     "Cm Fm Ab Eb Fm Dø G7 Cm", "Bb Eb Fm Ab Cm Ab Dø G7"),
    ("Quiet Dispatch", -3, -2, "ABBDACBADBCACDBCC", (5, 2, 4, 1, 3, 0, 2, 1),
     "Cm Ab Fm G7 Cm/Eb Bb Dø G7", "Eb Gm7 Ab Bb Cm7 Fm Ab G7",
     "Cm Eb Bb Ab Fm Ab G7 Cm", "Ab Cm/Eb Eb Fm Dø Ab Dø G7"),
    ("Signals in Glass", 5, 1, "AABBDCABDCABCABDC", (2, 0, 4, 5, 1, 3, 4, 0),
     "Cm Bb Eb Gm7 Cm/Eb Ab Fm G7", "Ab Eb Fm Cm7 Ab Bb Dø G7",
     "Cm Ab Eb Fm Cm/Eb Dø G7 Cm", "Eb Bb Cm7 Ab Fm Eb Ab G7"),
    ("Night Relay", 1, 0, "ADABCBADDACBCABCC", (1, 5, 3, 2, 4, 0, 2, 4),
     "Cm Eb Ab Bb Cm/Eb Fm Ab G7", "Fm Bb Eb Ab Cm7 Fm Dø G7",
     "Cm Bb Fm Ab Cm/Eb Dø G7 Cm", "Ab Eb Gm7 Cm7 Dø Fm Ab G7"),
    ("Home Signal", -1, -1, "ABCDABCACDBACBCC", (3, 4, 0, 5, 2, 4, 1, 0),
     "Cm Ab Eb Fm Cm/Eb Ab Dø G7", "Eb Cm7 Fm Bb Ab Eb Fm G7",
     "Cm Fm Bb Ab Eb Dø G7 Cm", "Fm Eb Ab Bb Cm7 Ab Dø G7"),
)


def phrase_signatures(events, transposition, bars=8, relative=False):
    """Fingerprint paired lines on a sixteenth-note grid, normalizing key."""
    phrases = defaultdict(list)
    for note in events:
        role = ROLE[note.hand]
        if role in {"inner", "upper"}:
            phrase, offset = divmod(note.start, bars*METER)
            phrases[phrase].append((role, round(16*offset/METER), note.pitch-transposition))
    if relative:
        return {tuple(sorted((role, offset, pitch-min(n[2] for n in phrase))
                             for role, offset, pitch in phrase)) for phrase in phrases.values()}
    return {tuple(sorted(phrase)) for phrase in phrases.values()}


def suite():
    score, tempos, chapters, patterns, motifs = [], [], [], [], []
    specifications = [("First Light – approved theme", 0, ())] + [(r[0], r[1], r[2:]) for r in NEW_PIECES]
    for title, key, parameters in specifications:
        if parameters:
            offset, form, shape, *progressions = parameters
            events, tempi, result = focus_score(form, dict(zip("ABCD", progressions, strict=True)),
                                                shape, f"5am/focus/masters/{title}", offset)
        else:
            events, tempi, result = focus_score()
        start = len(tempos)
        shift = start*METER
        transposed = [replace(n, pitch=n.pitch+(key if ROLE[n.hand] != "brush" else 0)) for n in events]
        patterns.append(phrase_signatures(transposed, key))
        motifs.append(phrase_signatures(transposed, key, bars=2, relative=True))
        score.extend(replace(n, start=n.start+shift, end=n.end+shift) for n in transposed)
        tempos.extend(tempi)
        chapters.append({"title": title, "key_shift": key, "first_bar": start, **result})

    comparisons = []
    for (i, left), (j, right) in combinations(enumerate(patterns), 2):
        shared = len(left & right)
        if shared:
            raise ValueError(f"Repeated eight-bar voice pair between movements {i+1} and {j+1}")
        motif_similarity = len(motifs[i] & motifs[j])/len(motifs[i] | motifs[j])
        if motif_similarity > 0.35:
            raise ValueError(f"Too many shared two-bar motifs between movements {i+1} and {j+1}")
        comparisons.append({"movements": [i+1,j+1], "shared_eight_bar_phrases": shared,
                            "two_bar_motif_jaccard_similarity": round(motif_similarity, 4)})
    nominal = sum(mido.bpm2tempo(bpm)*4 for bpm in tempos)
    ratio = (1800-1.8)*1e6/nominal
    cursor = 0.
    by_bar = [0.]
    real_bpms = []
    for bpm in tempos:
        tempo = round(mido.bpm2tempo(bpm)*ratio)
        real_bpms.append(mido.tempo2bpm(tempo))
        cursor += 4*tempo/1e6
        by_bar.append(cursor)
    for chapter in chapters:
        chapter["start_seconds"] = round(by_bar[chapter["first_bar"]], 2)
    return score, tempos, {"movements": chapters, "source_works": [], "similarity": comparisons,
                           "tempo_range_bpm": [round(min(real_bpms), 2), round(max(real_bpms), 2)],
                           "distinct_transposition_normalized_eight_bar_phrases": len(set.union(*patterns)),
                           "instrumentation_B": {role: len(notes) for role, notes in ensemble_roles(score).items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bank", type=Path, required=True)
    args = parser.parse_args()
    key, piano = identify(args.bank)
    if key != "yamaha":
        raise ValueError("Use the approved Yamaha SoundFont")
    args.output.mkdir(parents=True, exist_ok=True)
    result = render_focus(args.output, args.bank, piano, suite(), 1800)
    (args.output/"focus-masters-validation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
