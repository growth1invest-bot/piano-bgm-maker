import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography.fernet import Fernet

from bgm.operations import approve_proof, initial_gate, main, proof_links
from bgm.profile import PROFILES, ChannelProfile
from bgm.state import State
from bgm.youtube import BGM_SCOPES, YouTube
from test_bgm import BGM, EXCLUDED, NOW, VIDEO, channel, response, video

PROFILE = PROFILES["5am-studio"]
ENV = {"BGM_PROFILE": PROFILE.slug, "BGM_EXCLUDED_CHANNEL_ID": EXCLUDED,
       "BGM_OAUTH_CLIENT_ID": "test-client", "BGM_OAUTH_CLIENT_SECRET": "not-a-real-client-secret-123",
       "BGM_OAUTH_REFRESH_TOKEN": "fake-refresh-token"}
ACCESS = "fake-access-token"


class WebOAuthTest(unittest.TestCase):
    def mock_session(self, *replies, scopes=BGM_SCOPES):
        session = Mock(headers={})
        session.request.side_effect = [
            response(200, {"access_token": ACCESS, "scope": " ".join(scopes)}), *replies,
        ]
        return session

    def test_browser_credentials_are_posted_and_channel_ids_are_compared(self):
        session = self.mock_session(channel(), channel())
        with patch.dict(os.environ, ENV, clear=True), patch("bgm.youtube.requests.Session", return_value=session):
            yt = YouTube.from_env(handle=PROFILE.handle)
        token, resolve, identity = session.request.call_args_list
        self.assertEqual(token.args, ("POST", "https://oauth2.googleapis.com/token"))
        self.assertNotIn("params", token.kwargs)
        self.assertEqual(token.kwargs["data"]["refresh_token"], ENV["BGM_OAUTH_REFRESH_TOKEN"])
        self.assertEqual(resolve.kwargs["params"]["forHandle"], "5amstudio_music")
        self.assertEqual(identity.kwargs["params"]["mine"], "true")
        self.assertEqual(session.headers["Authorization"], "Bearer "+ACCESS)
        self.assertEqual(yt.expected, BGM)

    def test_wrong_oauth_account_or_excluded_handle_cannot_modify_youtube(self):
        for resolved, owner, calls in ((BGM, EXCLUDED, 3), (EXCLUDED, EXCLUDED, 2)):
            session = self.mock_session(channel(resolved), channel(owner))
            with (patch.dict(os.environ, ENV, clear=True),
                  patch("bgm.youtube.requests.Session", return_value=session), self.assertRaises(ValueError)):
                YouTube.from_env(handle=PROFILE.handle)
            self.assertEqual([r.args[0] for r in session.request.call_args_list], ["POST"] + ["GET"]*(calls-1))

    def test_partial_consent_stops_before_youtube_api(self):
        session = self.mock_session(scopes=BGM_SCOPES[:1])
        with (patch.dict(os.environ, ENV, clear=True),
              patch("bgm.youtube.requests.Session", return_value=session),
              self.assertRaisesRegex(ValueError, "two BGM")):
            YouTube.from_env(handle=PROFILE.handle)
        self.assertEqual(session.request.call_count, 1)

    def test_manual_check_rejects_matching_but_wrong_channel(self):
        session = self.mock_session(channel(), channel())
        with (patch.dict(os.environ, ENV, clear=True), patch("sys.argv", ["ops", "check"]),
              patch("bgm.youtube.requests.Session", return_value=session),
              patch("bgm.operations.State") as state,
              self.assertRaisesRegex(RuntimeError, "Dedicated 5AM STUDIO channel ID mismatch")):
            main()
        state.assert_not_called()
        self.assertEqual([r.args[0] for r in session.request.call_args_list], ["POST", "GET", "GET"])

    def test_manual_check_has_no_token_output_or_state_side_effect(self):
        dedicated = "UCMUnU0PuqLxUZ4c7xgFP4Mg"
        session = self.mock_session(channel(dedicated), channel(dedicated))
        with patch.dict(os.environ, ENV, clear=True), patch("sys.argv", ["ops", "check"]):
            with patch("bgm.youtube.requests.Session", return_value=session), patch("bgm.operations.State") as state:
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    main()
        self.assertNotIn(ACCESS, stdout.getvalue())
        self.assertNotIn(ENV["BGM_OAUTH_CLIENT_SECRET"], stdout.getvalue())
        self.assertNotIn(ENV["BGM_OAUTH_REFRESH_TOKEN"], stdout.getvalue())
        state.assert_not_called()


class ProfileAndApprovalTest(unittest.TestCase):
    def test_state_key_is_channel_separated_and_survives_refresh_rotation(self):
        other = ChannelProfile("other", "other-handle", "refs/heads/bgm-other-state")
        original = PROFILE.state_key(ENV)
        self.assertNotEqual(other.state_key(ENV), original)
        self.assertEqual(PROFILE.state_key({**ENV, "BGM_OAUTH_REFRESH_TOKEN": "rotated"}), original)
        self.assertEqual(PROFILE.state_key({**ENV, "BGM_OAUTH_CLIENT_SECRET": "rotated",
                                          "BGM_STATE_KEY_SOURCE": ENV["BGM_OAUTH_CLIENT_SECRET"]}), original)
        with self.assertRaisesRegex(ValueError, "Desktop"):
            PROFILE.state_key({**ENV, "BGM_OAUTH_MODE": "desktop"})
        key = Fernet.generate_key().decode()
        self.assertEqual(PROFILE.state_key({"BGM_STATE_KEY": key, "BGM_OAUTH_MODE": "desktop"}), key)

    def test_state_binding_rejects_a_changed_handle_or_unbound_upload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"state.enc"
            key = PROFILE.state_key(ENV)
            state = State(path, key)
            state.data["jobs"]["legacy"] = {"upload_url": "https://example.invalid"}
            with self.assertRaisesRegex(RuntimeError, "unbound legacy"):
                PROFILE.bind(state, Mock(expected=BGM))
            self.assertFalse(path.exists())
            state.data["jobs"].clear()
            PROFILE.bind(state, Mock(expected=BGM))
            reopened = State(path, key)
            with self.assertRaisesRegex(RuntimeError, "different profile or channel"):
                PROFILE.bind(reopened, Mock(expected=EXCLUDED))

    def test_approval_persists_checked_video_and_never_schedules(self):
        review = {"version": 2, "style": "ambient", "piano": "kawai"}
        job = {"video_id": VIDEO, "mode": "verify", "stage": "verified", "music_profile": review,
               "quality": {"passed": True}, "thumbnail_set": True}
        state = Mock(data={"private_video_id": VIDEO, "jobs": {"proof": job}})
        yt = Mock(expected=BGM)
        yt.video.return_value = video()
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "approved"):
                initial_gate(state, yt, review)
            approve_proof(state, yt, NOW, review)
            initial_gate(state, yt, review)
            approve_proof(state, yt, NOW, review)
        self.assertEqual(state.data["private_proof_approval"]["channel_id"], BGM)
        state.save.assert_called_once()
        yt.schedule.assert_not_called()
        yt.private_upload.assert_not_called()
        yt.data.assert_not_called()

    def test_unchecked_owner_attestation_fails_without_reading_secrets(self):
        with (patch.dict(os.environ, {**ENV, "BGM_PROOF_REVIEWED": "false"}, clear=True),
              patch("sys.argv", ["ops", "approve"]), patch("bgm.operations.YouTube") as api,
              self.assertRaisesRegex(RuntimeError, "Explicitly confirm")):
            main()
        api.from_env.assert_not_called()

    def test_proof_summary_has_one_private_studio_link_and_never_logs_secrets(self):
        yt = Mock(expected=BGM)
        yt.video.return_value = video()
        with tempfile.TemporaryDirectory() as directory:
            summary = Path(directory)/"summary.md"
            with patch.dict(os.environ, {**ENV, "GITHUB_STEP_SUMMARY": str(summary)}, clear=True):
                proof_links(yt, VIDEO, {})
            content = summary.read_text()
        self.assertIn(f"https://studio.youtube.com/video/{VIDEO}/edit", content)
        self.assertIn("Run workflow → approve", content)
        self.assertNotIn(ENV["BGM_OAUTH_REFRESH_TOKEN"], content)
        self.assertNotIn(ENV["BGM_OAUTH_CLIENT_SECRET"], content)
