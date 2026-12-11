import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import mido

from bgm.music import STYLES, compose
from bgm.operations import job_to_run, listening_profile, repair_legacy_disclosure
from bgm.state import push_checkpoint
from bgm.youtube import YouTube
from test_bgm import BGM, EXCLUDED, VIDEO, channel, response, video


def no_disclosure(privacy="private"):
    result = video(privacy)
    del result["status"]["containsSyntheticMedia"]
    return result


class DisclosureTest(TestCase):
    def test_missing_read_requires_explicit_write_echo_for_existing_video(self):
        private_read = no_disclosure()
        private_read["status"].update({"license": "creativeCommon", "embeddable": True,
                                      "publicStatsViewable": True})
        session = Mock()
        session.request.side_effect = [channel(), response(200, {"items": [private_read]}),
                                       response(200, video()), response(200, {"items": [private_read]})]
        yt = YouTube(session, BGM, EXCLUDED)
        receipt = yt.ensure_disclosure(VIDEO)
        self.assertEqual(receipt, {"video_id": VIDEO, "confirmed_by": "videos.update"})
        requests = session.request.call_args_list
        self.assertEqual([r.args[0] for r in requests], ["GET", "GET", "PUT", "GET"])
        status = requests[2].kwargs["json"]["status"]
        self.assertIs(status["containsSyntheticMedia"], True)
        self.assertEqual(status["privacyStatus"], "private")
        self.assertEqual(status["license"], "creativeCommon")
        self.assertNotIn("publishAt", status)

    def test_false_or_missing_echo_is_never_success(self):
        for false in (None, False):
            with self.subTest(false=false):
                read = no_disclosure()
                reply = no_disclosure()
                if false is not None:
                    read["status"]["containsSyntheticMedia"] = false
                    reply["status"]["containsSyntheticMedia"] = false
                session = Mock()
                session.request.side_effect = [channel(), response(200, {"items": [read]}),
                                               response(200, reply)]
                yt = YouTube(session, BGM, EXCLUDED)
                with self.assertRaisesRegex(RuntimeError, "did not confirm"):
                    yt.ensure_disclosure(VIDEO, {"video_id": VIDEO, "confirmed_by": "videos.update"} if false is False else None)
                self.assertEqual(session.request.call_count, 3)

    def test_explicit_true_needs_no_write_and_false_read_overrides_receipt(self):
        receipt = {"video_id": VIDEO, "confirmed_by": "videos.update"}
        self.assertFalse(YouTube.disclosure_confirmed({"containsSyntheticMedia": False}, VIDEO, receipt))
        session = Mock()
        session.request.side_effect = [channel(), response(200, {"items": [video()]})]
        yt = YouTube(session, BGM, EXCLUDED)
        yt.ensure_disclosure(VIDEO)
        self.assertEqual(session.request.call_count, 2)

    def test_public_legacy_video_is_never_written(self):
        job = {"mode": "verify", "video_id": VIDEO, "stage": "planned"}
        state = Mock(data={"jobs": {"first": job}})
        session = Mock()
        session.request.side_effect = [channel(), response(200, {"items": [no_disclosure("public")]})]
        yt = YouTube(session, BGM, EXCLUDED)
        with self.assertRaisesRegex(RuntimeError, "private upload"):
            repair_legacy_disclosure(state, yt)
        self.assertEqual(session.request.call_count, 2)
        state.save.assert_not_called()

    def test_legacy_repair_holds_existing_video_and_never_reuploads(self):
        job = {"mode": "verify", "video_id": VIDEO, "stage": "planned"}
        state = Mock(data={"jobs": {"first": job}})
        session = Mock()
        item = response(200, {"items": [no_disclosure()]})
        session.request.side_effect = [channel(), item, item, response(200, video()), item]
        yt = YouTube(session, BGM, EXCLUDED)
        repair_legacy_disclosure(state, yt)
        self.assertEqual(job["video_id"], VIDEO)
        self.assertEqual(job["stage"], "quality_rejected")
        self.assertEqual([r.args[0] for r in session.request.call_args_list], ["GET", "GET", "GET", "PUT", "GET"])
        state.save.assert_called_once()


class StateRetryTest(TestCase):
    REF = "refs/heads/bgm-operations-state"
    PREVIOUS = "previous"
    NEXT = "checkpoint"
    PUSH = ["push", "--force-with-lease=refs/heads/bgm-operations-state:previous", "origin", "checkpoint:ref"]

    def result(self, code=0, out="", err=""):
        return subprocess.CompletedProcess([], code, stdout=out, stderr=err)

    def test_transient_error_retries_exact_same_leased_commit(self):
        runner = Mock(side_effect=[self.result(1, err="Internal Server Error"),
                                   self.result(out=f"{self.PREVIOUS}\t{self.REF}\n"), self.result()])
        with patch("bgm.state.time.sleep"):
            push_checkpoint(self.PUSH, self.REF, self.PREVIOUS, self.NEXT, runner)
        self.assertEqual(runner.call_args_list[0], runner.call_args_list[-1])

    def test_already_accepted_commit_is_not_pushed_again(self):
        runner = Mock(side_effect=[self.result(1, err="connection reset"),
                                   self.result(out=f"{self.NEXT}\t{self.REF}\n")])
        push_checkpoint(self.PUSH, self.REF, self.PREVIOUS, self.NEXT, runner)
        self.assertEqual(runner.call_count, 2)

    def test_changed_remote_owner_is_never_overwritten(self):
        runner = Mock(side_effect=[self.result(1, err="Internal Server Error"),
                                   self.result(out=f"other\t{self.REF}\n")])
        with self.assertRaisesRegex(RuntimeError, "Refusing to overwrite"):
            push_checkpoint(self.PUSH, self.REF, self.PREVIOUS, self.NEXT, runner)
        self.assertEqual(runner.call_count, 2)


class QualityTest(TestCase):
    def test_thirty_minute_scores_have_multiple_phrases_and_no_active_notes_at_end(self):
        with TemporaryDirectory() as d:
            for style in STYLES:
                with self.subTest(style=style):
                    path = Path(d)/f"{style}.mid"
                    score = compose(path, "quality-assurance", "focus", 0, 1800, style=style)
                    self.assertAlmostEqual(mido.MidiFile(path).length, 1800, delta=0.01)
                    self.assertGreaterEqual(score["quality"]["phrase_patterns"], 3)
                    self.assertLessEqual(score["quality"]["max_melody_leap"], 5)
                    if style != "lyrical":
                        self.assertEqual(score["quality"]["melody_attacks"], 0)
                    active = set()
                    for event in mido.MidiFile(path).tracks[0]:
                        if event.type == "note_on":
                            self.assertNotIn(event.note, active)
                            active.add(event.note)
                        if event.type == "note_off":
                            active.remove(event.note)
                    self.assertFalse(active)

    def test_no_listening_approval_and_uncertain_legacy_upload_fail_closed(self):
        state = Mock(data={"jobs": {"legacy": {"mode": "verify", "stage": "planned",
                                              "upload_url": "https://example.invalid"}}})
        with patch.dict("os.environ", {}, clear=True), self.assertRaisesRegex(RuntimeError, "30-minute"):
            listening_profile(state)
        with self.assertRaisesRegex(RuntimeError, "unconfirmed earlier upload"):
            job_to_run(state, "verify", datetime.now(timezone.utc), {"version": 2})
        state.save.assert_not_called()
