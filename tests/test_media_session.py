"""Exercise the Android TV text parser without importing Home Assistant."""

import importlib.util
from pathlib import Path
import unittest

_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "wohnzimmer_adb"
    / "media_session.py"
)
_SPEC = importlib.util.spec_from_file_location("media_session", _PATH)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
parse_media_session = _MODULE.parse_media_session


class MediaSessionTests(unittest.TestCase):
    """Cover both numeric and named Android playback states."""

    def test_idle_launcher(self):
        raw = """
            package=com.gathin.tvhome
            active=true
            state=PlaybackState {state=0, position=-1, buffered position=0, speed=0.0, updated=630354677, actions=0, custom actions=[], active item id=-1, error=null}
            metadata: size=7, description=Luma Dock, Live-Hintergrund, null
        """
        self.assertEqual(parse_media_session(raw), {
            "package": "com.gathin.tvhome",
            "active": True, "state": "none", "buffered_position_ms": 0,
            "speed": 0.0, "updated_ms": 630354677, "actions": 0,
            "title": "Luma Dock", "subtitle": "Live-Hintergrund",
        })

    def test_modern_android_crlf_and_unicode(self):
        raw = """
          MEDIA SESSION SERVICE (dumpsys media_session)
          Media button session is org.example.tv/MyTV/123 (userId=0)
          Sessions Stack - have 1 sessions:
            ownerPid=33, ownerUid=87, userId=0
            package=org.example.tv
            launchIntent=null
            active=true
            state=PlaybackState {state=PLAYING(3), position=0, buffered position=6555, speed=1.5, updated=43434343, actions=371, custom actions=[Action:Name='A', position=456, title=Ignored], active item id=3, error=null}
            metadata: size=4, description=Der Rhein, Teil 1, WDR Köln, Unterwegs
            queueTitle=null, size=6
            title=Ignored
        """.replace("\n", "\r\n")
        self.assertEqual(parse_media_session(raw), {
            "package": "org.example.tv", "active": True, "state": "playing",
            "position_ms": 0, "buffered_position_ms": 6555, "speed": 1.5,
            "updated_ms": 43434343, "actions": 371,
            "title": "Der Rhein, Teil 1", "subtitle": "WDR Köln",
            "description": "Unterwegs",
        })

    def test_multiple_sessions_never_mix_metadata(self):
        raw = """
           package=org.example.tv
           active=true
           state=PlaybackState {state=2, position=500}
           metadata: size=9, description=Serie, Folge 3, S2
           package=org.example.radio
           active=true
           state=PlaybackState {state=3, position=-1}
           metadata: size=0, description=null
           package=org.example.old
           active=false
           state=PlaybackState {state=3, position=3000}
           metadata: size=1, description=Old, null, null
        """
        self.assertEqual(parse_media_session(raw, "org.example.tv"), {
            "package": "org.example.radio", "active": True, "state": "playing",
        })

    def test_session_ties(self):
        raw = """
           Media button session is org.b/Player/12 (userId=0)
           package=org.a
           active=true
           state=PlaybackState {state=PAUSED(2), updated=1001}
           package=org.b
           active=true
           state=PlaybackState {state=PAUSED(2), updated=890}
        """
        self.assertEqual(parse_media_session(raw)["package"], "org.b")
        self.assertEqual(parse_media_session(raw, "org.a")["package"], "org.a")

    def test_named_vendor_fields(self):
        raw = """
           package=org.example.music
           active=true
           state=PlaybackState {state=BUFFERING(6), position=105, speed=0.0}
           metadata: Bundle[{android.media.metadata.TITLE=One, Two, android.media.metadata.ARTIST=Björk, android.media.metadata.ALBUM=Songs, android.media.metadata.DURATION=82000, android.media.metadata.MEDIA_ID=track:42}]
        """
        self.assertEqual(parse_media_session(raw), {
            "package": "org.example.music", "active": True, "state": "buffering",
            "position_ms": 105, "speed": 0.0, "duration_ms": 82000,
            "title": "One, Two", "artist": "Björk", "album": "Songs",
            "media_id": "track:42",
        })

    def test_sensitive_data_and_invalid_numbers_are_ignored(self):
        raw = """
           package=org.example.player
           launchIntent=Intent {..., title=Unrelated}
           active=true
           state=PlaybackState {state=2, position=-1, speed=NaN, updated=abc, actions=-1}
           metadata: size=7, description=https://example.com/a?token=redacted, Artist, file:///storage/example
           METADATA_KEY_MEDIA_ID=content://example.org/a
           android.media.metadata.DURATION=0
           album=auth_token=redacted
        """
        self.assertEqual(parse_media_session(raw), {
            "package": "org.example.player", "active": True, "state": "paused",
            "subtitle": "Artist",
        })

    def test_empty_inactive_or_broken(self):
        for raw in (
            "", "Permission Denial: can't dump media_session",
            "Media button session is null\nSessions Stack - have 0 sessions:",
            "package=org.old\nactive=false\nstate=PlaybackState {state=3}",
            "package=org.incomplete\nstate=null\nmetadata: null",
            "package=https://example.org/a\nactive=true",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(parse_media_session(raw), {})

    def test_state_size_limit(self):
        raw = "package=org.a\nmetadata: size=3, description=" + "X" * 4096 + ", null, null"
        self.assertEqual(parse_media_session(raw)["title"], "X" * 255)


if __name__ == "__main__":
    unittest.main()
