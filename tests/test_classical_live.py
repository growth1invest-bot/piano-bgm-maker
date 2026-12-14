import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from bgm.classical import catalog, program, varied_program
from bgm.classical_live import APPROVED, clearance, eligible, prepare_proof, profile, release_gate
from bgm.classical_score import claims_ledger, events, fingerprint, require_no_claim, score
from bgm.operations import job_to_run, next_slot
from bgm.scheduling import TARGETS, allocation, fits

NOW = datetime(2026, 12, 14, 10, tzinfo=timezone.utc)


def booking(when, **fields):
    return {"stage": "scheduled", "publish_at": when.isoformat(), **fields}


class SharedLimitsTest(TestCase):
    def test_past_and_future_counts_are_shared(self):
        prior = [booking(NOW-timedelta(days=d)) for d in range(1, 6)]
        self.assertFalse(fits(NOW, prior))
        future = [booking(NOW+timedelta(days=d)) for d in range(1, 6)]
        self.assertFalse(fits(NOW, future))
        self.assertTrue(fits(NOW, prior[:4]))
        cumulative = [booking(NOW-timedelta(days=d)) for d in range(7, 27)]
        self.assertFalse(fits(NOW, cumulative))
        self.assertTrue(fits(NOW, cumulative[:19]))
        self.assertTrue(fits(NOW, [{**prior[0], "stage": "paused"}, *prior[1:]]))

    def test_initial_20_slots_allocate_8_8_4(self):
        records = []
        for day in range(20):
            when = next_slot(NOW + timedelta(minutes=day), records)
            key = allocation(records, list(TARGETS), when)
            records.append(booking(when, classical_profile=key))
        self.assertEqual(Counter(row["classical_profile"] for row in records), TARGETS)
        for row in records:
            when = datetime.fromisoformat(row["publish_at"])
            self.assertTrue(fits(when, [r for r in records if r is not row]))

    @patch("bgm.classical.claims_ledger", return_value={"claims": {}})
    def test_programs_vary_against_both_private_proofs(self, ledger):
        approved = []
        for mode in "AB":
            approved.append({"chapters": [{"source_contour": fingerprint(events(score(work)))}
                                          for work, _, _ in program(mode, 30)]})
        for index in range(2):
            future = varied_program("B", 30, f"test-production-{index}", approved)
            self.assertAlmostEqual(sum(seconds for _, seconds, _ in future), 1800)
            self.assertTrue(all(work["id"] in catalog() for work, _, _ in future))
            approved.append({"chapters": [{"source_contour": fingerprint(events(score(work)))}
                                          for work, _, _ in future]})


class ClassicalClearanceTest(TestCase):
    def setUp(self):
        patcher = patch("bgm.classical_live.claims_ledger", return_value={"publication_hold": False})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.state = Mock(data={"jobs": {}, "music_profile": {"style": "jazz"}})
        self.yt = Mock(expected="dedicated")
        self.yt.disclosure_confirmed.return_value = True
        self.yt.video.return_value = {"status": {"privacyStatus": "private"}}
        for index, key in enumerate(APPROVED):
            job = prepare_proof(self.state, key, NOW)
            job.update(stage="verified", quality={"passed": True}, thumbnail_set=True, video_id=f"proof-{index}")

    def test_two_checks_enable_profiles_without_replacing_jazz(self):
        self.assertEqual(eligible(self.state), [])
        with self.assertRaisesRegex(RuntimeError, "Explicit"):
            clearance(self.state, self.yt, NOW)
        with patch.dict(os.environ, {"BGM_CLASSICAL_CHECKS_REVIEWED": "true"}):
            clearance(self.state, self.yt, NOW)
        self.assertEqual(set(eligible(self.state)), set(APPROVED))
        self.assertEqual(self.state.data["music_profile"], {"style": "jazz"})
        job = {"classical_profile": "classical-a", "classical_review": profile("classical-a")}
        release_gate(self.state, self.yt, job)
        self.yt.expected = "another-channel"
        with self.assertRaisesRegex(RuntimeError, "clearance"):
            release_gate(self.state, self.yt, job)

    def test_review_cannot_reuse_a_proof_with_a_quarantined_work(self):
        self.state.data["jobs"]["5am-proof-classical-a-2026-12-14"]["chapters"] = [{"id": "satie-3"}]
        with patch.dict(os.environ, {"BGM_CLASSICAL_CHECKS_REVIEWED": "true"}):
            with self.assertRaisesRegex(ValueError, "Content ID hold"):
                clearance(self.state, self.yt, NOW)
        self.yt.video.assert_not_called()
        self.assertEqual(eligible(self.state), [])

    def test_failed_second_proof_records_no_clearance(self):
        self.yt.disclosure_confirmed.side_effect = [True, False]
        with patch.dict(os.environ, {"BGM_CLASSICAL_CHECKS_REVIEWED": "true"}):
            with self.assertRaisesRegex(RuntimeError, "disclosure"):
                clearance(self.state, self.yt, NOW)
        self.assertEqual(eligible(self.state), [])


class ActiveRightsHoldTest(TestCase):
    def test_reported_scores_are_excluded_at_selection_and_render_gate(self):
        blocked = set(claims_ledger()["claims"])
        self.assertEqual(blocked, {"bach-853", "debussy-clair", "satie-2", "satie-3", "beethoven-13"})
        for mode in "AB":
            for parts in (program(mode, 30), varied_program(mode, 30, "hold-check", [])):
                self.assertFalse({work["id"] for work, _, _ in parts} & blocked)
        with self.assertRaisesRegex(ValueError, "Content ID hold"):
            require_no_claim(["bach-853", "satie-1"])

    def test_hold_overrides_existing_receipts_and_blocks_clearance(self):
        receipts = {key: {"review": profile(key)} for key in APPROVED}
        state = Mock(data={"jobs": {}, "classical_clearance": receipts})
        yt = Mock()
        self.assertEqual(eligible(state), [])
        with patch.dict(os.environ, {"BGM_CLASSICAL_CHECKS_REVIEWED": "true"}):
            with self.assertRaisesRegex(RuntimeError, "Content ID hold"):
                clearance(state, yt, NOW)
        with self.assertRaisesRegex(RuntimeError, "Content ID hold"):
            release_gate(state, yt, {"classical_profile": "classical-b"})
        state.save.assert_not_called()

    def test_pending_classical_does_not_block_same_day_jazz(self):
        identifier = "5am-v2-produce-2026-12-14"
        job = {"identifier": identifier, "classical_profile": "classical-a", "mode": "produce", "stage": "planned"}
        state = Mock(data={"analytics": {}, "jobs": {identifier: job}})
        selected = job_to_run(state, "produce", NOW, {"style": "jazz"})
        self.assertNotIn("classical_profile", selected)
        self.assertNotEqual(selected["identifier"], identifier)
        self.assertIs(state.data["jobs"][identifier], job)
