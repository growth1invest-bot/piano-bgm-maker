import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import mido
import requests
from cryptography.fernet import Fernet

from bgm.analytics import collect
from bgm.editorial import choose_duration, plan
from bgm.media import check_similarity
from bgm.music import compose
from bgm.operations import initial_gate, job_to_run, next_slot, reconcile_publications, reserve
from bgm.state import State
from bgm.youtube import YouTube

BGM = "UC"+"a"*22
EXCLUDED = "UC"+"b"*22
VIDEO = "EXampleid_1"
NOW = datetime(2026, 12, 10, 6, 17, tzinfo=timezone.utc)
SESSION = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=test"


def response(code, body=None, headers=None):
    result = requests.Response()
    result.status_code = code
    result._content = json.dumps(body or {}).encode()
    result.headers.update(headers or {})
    return result


def channel(channel_id=BGM):
    return response(200, {"items": [{"id": channel_id}]})


def video(privacy="private", publish=None):
    status = {"privacyStatus": privacy, "uploadStatus": "processed", "containsSyntheticMedia": True}
    if publish:
        status["publishAt"] = publish
    return {"id": VIDEO, "snippet": {"channelId": BGM}, "status": status,
            "processingDetails": {"processingStatus": "succeeded"}}


class MusicTest(unittest.TestCase):
    def test_determinism_and_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, c = (Path(directory)/f"{name}.mid" for name in "abc")
            first = compose(a, "first", "reading", 2, 450)
            same = compose(b, "first", "reading", 2, 450)
            other = compose(c, "second", "reading", 2, 450)
            self.assertEqual(first, same)
            self.assertNotEqual(first["score_sha256"], other["score_sha256"])
            self.assertGreater(len(first["fingerprint"]), 50)
            self.assertAlmostEqual(mido.MidiFile(a).length, 450, delta=0.01)

    def test_duplicate_score_and_visual_gate(self):
        score = {"notes": 20, "score_sha256": "aaa", "pixels": "p1", "visual": "ffff",
                 "fingerprint": list("abcdefghi")}
        with self.assertRaisesRegex(ValueError, "composition"):
            check_similarity([score, score], [])
        other = {**score, "score_sha256": "bbb", "fingerprint": list("jklmnopqr")}
        with self.assertRaisesRegex(ValueError, "scene"):
            check_similarity([score, other], [])
        with self.assertRaisesRegex(ValueError, "Opening"):
            check_similarity([score], [{"chapters": [{**other, "pixels": "p2"}]}])

    def test_bilingual_metadata_and_120_minute_chapters(self):
        result = plan("title-seed", "reading", 120)
        self.assertIn("読書", result["title"])
        self.assertLessEqual(len(result["title"]), 100)
        self.assertEqual(result["chapters"][0]["start"], 0)
        self.assertEqual(result["chapters"][-1]["end"], 7200)
        self.assertIn("1:", result["description"])
        self.assertNotEqual(plan("title-seed", "reading", 120, [result["title"]])["title"], result["title"])


class UploadTest(unittest.TestCase):
    def test_wrong_channel_and_excluded_id_stop_before_any_mutation(self):
        session = Mock()
        session.request.return_value = channel(EXCLUDED)
        with self.assertRaisesRegex(ValueError, "exactly match"):
            YouTube(session, BGM, EXCLUDED)
        self.assertEqual([r.args[0] for r in session.request.call_args_list], ["GET"])
        with self.assertRaisesRegex(ValueError, "distinct"):
            YouTube(session, BGM, BGM)
        self.assertEqual(session.request.call_count, 1)

    def test_checkpoint_precedes_media_and_insert_is_private_disclosed(self):
        session = Mock()
        session.request.side_effect = [channel(), response(200, headers={"Location": SESSION}),
                                       response(200, {"id": VIDEO}), response(200, {"items": [video()]}),
                                       response(200, {"items": [video()]})]
        yt = YouTube(session, BGM, EXCLUDED)
        uploads = []
        job = {"plan": {"identifier": "id"}}
        manifest = {"title": "Test", "description": "Production ID: id", "tags": [], "video_sha256": "hash"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"video.mp4"
            path.write_bytes(b"test")
            yt.private_upload(job, manifest, path, lambda: uploads.append((session.request.call_count, job.copy())))
        self.assertEqual(uploads[0][0], 2)
        self.assertEqual(uploads[0][1]["upload_url"], SESSION)
        self.assertEqual(job["video_id"], VIDEO)
        self.assertNotIn("upload_url", job)
        body = session.request.call_args_list[1].kwargs["json"]["status"]
        self.assertEqual(body["privacyStatus"], "private")
        self.assertIs(body["containsSyntheticMedia"], True)
        self.assertNotIn("publishAt", body)

    def test_retry_recovers_server_commit_without_second_upload(self):
        session = Mock()
        session.request.side_effect = [channel(), response(200, {"id": VIDEO}),
                                       response(200, {"items": [video()]}),
                                       response(200, {"items": [video()]})]
        yt = YouTube(session, BGM, EXCLUDED)
        job = {"upload_url": SESSION, "upload_bytes": 100, "upload_sha256": "original"}
        yt.private_upload(job, {"video_sha256": "different"}, Path("missing"), Mock())
        self.assertEqual(job["video_id"], VIDEO)
        self.assertEqual([call.args[0] for call in session.request.call_args_list], ["GET", "PUT", "GET", "GET"])

    def test_ambiguous_expired_session_does_not_insert_again(self):
        session = Mock()
        session.request.side_effect = [channel(), response(404)]
        yt = YouTube(session, BGM, EXCLUDED)
        with patch.object(yt, "find_upload", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "uncertain"):
                yt.private_upload({"upload_url": SESSION, "upload_bytes": 8, "plan": {"identifier": "id"}},
                                  {}, Path("unused"), Mock())
        self.assertEqual([call.args[0] for call in session.request.call_args_list], ["GET", "PUT"])

    def test_schedule_is_confirmed_and_repeat_is_read_only(self):
        session = Mock()
        action_date = "2099-04-14T10:00:00+00:00"
        scheduled = video(publish=action_date)
        session.request.side_effect = [channel(), response(200, {"items": [video()]}),
                                       response(200, scheduled), response(200, {"items": [scheduled]})]
        yt = YouTube(session, BGM, EXCLUDED)
        date = datetime.fromisoformat(action_date)
        yt.schedule(VIDEO, date)
        yt.schedule(VIDEO, date)
        self.assertEqual([call.args[0] for call in session.request.call_args_list], ["GET", "GET", "PUT", "GET"])
        self.assertIs(session.request.call_args_list[2].kwargs["json"]["status"]["containsSyntheticMedia"], True)


class OperationsTest(unittest.TestCase):
    def test_state_roundtrip_budget_cap_and_day_deduplication(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Fernet.generate_key().decode()
            path = Path(directory)/"state.enc"
            state = State(path, key)
            job = job_to_run(state, "produce", NOW)
            self.assertIs(job_to_run(state, "produce", NOW), job)
            job.update(stage="scheduled", publish_at=next_slot(NOW, []).isoformat())
            cap = 24*60//45
            for run in range(cap):
                self.assertTrue(reserve(state, NOW, str(run)))
            self.assertFalse(reserve(state, NOW, "overflow"))
            self.assertTrue(reserve(state, NOW, "0"))
            self.assertNotIn(b"production_reservations", path.read_bytes())
            self.assertIsNone(job_to_run(State(path, key), "produce", NOW))
            self.assertEqual(next_slot(NOW, [job]).day, 11)

    def test_publication_requires_explicit_one_time_verification_id(self):
        state = Mock(data={"private_video_id": VIDEO})
        yt = Mock()
        yt.video.return_value = video()
        with patch.dict("os.environ", {"BGM_PRIVATE_VERIFIED_ID": "wrong"}):
            with self.assertRaisesRegex(RuntimeError, "not been verified"):
                initial_gate(state, yt)
        yt.video.assert_not_called()
        with patch.dict("os.environ", {"BGM_PRIVATE_VERIFIED_ID": VIDEO}):
            initial_gate(state, yt)
        yt.video.assert_called_once_with(VIDEO)

    def test_remote_checkpoint_bootstrap_and_stale_writer(self):
        def git(directory, *args):
            return subprocess.run(["git", *args], cwd=directory, check=True,
                                  capture_output=True, text=True).stdout.strip()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            remote = root/"remote"
            source = root/"source"
            source.mkdir()
            git(root, "init", "--bare", str(remote))
            git(source, "init")
            git(source, "config", "user.name", "Unit Test")
            git(source, "config", "user.email", "test@example.com")
            git(source, "remote", "add", "origin", str(remote))
            (source/"code.txt").write_text("source files")
            git(source, "add", "code.txt")
            git(source, "commit", "-m", "source")
            work, stale = root/"state-worktree", root/"stale-worktree"
            git(source, "worktree", "add", "--detach", str(work), "HEAD")
            git(source, "worktree", "add", "--detach", str(stale), "HEAD")
            for copy in (work, stale):
                git(copy, "read-tree", "--empty")
            key = Fernet.generate_key().decode()
            state = State(work/"state.enc", key, remote=True)
            state.save()
            old = git(remote, "rev-parse", "bgm-operations-state")
            state.data["private_video_id"] = VIDEO
            state.save()
            new = git(remote, "rev-parse", "bgm-operations-state")
            self.assertNotEqual(old, new)
            self.assertEqual(git(remote, "ls-tree", "--name-only", new), "state.enc")
            self.assertEqual(git(remote, "rev-list", "--count", new), "1")
            with patch("bgm.state.subprocess.run", wraps=subprocess.run) as command:
                with self.assertRaises(subprocess.CalledProcessError):
                    State(stale/"state.enc", key, remote=True).save()
                self.assertIn("--force-with-lease=refs/heads/bgm-operations-state:",
                              command.call_args.args[0])
            self.assertEqual(git(remote, "rev-parse", "bgm-operations-state"), new)

    def test_duration_uses_comparable_watch_minutes_with_exploration(self):
        records = [{"theme": "focus", "plan": {"minutes": minutes}, "video_id": f"{minutes}-{i}"}
                   for minutes in (30, 40, 50) for i in range(3)]
        rows = {row["video_id"]: {"views": 100, "watch_minutes": 200 if row["plan"]["minutes"] == 40 else 100}
                for row in records}
        self.assertEqual(choose_duration(records[:-1], rows, "focus"), 50)
        self.assertEqual(choose_duration(records, rows, "focus"), 40)
        self.assertEqual(choose_duration([], {}, "focus"), 30)

    def test_delayed_platform_publication_is_recorded_and_stops_new_production(self):
        job = {"video_id": VIDEO, "stage": "scheduled", "publish_at": "2026-12-09T10:00:00+00:00"}
        state = Mock(data={"jobs": {"id": job}})
        yt = Mock()
        yt.video.return_value = video()
        with self.assertRaisesRegex(RuntimeError, "did not become public"):
            reconcile_publications(state, yt, NOW)
        self.assertEqual(job["last_visibility_check"]["privacy"], "private")
        self.assertNotIn("public_confirmed_at", job)
        yt.video.return_value = video(privacy="public")
        reconcile_publications(state, yt, NOW)
        self.assertEqual(job["public_confirmed_at"], NOW.isoformat())
        self.assertEqual(state.save.call_count, 2)

    def test_missing_analytics_are_not_zero(self):
        yt = Mock(channel={})
        with patch("bgm.analytics.query", return_value=[]), patch("bgm.analytics.reach", return_value=({}, "pending")):
            result = collect(yt, [], NOW, {})
        self.assertIsNone(result["channel"])
        self.assertIsNone(result["returning_viewers"])
        self.assertIsNone(result["qualified_public_watch_hours"])
        self.assertIsNone(result["subscriber_count"])
        self.assertEqual(result["daily_reach"], {})


if __name__ == "__main__":
    unittest.main()
