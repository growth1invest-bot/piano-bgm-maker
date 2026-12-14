from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from bgm.operations import produce
from bgm.youtube import APIError, PlaylistPending, YouTube

VIDEO = "example1234"
TITLE = "5AM STUDIO | Focus"


class PlaylistTest(TestCase):
    def setUp(self):
        self.yt = YouTube.__new__(YouTube)
        self.yt.expected = "channel"
        self.yt.video = Mock()
        self.yt.pages = Mock()
        self.yt.data = Mock()
        self.playlist = {"id": "playlist", "snippet": {"title": TITLE, "channelId": "channel"},
                         "status": {"privacyStatus": "public"}}
        self.item = {"snippet": {"playlistId": "playlist", "resourceId": {"videoId": VIDEO}}}
        self.job = {}
        self.registry = {}
        self.save = Mock()

    def add(self):
        return self.yt.add_to_playlist(VIDEO, TITLE, self.registry, self.job, self.save)

    @patch("bgm.youtube.time.sleep")
    def test_new_playlist_indexing_404_and_membership_confirmation(self, sleep):
        self.yt.pages.side_effect = [[], APIError("playlistItems", 404, "playlistNotFound"), [], [self.item]]
        self.yt.data.side_effect = [self.playlist, self.item]
        self.assertEqual(self.add(), "playlist")
        self.assertEqual([c.args for c in self.yt.data.call_args_list],
                         [("POST", "playlists"), ("POST", "playlistItems")])
        sleep.assert_called_once_with(1)

    def test_ambiguous_playlist_creation_is_not_repeated(self):
        self.yt.pages.side_effect = [[], [], [], [self.playlist], [self.item]]
        self.yt.data.side_effect = APIError("playlists", 0, "networkError")
        for _ in range(2):
            with self.assertRaises(PlaylistPending):
                self.add()
        self.assertEqual(self.add(), "playlist")
        self.yt.data.assert_called_once()

    def test_ambiguous_membership_is_not_repeated(self):
        self.yt.pages.side_effect = [[self.playlist], [], [], [], [self.item]]
        self.yt.data.side_effect = [APIError("playlistItems", 503), {"items": [self.playlist]},
                                    {"items": [self.playlist]}]
        for _ in range(2):
            with self.assertRaises(PlaylistPending):
                self.add()
        self.assertEqual(self.add(), "playlist")
        self.assertEqual(sum(c.args[0] == "POST" for c in self.yt.data.call_args_list), 1)

    def test_wrong_owner_or_private_playlist_blocks_writes(self):
        for owner, visibility in [("other", "public"), ("channel", "private")]:
            self.yt.pages.return_value = [{**self.playlist, "snippet": {"title": TITLE, "channelId": owner},
                                           "status": {"privacyStatus": visibility}}]
            with self.assertRaisesRegex(RuntimeError, "mismatch"):
                self.add()
        self.yt.data.assert_not_called()

    def test_duplicate_playlist_or_membership_blocks_writes(self):
        self.yt.pages.return_value = [self.playlist, self.playlist]
        with self.assertRaisesRegex(RuntimeError, "Duplicate playlist"):
            self.add()
        self.yt.pages.side_effect = [[self.playlist], [self.item, self.item]]
        with self.assertRaisesRegex(RuntimeError, "Duplicate video"):
            self.add()
        self.yt.data.assert_not_called()

    @patch("bgm.operations.initial_gate")
    @patch("bgm.operations.identify", return_value=("yamaha", None))
    def test_existing_upload_is_reused_when_playlist_is_deferred(self, identify, initial_gate):
        now = datetime.now(timezone.utc)
        job = {"identifier": "saved", "theme": "focus", "stage": "planned", "mode": "produce",
               "video_id": VIDEO, "music_profile": {"piano": "yamaha"}, "quality": {"passed": True},
               "thumbnail_set": True}
        state = SimpleNamespace(data={"jobs": {"saved": job}, "production_reservations": {}}, save=Mock())
        yt = Mock()
        yt.video.return_value = {"status": {"privacyStatus": "private"}}
        yt.add_to_playlist.side_effect = PlaylistPending("temporary")
        yt.other_publications.return_value = []
        produce(state, yt, "produce", now, Path("."), Path("unused"), job["music_profile"])
        self.assertEqual(job["stage"], "scheduled")
        self.assertTrue(job["playlist_pending"])
        yt.private_upload.assert_not_called()
        self.assertEqual(yt.schedule.call_args.args[0], VIDEO)
