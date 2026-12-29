import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageChops
from bgm.art import scene, thumbnail, intent_thumbnail
from unittest.mock import Mock, patch
from bgm import packaging_trial as t
from bgm.analytics import collect, window_reach

def record(i, plan, stage="scheduled"):
    return {"video_id": str(i), "mode": "produce", "classical_profile": "original-classical",
            "stage": stage, "public_confirmed_at": "2026-12-01", "plan": plan,
            "publish_at": "2026-12-01T10:00:00+00:00"}

class TrialTest(unittest.TestCase):
    def test_balanced_title_pilot_and_frozen_thumbnail(self):
        records = []
        for i in range(4):
            plan = t.assign(records, {})
            self.assertEqual(t.thumbnail_label(plan), "Morning Studies")
            records.append(record(i, plan))
        self.assertEqual([r["plan"]["packaging_arm"] for r in records],
                         [t.TITLE_CONTROL,t.TITLE_READING]*2)
        self.assertEqual(t.assign(records, {})["packaging_arm"], t.TITLE_CONTROL)
        self.assertEqual(t.title("id-2026-12-30", True, records[1]["plan"]),
                         "Morning Studies | 30 min · Original Classical Piano")
        self.assertLessEqual(len(t.title("id-2026-12-30", False, records[1]["plan"])),100)
        self.assertIn("読書用", t.title("id-2026-12-30", False, records[1]["plan"]))

    def test_staged_thumbnail_and_missing_data(self):
        records = [record(i, {"packaging_arm": arm, "title_arm": arm})
                   for i,arm in enumerate([t.TITLE_CONTROL,t.TITLE_READING]*3)]
        metrics = {str(i): {"views": 20, "watch_minutes": 120 if i%2 else 50}
                   for i in range(6)}
        self.assertIsNone(t.title_winner(records, {}))
        self.assertEqual(t.title_winner(records, metrics), t.TITLE_READING)
        first = t.assign(records, metrics)
        self.assertEqual(first, {"packaging_arm":t.THUMB_CONTROL,"title_arm":t.TITLE_READING})
        records.append(record(6, first))
        second = t.assign(records, {})
        self.assertEqual(second["title_arm"], t.TITLE_READING)
        self.assertEqual(t.thumbnail_label(second), "READING PIANO")
        self.assertEqual(t.title("x-2026-12-30",False,first),t.title("x-2026-12-30",False,second))

    def test_failed_jobs_and_unknown_metrics(self):
        rejected = record(0, {"packaging_arm":t.TITLE_CONTROL}, "quality_rejected")
        self.assertEqual(t.assign([rejected], {})["packaging_arm"],t.TITLE_CONTROL)
        groups = t.group_metrics([record(1,{"packaging_arm":t.TITLE_CONTROL})], {})
        self.assertIsNone(groups[t.TITLE_CONTROL]["views"])
        self.assertEqual(groups[t.TITLE_CONTROL]["measured"],0)

    def test_seven_and_fourteen_days_are_separate(self):
        r = record(1,{})
        calls=[]
        def query(yt,start,end,metrics,**kwargs):
            if kwargs.get("filters") == "video==1":
                calls.append((start,end))
                return [[10,30,180,0,0]]
            return []
        with patch("bgm.analytics.query",side_effect=query), patch("bgm.analytics.reach",return_value=({},"pending")):
            result=collect(Mock(channel={}),[r],datetime(2026,12,26,tzinfo=timezone.utc),{})
        self.assertEqual(calls,[(date(2026,12,1),date(2026,12,7)),(date(2026,12,1),date(2026,12,14))])
        self.assertEqual(result["first_7_days"]["1"]["views"],10)
        self.assertIsNone(result["first_14_days"]["1"]["ctr"])

    def test_jazz_thumbnail_waits_then_balances_within_each_use_case(self):
        self.assertEqual(t.assign_jazz_thumbnail([],{},"reading"),{})
        rows=[record(i,{"packaging_arm":arm,"title_arm":arm})
              for i,arm in enumerate([t.TITLE_CONTROL,t.TITLE_READING]*3)]
        metrics={str(i):{"views":20,"watch_minutes":100 if i%2 else 30} for i in range(6)}
        first=t.assign_jazz_thumbnail(rows,metrics,"reading")
        self.assertEqual(first["intent_thumbnail_arm"],"intent-control")
        rows.append({"theme":"reading","stage":"scheduled","plan":first})
        self.assertEqual(t.assign_jazz_thumbnail(rows,metrics,"reading")["intent_thumbnail_arm"],"intent-treatment")
        self.assertEqual(t.assign_jazz_thumbnail(rows,metrics,"morning")["intent_thumbnail_arm"],"intent-control")

    def test_four_intent_covers_render(self):
        image=scene("review",0,"water",1)
        with TemporaryDirectory() as tmp:
            baseline=Path(tmp)/"base.jpg"
            thumbnail(image,"Morning Studies",30,baseline)
            for theme in t.INTENT_LABELS:
                out=Path(tmp)/(theme+".jpg")
                intent_thumbnail(image,theme,30,out)
                with Image.open(out) as cover, Image.open(baseline) as control:
                    self.assertEqual(cover.size,(1280,720))
                    self.assertLess(out.stat().st_size,2_000_000)
                    self.assertIsNotNone(ImageChops.difference(cover,control).getbbox())

    def test_reach_no_fabricated_zeros(self):
        start=date(2026,12,1)
        self.assertIsNone(window_reach({},start,2)["ctr"])
        data={"20261201":{"impressions":100,"ctr":0.1},"2026-12-02":{"impressions":300,"ctr":0.2}}
        self.assertAlmostEqual(window_reach(data,start,2)["ctr"],0.175)

if __name__ == "__main__":
    unittest.main()
