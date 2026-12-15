from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import mido

from research.genre_followup import BOOST, ROLE, ensemble_roles, focus_score
from research.genre_piano_v2 import Piece, compose, write_midi


class GenreFollowupTest(TestCase):
    def test_pop_preserves_the_approved_swing_and_balance(self):
        with TemporaryDirectory() as work:
            midi, duration, d, _ = compose("pop", [Piece(*row) for row in BOOST], .50,
                                           Path(work), "pop", 1800)
            self.assertEqual(duration, 1800)
            self.assertAlmostEqual(mido.MidiFile(midi).length+1.8, 1800, places=2)
            self.assertEqual(len({p["form"] for p in d["movements"]}), 6)
            self.assertEqual(d["max_melody_attacks_per_bar"], 3)
            self.assertGreater(d["backing_mean_velocity"]-d["lead_mean_velocity"], 8)
            self.assertLess(d["melody_note_share"], .10)

    def test_focus_handoff_and_ensemble_keep_the_same_composition(self):
        notes, tempi, metrics = focus_score()
        mapping = ensemble_roles(notes)
        self.assertEqual(metrics["first_voice_bars"], {"inner": 64, "upper": 64})
        self.assertEqual(sum(map(len, mapping.values())), len(notes))
        self.assertTrue(all(mapping[name] for name in ("piano", "strings", "bass", "brush")))
        self.assertEqual({ROLE[n.hand] for n in mapping["strings"]}, {"inner", "upper"})
        self.assertEqual({ROLE[n.hand] for n in mapping["bass"]}, {"bass"})
        with TemporaryDirectory() as work:
            path = Path(work)
            a, a_tempi = write_midi(path/"a.mid", [n for n in notes if ROLE[n.hand] != "brush"], tempi)
            b, b_tempi = write_midi(path/"b.mid", mapping["piano"], tempi)
            self.assertEqual(a_tempi, b_tempi)
            self.assertEqual(a, b)
            self.assertTrue(180 <= a <= 300)
