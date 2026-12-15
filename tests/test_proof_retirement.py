from copy import deepcopy
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

from bgm.proof_retirement import PROTECTED, TARGETS, archived, retire


class PrivateProofRetirementTest(TestCase):
    def setUp(self):
        videos = self.videos = {}
        jobs = self.jobs = {}
        for video_id, (title, mode, key) in TARGETS.items():
            jobs[video_id] = {"video_id": video_id, "mode": mode, "classical_profile": key,
                              "stage": "verified", "quality": {"passed": True}, "license": {"credit": "evidence"}}
            videos[video_id] = {"snippet": {"title": title},
                                "status": {"privacyStatus": "private", "uploadStatus": "processed"}}
        for video_id, title in PROTECTED.items():
            videos[video_id] = {"snippet": {"title": title}, "status": {
                "privacyStatus": "private", "uploadStatus": "processed", "publishAt": "2026-12-17T10:00:00Z"}}
        rose_id = "RoSeVideo01"
        jobs[rose_id] = {"video_id": rose_id, "mode": "produce", "plan": {"title": "Rose Stone Path"}}
        videos[rose_id] = {"snippet": {"title": "Rose Stone Path"}, "status": {
            "privacyStatus": "public", "uploadStatus": "processed"}}
        self.state = Mock(data={"jobs": jobs, "channel_identity": {"profile": "5am-studio", "channel_id": "ch"},
                                "private_video_id": "-0qco7nztQ0",
                                "private_proof_approval": {"video_id": "-0qco7nztQ0"},
                                "original_classical_clearance": {"video_id": "ygHT_AWXakk"}})
        self.saved = []
        self.state.save.side_effect = lambda: self.saved.append(deepcopy(self.state.data))
        self.yt = Mock(expected="ch")
        self.yt.video.side_effect = videos.__getitem__
        self.yt.video_or_none.side_effect = videos.get
        self.yt.delete_private_proof.side_effect = self.delete

    def delete(self, video_id, title):
        self.assertEqual(title, self.videos[video_id]["snippet"]["title"])
        self.assertTrue(all(self.saved[0]["jobs"][key].get("retirement") for key in TARGETS))
        self.assertTrue(self.saved[0]["retired_proof_evidence"]["claims_ledger"]["publication_hold"])
        del self.videos[video_id]

    def run_retirement(self, confirmed=True):
        retire(self.state, self.yt, datetime.now(timezone.utc), Mock(), confirmed=confirmed)

    def test_read_only_checks_all_six_and_archive_survives_deletion(self):
        self.run_retirement(confirmed=False)
        self.state.save.assert_not_called()
        self.yt.delete_private_proof.assert_not_called()
        self.run_retirement()
        self.assertEqual(self.yt.delete_private_proof.call_count, 3)
        self.assertEqual(set(self.videos), {*PROTECTED, "RoSeVideo01"})
        for video_id in TARGETS:
            job = self.jobs[video_id]
            self.assertTrue(archived(job, self.yt))
            self.assertEqual(job["quality"], {"passed": True})
            self.assertEqual(job["license"], {"credit": "evidence"})
        self.run_retirement()
        self.assertEqual(self.yt.delete_private_proof.call_count, 3)

    def test_rejects_a_scheduled_target_before_writing(self):
        self.videos["MBpvFMD0eC8"]["status"]["publishAt"] = "2026-12-17T10:00:00Z"
        with self.assertRaisesRegex(RuntimeError, "unscheduled private"):
            self.run_retirement()
        self.state.save.assert_not_called()
        self.yt.delete_private_proof.assert_not_called()

    def test_checkpoint_failure_prevents_any_deletion(self):
        self.state.save.side_effect = RuntimeError("Checkpoint failed")
        with self.assertRaisesRegex(RuntimeError, "Checkpoint failed"):
            self.run_retirement()
        self.yt.delete_private_proof.assert_not_called()

    def test_reconcile_after_deletion_when_reply_is_lost(self):
        def lost_reply(video_id, title):
            self.delete(video_id, title)
            raise RuntimeError("Lost response")

        self.yt.delete_private_proof.side_effect = lost_reply
        with self.assertRaisesRegex(RuntimeError, "Lost response"):
            self.run_retirement()
        self.yt.delete_private_proof.side_effect = self.delete
        self.run_retirement()
        self.assertEqual(self.yt.delete_private_proof.call_count, 3)
        self.assertTrue(all(archived(self.jobs[key], self.yt) for key in TARGETS))
