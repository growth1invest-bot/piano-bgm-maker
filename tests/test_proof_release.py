from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from bgm.operations import release_approved, release_saved_proof
from bgm.proof_release import check_visibility


class ApprovedFirstReleaseTest(TestCase):
    def setUp(self):
        self.job = {"video_id": "abcAbc12345", "stage": "verified", "theme": "focus",
                    "quality": {"passed": True}, "thumbnail_set": True, "playlist_id": "existing"}
        self.state = Mock(data={"jobs": {"proof": self.job}})
        self.yt = Mock(expected="test-channel")
        self.yt.video.return_value = {"status": {"privacyStatus": "private", "uploadStatus": "processed"}}
        self.yt.other_publications.return_value = []
        self.yt.disclosure_confirmed.return_value = True
        self.yt.data.return_value = {"items": [{"id": self.job["video_id"], "contentDetails": {}}]}
        self.now = datetime.now(timezone.utc)

    def test_saved_proof_reuses_the_same_id_and_protects_retries(self):
        slot = self.now + timedelta(days=1)
        with patch("bgm.operations.next_slot", return_value=slot) as next_slot:
            release_saved_proof(self.state, self.yt, self.now, self.job, "owner-record")
        self.yt.schedule.assert_called_once_with(self.job["video_id"], slot, None)
        self.assertEqual(self.job["stage"], "scheduled")
        self.assertEqual(self.job["approved_release"]["publish_at"], slot.isoformat())
        self.yt.video.return_value["status"]["publishAt"] = slot.isoformat()
        release_saved_proof(self.state, self.yt, self.now, self.job, "owner-record")
        self.yt.schedule.assert_called_once()
        self.yt.private_upload.assert_not_called()
        next_slot.assert_called_once()

    def test_published_or_scheduled_proof_requires_the_recorded_transition(self):
        slot = (self.now - timedelta(hours=1)).isoformat()
        self.job.update(stage="scheduled", publish_at=slot, approved_release={
            "video_id": self.job["video_id"], "channel_id": self.yt.expected, "publish_at": slot})
        check_visibility(self.yt, self.job, {"uploadStatus": "processed", "privacyStatus": "public"})
        with self.assertRaisesRegex(RuntimeError, "unexpected visibility"):
            check_visibility(self.yt, self.job, {"uploadStatus": "processed", "privacyStatus": "private",
                                                 "publishAt": self.now.isoformat()})
        self.yt.expected = "another-channel"
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            check_visibility(self.yt, self.job, {"uploadStatus": "processed", "privacyStatus": "public"})

    def test_distribution_block_prevents_schedule(self):
        self.yt.data.return_value["items"][0]["contentDetails"] = {"regionRestriction": {"blocked": ["JP"]}}
        with self.assertRaisesRegex(RuntimeError, "distribution restriction"):
            release_saved_proof(self.state, self.yt, self.now, self.job, "owner-record")
        self.yt.schedule.assert_not_called()

    @patch("bgm.operations.release_audit")
    @patch("bgm.operations.release_saved_proof")
    @patch("bgm.operations.initial_gate")
    @patch("bgm.operations.listening_profile")
    @patch("bgm.operations.original_live.release_gate")
    @patch("bgm.operations.original_live.check_proof", return_value={"video_id": "ygHT_AWXakk"})
    def test_release_uses_exact_amber_id_even_with_a_title_prefix(self, original, rights, profile,
                                                               initial, release, audit):
        self.job.update(mode="verify", video_id="-0qco7nztQ0")
        self.state.data["private_video_id"] = self.job["video_id"]
        self.yt.video.return_value["snippet"] = {"title": "Deep Focus Piano | Amber Quiet Harbour · 30 Min"}
        release_approved(self.state, self.yt, self.now)
        self.assertEqual([call.args[3]["video_id"] for call in release.call_args_list],
                         ["ygHT_AWXakk", "-0qco7nztQ0"])
        self.job["video_id"] = self.state.data["private_video_id"] = "abcdefghijk"
        with self.assertRaisesRegex(RuntimeError, "differs from the reviewed Amber"):
            release_approved(self.state, self.yt, self.now)
        self.assertEqual(release.call_args.args[3]["video_id"], "ygHT_AWXakk")
