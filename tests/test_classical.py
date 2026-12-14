import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import mido

from bgm.classical import check_similarity, metadata, program
from bgm.classical_score import attack, catalog, events, note_signature, perform, score
from bgm.piano import PIANOS


class ClassicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = catalog()

    def test_catalog_rights_and_pinned_midi(self):
        self.assertGreaterEqual(len(self.catalog), 20)
        for work in self.catalog.values():
            with self.subTest(work=work["id"]):
                self.assertTrue(work["edition"])
                self.assertLessEqual(work["first_published"], 1930)
                self.assertGreater(len(events(score(work))), 30)
                self.assertEqual(set(work["references"]), {"history", "typesetting", "catalogue", "midi"})
                self.assertEqual(work["credit_required"], work["license"] == "CC-BY-4.0")
                self.assertIn(work["license_url"], work["credit"])

    def test_source_hash_and_rights_fail_closed(self):
        work = self.catalog["satie-1"]
        with self.assertRaisesRegex(ValueError, "hash verification"):
            score({**work, "sha256": "0" * 64})
        with self.assertRaisesRegex(ValueError, "rights"):
            score({**work, "license": "unknown"})
        with self.assertRaisesRegex(ValueError, "rights"):
            score({**work, "original_rights": {"JP": "only"}})

    @patch("bgm.classical.claims_ledger", return_value={"claims": {}})
    def test_distinct_full_length_programs(self, ledger):
        for minutes in (30, 40, 50):
            ids = {}
            for mode in "AB":
                parts = program(mode, minutes)
                ids[mode] = {work["id"] for work, _, _ in parts}
                self.assertEqual(len(ids[mode]), len(parts))
                self.assertAlmostEqual(sum(seconds for _, seconds, _ in parts), minutes*60)
                self.assertTrue(all(0.94 <= factor <= 1.07 for _, _, factor in parts))
            self.assertLess(len(ids["A"] & ids["B"]) / min(map(len, ids.values())), 0.8)

    def test_ab_preserve_pitches_and_structure_c_preserves_soprano(self):
        midi = score(self.catalog["satie-1"])
        original = events(midi)
        with tempfile.TemporaryDirectory() as folder:
            performed = {}
            for mode in "ABC":
                path = Path(folder) / f"{mode}.mid"
                result = perform(midi, path, mode, source="satie-1")
                self.assertLess(result["max_timing_residual_ms"], 1)
                performed[mode] = events(mido.MidiFile(path))
            for mode in "AB":
                self.assertEqual(note_signature(original), note_signature(performed[mode]))
            self.assertNotEqual(performed["A"], performed["B"])
            self.assertNotEqual(note_signature(original), note_signature(performed["C"]))
            melody = [msg.note for _, _, msg in original if attack(msg) and msg.note >= 69]
            self.assertEqual(melody, [msg.note for _, _, msg in performed["C"] if attack(msg) and msg.note >= 69])
            with self.assertRaisesRegex(ValueError, "specifically"):
                perform(midi, path, "C", source="some-other-piece")

    def test_repeat_and_history_gate(self):
        chapters = [{"source_contour": str(index)} for index in range(6)]
        check_similarity(chapters, [{"chapters": chapters[4:]+[{"source_contour": "different"}]}])
        with self.assertRaisesRegex(ValueError, "overlaps"):
            check_similarity(chapters, [{"chapters": chapters}])
        with self.assertRaisesRegex(ValueError, "Repeated"):
            check_similarity(chapters+chapters[:1], [])

    def test_metadata_review_defaults_and_attribution(self):
        work = self.catalog["schumann-15-4"]
        result = metadata("B", 30, [{**work, "start": 0}], PIANOS["yamaha"], False)
        self.assertTrue(result["containsSyntheticMedia"])
        self.assertFalse(result["publication_eligible"])
        self.assertIn("Ying-Chun Liu", result["description"])
        self.assertIn("CC-BY-4.0", result["description"])
        self.assertIn("Alexander Holm", result["description"])


if __name__ == "__main__":
    unittest.main()
