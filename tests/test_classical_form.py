import tempfile
import unittest
from pathlib import Path

from bgm.classical_form import HARMONY, form, write_score
from bgm.classical_form_review import MODES, audited_fragments, contour, fragments


class ClassicalFormTest(unittest.TestCase):
    def test_suite_has_functional_cadences_and_distinct_melodies(self):
        reference = audited_fragments()
        self.assertGreater(len(reference), 1000)
        self.assertEqual(sum(row[-1] for row in MODES["suite"]), 1800)
        shapes = set()
        with tempfile.TemporaryDirectory() as folder:
            for index, (key, theme, texture, seconds) in enumerate(MODES["suite"]):
                with self.subTest(movement=index + 1):
                    bars = form(theme)
                    self.assertEqual(len(bars), 48)
                    self.assertEqual([bars[i].section for i in (0, 16, 32)], ["A", "B", "A'"])
                    self.assertEqual([bars[i].chord for i in (7, 14, 15, 17, 18, 46, 47)],
                                     ["V", "V7", "I", "V/vi", "vi", "V7", "I"])
                    for bar in bars:
                        self.assertTrue(all(p % 12 in HARMONY[bar.chord][1] for p in bar.lead if p is not None))
                    plan = write_score(Path(folder)/"movement.mid", theme, key, texture, seconds, index)
                    lead = plan["upper_voice"]
                    self.assertEqual((lead[-1]-key) % 12, 0)
                    self.assertLessEqual(plan["max_inner_voice_leap"], 5)
                    self.assertFalse(fragments(lead) & reference)
                    self.assertNotIn(contour(lead), shapes)
                    shapes.add(contour(lead))

    def test_altered_return_preserves_opening_theme(self):
        bars = form((2, 1, 0))
        self.assertEqual([bar.lead for bar in bars[:8]], [bar.lead for bar in bars[32:40]])
        self.assertNotEqual([bar.lead for bar in bars[:8]], [bar.lead for bar in bars[16:24]])
        with tempfile.TemporaryDirectory() as folder:
            composition = write_score(Path(folder)/"piece.mid", (2, 1, 0), 0, "song", 104, "review")
        lead = dict(zip(composition["upper_voice_onsets"], composition["upper_voice"], strict=True))
        self.assertEqual(lead[0], lead[32*3*480])
        self.assertNotEqual({t % (3*480) for t in lead if 3*480 <= t < 6*480},
                            {t % (3*480) for t in lead if 33*3*480 <= t < 34*480})
