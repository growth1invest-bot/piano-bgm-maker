import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import mido

from bgm.piano import digest
from research.focus_masters import suite
from research.genre_followup import ROLE, ensemble_roles, focus_score
from research.genre_piano_v2 import write_midi


class FocusMastersTest(TestCase):
    def test_suite_keeps_the_exact_approved_theme_score_and_varies_seven_pieces(self):
        notes, tempos, data = suite()
        original, old_tempos, _ = focus_score()
        self.assertEqual(notes[:len(original)], original)
        self.assertEqual(tempos[:len(old_tempos)], old_tempos)
        self.assertEqual(len(data["movements"]), 8)
        self.assertTrue(all(row["shared_eight_bar_phrases"] == 0 for row in data["similarity"]))
        self.assertLessEqual(max(row["two_bar_motif_jaccard_similarity"] for row in data["similarity"]), 0.35)
        self.assertGreater(data["distinct_transposition_normalized_eight_bar_phrases"], 80)
        self.assertGreaterEqual(min(data["tempo_range_bpm"]), 130)
        self.assertLessEqual(max(data["tempo_range_bpm"]), 150)

    def test_matching_tempos_and_approved_preview_midi(self):
        notes, tempos, _ = focus_score()
        baseline = json.loads(Path("research/genre-followup-validation.json").read_text())["focus"]
        with TemporaryDirectory() as tmp:
            a, b = (Path(tmp)/f"{role}.mid" for role in ("a", "b"))
            a_notes = [n for n in notes if ROLE[n.hand] != "brush"]
            b_notes = ensemble_roles(notes)["piano"]
            write_midi(a, a_notes, tempos)
            write_midi(b, b_notes, tempos)
            self.assertEqual(digest(a), baseline["A"]["midi_sha256"])
            self.assertEqual(digest(b), baseline["B"]["piano_midi_sha256"])

            notes, tempos, _ = suite()
            _, a_tempos = write_midi(a, [n for n in notes if ROLE[n.hand] != "brush"], tempos, 1800)
            _, b_tempos = write_midi(b, ensemble_roles(notes)["piano"], tempos, 1800)
            self.assertEqual(a_tempos, b_tempos)
            self.assertAlmostEqual(mido.MidiFile(a).length+1.8, 1800, places=2)
            self.assertAlmostEqual(mido.MidiFile(b).length+1.8, 1800, places=2)
