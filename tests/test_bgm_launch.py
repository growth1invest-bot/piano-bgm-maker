import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bgm.operations import launch_check
from bgm.profile import PROFILES
from bgm.state import State
from bgm.youtube import BGM_SCOPES, YouTube, oauth_credentials
from test_bgm import BGM, EXCLUDED, NOW, VIDEO, channel, response, video
from test_bgm_onboarding import ENV

PROFILE = PROFILES["5am-studio"]
TRACK = {"style": "jazz", "piano": "yamaha", "approved_audio_sha256": "a"*64, "version": 2}
PERSONAL = {"client_id": "new.apps.googleusercontent.com", "client_secret": "redacted-example-1",
            "refresh_token": "redacted-example-2"}


class LaunchTests(unittest.TestCase):
    def test_new_personal_grant_keeps_the_original_state_key(self):
        env = {**ENV, "BGM_PERSONAL_OAUTH": json.dumps(PERSONAL)}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"state.enc"
            original = State(path, PROFILE.state_key(ENV))
            original.data["channel_identity"] = {"profile": PROFILE.slug, "channel_id": BGM}
            original.save()
            migrated = State(path, PROFILE.state_key(env))
            self.assertEqual(migrated.data, original.data)
        self.assertEqual(oauth_credentials(env), PERSONAL)

    def test_personal_grant_is_verified_against_target_and_invalid_json_is_redacted(self):
        env = {**ENV, "BGM_PERSONAL_OAUTH": json.dumps(PERSONAL)}
        session = Mock(headers={})
        session.request.side_effect = [
            response(200, {"access_token": "test", "scope": " ".join(BGM_SCOPES)}),
            channel(), channel(EXCLUDED),
        ]
        with (patch.dict(os.environ, env, clear=True),
              patch("bgm.youtube.requests.Session", return_value=session),
              self.assertRaisesRegex(ValueError, "exactly match")):
            YouTube.from_env(handle=PROFILE.handle)
        self.assertEqual(session.request.call_args_list[0].kwargs["data"], {**PERSONAL, "grant_type": "refresh_token"})
        with self.assertRaisesRegex(ValueError, "valid JSON") as caught:
            oauth_credentials({**ENV, "BGM_PERSONAL_OAUTH": "credential-like-private-input"})
        self.assertNotIn("credential-like-private-input", str(caught.exception))

    def test_launch_check_reads_existing_proof_and_rejected_video_without_mutation(self):
        legacy = "Legacy1234_"
        proof = video()
        proof["status"].pop("containsSyntheticMedia")
        legacy_video = {**video(), "id": legacy}
        state = Mock(data={
            "channel_identity": {"profile": PROFILE.slug, "channel_id": BGM},
            "music_profile": TRACK, "private_video_id": VIDEO,
            "private_proof_approval": {"video_id": VIDEO, "channel_id": BGM},
            "jobs": {
                "proof": {"mode": "verify", "video_id": VIDEO, "music_profile": TRACK,
                          "disclosure_receipt": {"video_id": VIDEO, "confirmed_by": "videos.update"}},
                "legacy": {"mode": "verify", "video_id": legacy},
            },
        })
        session = Mock()
        session.request.side_effect = [channel(), response(200, {"items": [proof]}),
                                       response(200, {"items": [legacy_video]}), response(200), response(200)]
        yt = YouTube(session, BGM, EXCLUDED)
        conf = {"BGM_LISTENING_STYLE": "jazz", "BGM_LISTENING_PIANO": "yamaha",
                "BGM_LISTENING_APPROVED_SHA256": "a"*64}
        with patch.dict(os.environ, conf, clear=True), contextlib.redirect_stdout(io.StringIO()) as log:
            launch_check(state, yt, PROFILE, NOW)
        self.assertIn("Analytics and Reporting API read access succeeded", log.getvalue())
        self.assertNotIn(VIDEO, log.getvalue())
        self.assertNotIn(legacy, log.getvalue())
        self.assertEqual([c.args[0] for c in session.request.call_args_list], ["GET"]*5)
        state.save.assert_not_called()
