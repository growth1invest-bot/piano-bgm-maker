from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from bgm import original_live as live
from bgm.classical_form import form, vary_melody
from bgm.operations import job_to_run, original_rights_ready
from bgm.scheduling import TARGETS

NOW = datetime(2026, 12, 15, 6, tzinfo=timezone.utc)
JAZZ = {"style": "jazz", "piano": "yamaha"}
VIDEO = "abcdEfghijk"


class OriginalLiveTest(TestCase):
    def setUp(self):
        self.state = Mock(data={"jobs": {}, "analytics": {}, "music_profile": JAZZ})
        self.yt = Mock(expected="dedicated")
        self.yt.video.return_value = {"status": {"privacyStatus": "private"}}
        self.yt.disclosure_confirmed.return_value = True
        self.yt.data.return_value = {"items": [{"id": VIDEO, "contentDetails": {}}]}
        self.proof = live.prepare_proof(self.state, live.KEY, NOW)
        self.proof.update(stage="verified", thumbnail_set=True, video_id=VIDEO,
                          audio_sha256=live.APPROVED["approved_audio_sha256"], quality={"passed": True},
                          license={"source_works": [], "soundfont_sha256": live.APPROVED["soundfont_sha256"]})

    def test_artifact_download_requires_auth_and_matches_approved_bytes(self):
        response = Mock(status_code=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.iter_content.return_value = (b"approved", b" audio")
        checksum = sha256(b"approved audio").hexdigest()
        with (
            TemporaryDirectory() as folder,
            patch.object(live.requests, "get", return_value=response) as get,
            patch.dict("os.environ", {"BGM_FORM_ARTIFACT_TOKEN": "test-token"}),
            patch.dict(live.APPROVED, {"approved_audio_sha256": checksum}),
        ):
            path = Path(folder)/"approved.mp3"
            live.download_proof(path)
            self.assertEqual(path.read_bytes(), b"approved audio")
            self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer test-token")
            response.iter_content.return_value = (b"changed",)
            with self.assertRaisesRegex(ValueError, "owner-approved"):
                live.download_proof(path)

    def test_approval_is_saved_but_publication_requires_independent_clearance(self):
        self.assertFalse(live.eligible(self.state))
        self.assertIs(live.prepare_proof(self.state, live.KEY, NOW), self.proof)
        with self.assertRaisesRegex(RuntimeError, "Studio Content ID"):
            live.clearance(self.state, self.yt, NOW)
        with self.assertRaisesRegex(RuntimeError, "independent Studio clearance"):
            live.release_gate(self.state, self.yt, self.proof)
        with patch.dict("os.environ", {"BGM_FORM_CHECKS_REVIEWED": "true"}):
            live.clearance(self.state, self.yt, NOW)
        self.assertTrue(live.eligible(self.state))
        live.release_gate(self.state, self.yt, self.proof)
        self.assertIs(self.state.data["music_profile"], JAZZ)
        self.assertEqual(TARGETS, {"jazz": 12, live.KEY: 8})

    def test_tampered_master_or_regional_policy_cannot_get_clearance(self):
        approved = self.proof["audio_sha256"]
        self.proof["audio_sha256"] = "bad"
        with patch.dict("os.environ", {"BGM_FORM_CHECKS_REVIEWED": "true"}):
            with self.assertRaisesRegex(RuntimeError, "provenance"):
                live.clearance(self.state, self.yt, NOW)
            self.proof["audio_sha256"] = approved
            self.yt.data.return_value["items"][0]["contentDetails"] = {"regionRestriction": {"blocked": ["JP"]}}
            with self.assertRaisesRegex(RuntimeError, "distribution restriction"):
                live.clearance(self.state, self.yt, NOW)
        self.assertFalse(live.eligible(self.state))

    def test_later_visible_partner_claim_holds_original_without_disabling_jazz(self):
        with patch.dict("os.environ", {"BGM_FORM_CHECKS_REVIEWED": "true"}):
            live.clearance(self.state, self.yt, NOW)
        self.yt.data.return_value["items"][0]["contentDetails"] = {"licensedContent": True}
        job = {"classical_profile": live.KEY, "classical_review": live.profile(live.KEY)}
        self.assertFalse(original_rights_ready(self.state, self.yt, job))
        self.assertEqual(job["stage"], "rights_held")
        self.assertFalse(live.eligible(self.state))
        self.assertEqual(job_to_run(self.state, "produce", NOW, JAZZ)["music_profile"], JAZZ)

    def test_unapproved_profile_leaves_jazz_operation_available(self):
        self.state.data["jobs"]["old"] = {
            "mode": "produce", "stage": "planned", "classical_profile": live.KEY,
            "identifier": "5am-v2-produce-2026-12-15",
        }
        chosen = job_to_run(self.state, "produce", NOW, JAZZ)
        self.assertEqual(chosen["music_profile"], JAZZ)
        self.assertNotIn("classical_profile", chosen)

    def test_varied_phrase_preserves_cadences_and_uses_a_new_melodic_line(self):
        base = form((0, 1, 2))
        revised = vary_melody(base, "2026-12-15")
        self.assertEqual([row.chord for row in base], [row.chord for row in revised])
        self.assertEqual([row.lead for row in revised[:8]], [row.lead for row in revised[32:40]])
        self.assertEqual([row.lead for row in base if row.position == 7],
                         [row.lead for row in revised if row.position == 7])
        self.assertNotEqual([row.lead for row in base], [row.lead for row in revised])
