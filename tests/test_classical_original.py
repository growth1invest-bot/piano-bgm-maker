import tempfile
import unittest
from pathlib import Path

import mido

from bgm.classical_original import compose


class OriginalCompositionTest(unittest.TestCase):
    def test_deterministic_midi_distinct_styles_and_seeds(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"original.mid"
            period = compose(path, "period", "dawn")
            repeat = compose(path, "period", "dawn")
            other = compose(path, "period", "different")
            jazz = compose(path, "chamber-jazz", "dawn")
            self.assertEqual(period, repeat)
            self.assertNotEqual(period["midi_sha256"], other["midi_sha256"])
            self.assertNotEqual(period["harmony_functions"], jazz["harmony_functions"])
            self.assertEqual(period["meter"], 3)
            self.assertEqual(jazz["meter"], 4)
            self.assertEqual(period["harmony_functions"][-1], 0)

    def test_suite_movement_length_and_cadence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"movement.mid"
            score = compose(path, "period", "movement", 40, 1800/16)
            self.assertAlmostEqual(score["duration_seconds"], 1800/16, places=4)
            self.assertAlmostEqual(mido.MidiFile(path).length, score["duration_seconds"] - 0.7, places=4)
            self.assertEqual(score["harmony_functions"][-2:], [4, 0])
            with self.assertRaisesRegex(ValueError, "tempo range"):
                compose(path, "period", "movement", 40, 10)

    def test_suite_uses_unique_original_movements(self):
        from unittest.mock import patch

        from bgm.classical_original import render
        from bgm.piano import PIANOS

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("bgm.classical_original.identify", return_value=("yamaha", PIANOS["yamaha"])),
            patch("bgm.classical_original.render_performance", side_effect=lambda bank, work, *args: (work/"stub.wav", {})),
            patch("bgm.classical_original.ffmpeg"),
            patch("bgm.classical_original.inspect_audio", return_value={}),
        ):
            result = render(Path(folder)/"review", Path("bank.sf2"), "period", "quiet-movements", suite=True)
        self.assertEqual(result["source_works"], [])
        self.assertFalse(result["publication_eligible"])
        movements = result["movements"]
        shapes = {tuple(b-a for a, b in zip(m["soprano"], m["soprano"][1:])) for m in movements}
        self.assertEqual(len(shapes), len(movements))
        self.assertEqual(len(movements), 16)
        self.assertAlmostEqual(sum(m["duration_seconds"] for m in movements), 1800, delta=0.002)
