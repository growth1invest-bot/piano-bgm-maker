from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import mido

from research.genre_piano_v2 import (
    BOOST_VARIANTS, FOCUS, GROOVE, POP_A, POP_B, POP_RETURN, Piece, compose, suite_pieces,
)


class GenreV2ScoreTest(TestCase):
    def test_pop_candidates_keep_the_reply_subordinate(self):
        with TemporaryDirectory() as tmp:
            for slug, bpm, pulse in BOOST_VARIANTS:
                with self.subTest(slug=slug):
                    piece = Piece("Morning Boost Ver.2", 2, bpm, POP_A, POP_B, POP_RETURN, "AABC", ())
                    _, duration, metrics, _ = compose("pop", (piece,), pulse, Path(tmp), slug)
                    self.assertTrue(60 <= duration <= 80)
                    self.assertLess(metrics["melody_note_share"], 0.10)
                    self.assertLessEqual(metrics["max_melody_attacks_per_bar"], 3)
                    self.assertGreater(metrics["backing_mean_velocity"] - metrics["lead_mean_velocity"], 8)

    def test_suites_are_thirty_minutes_with_six_distinct_pieces(self):
        with TemporaryDirectory() as tmp:
            for style, specs, limits in (("focus", FOCUS, (130, 150)), ("groove", GROOVE, (110, 135))):
                with self.subTest(style=style):
                    path, seconds, metrics, _ = compose(
                        style, suite_pieces(style, specs), 0, Path(tmp), style, 1800)
                    self.assertEqual(seconds, 1800)
                    self.assertAlmostEqual(mido.MidiFile(path).length+1.8, seconds, places=2)
                    movements = metrics["movements"]
                    self.assertEqual(len(movements), 6)
                    self.assertEqual(len({row["form"] for row in movements}), 6)
                    self.assertEqual(len({row["key_shift_semitones"] for row in movements}), 6)
                    self.assertGreater(metrics["eight_bar_phrases"], 70)
                    self.assertGreaterEqual(metrics["bpm_range"][0], limits[0])
                    self.assertLessEqual(metrics["bpm_range"][1], limits[1])
