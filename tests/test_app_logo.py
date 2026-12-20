"""Check actual shipped logos and the picture contract for both TV platforms."""

from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import PropertyMock, patch

from test_controls import app_logo, coord, media_player, sensor

ICON_PATH = app_logo.ICON_PATH
ICONS = app_logo.ICONS


class AppLogos(unittest.TestCase):
    def setUp(self):
        self.tv = SimpleNamespace(
            entry=SimpleNamespace(unique_id="unit", title="TV"),
            data={"on": True, "available": True, "status": "active", "session": {}},
        )
        self.player = media_player.TVPlayer(self.tv, "player")
        self.tv.direct_audio = True
        self.app = sensor.TVSensor(self.tv, "app", "App", "mdi:apps")

    def test_assets_and_names(self):
        root = Path(coord.__file__).parent / "app_icons"
        self.assertEqual({p.stem for p in root.glob("*.png")}, set(ICONS.values()))
        for package, slug in ICONS.items():
            with self.subTest(package=package):
                self.assertTrue(coord.APPS.get(package) or app_logo.LABELS.get(slug))
                self.assertRegex(slug, r"^[a-z0-9-]+$")
                b = (root / f"{slug}.png").read_bytes()
                self.assertEqual(coord._picture(b).mime, "image/png")
                self.assertEqual(struct.unpack(">II", b[16:24]), (256, 256))

    def test_streaming_packages_match_on_tiles_player_and_sensor(self):
        variants = [
            ("waipu.tv", "waipu-tv", ("de.exaring.waipu", "de.exaring.waipu.firetv.live")),
            ("Disney+", "disney-plus", ("com.disney.disneyplus", "com.disneyplus.mea",
                                        "com.disneyplus.ph")),
            ("HBO Max", "hbo-max", ("com.wbd.stream", "com.wbd.hbomax", "com.hbo.hbonow")),
            ("HBO", "hbo", ("com.hbo_android_tv",)),
            ("HBO GO", "hbo", ("eu.hbogo.androidtv.production",)),
            ("Prime Video", "prime-video", ("com.amazon.amazonvideo.livingroom",
                                            "com.amazon.avod.thirdpartyclient",
                                            "com.amazon.firebat", "com.amazon.avod")),
            ("Amazon Music", "amazon-music", ("com.amazon.bueller.music", "com.amazon.music.tv",
                                              "com.amazon.mp3")),
            ("Apple TV", "apple-tv-plus", ("com.apple.atve.androidtv.appletv",
                                           "com.apple.atve.amazon.appletv",
                                           "com.apple.atve.sony.appletv")),
            ("TiviMate", "tivimate", ("ar.tvplayer.tv",)),
            ("Paramount+", "paramount-plus", ("com.cbs.ott", "com.cbs.ca", "com.cbs.app")),
        ]
        for name, slug, packages in variants:
            for package in packages:
                with self.subTest(package=package):
                    url = f"{ICON_PATH}/{slug}.png"
                    self.tv.data["app_id"] = package
                    self.assertEqual(self.app.entity_picture, url)
                    self.assertEqual(self.player.extra_state_attributes["app_icon"], url)
                    self.assertEqual(self.player.media_image_local, url)
                    info = {"packages": (package,), "launchers": {package: ("LAUNCHER", ".Main")}}
                    self.assertEqual(app_logo.launchable_apps(info), [
                        {"package": package, "name": name, "icon": url}
                    ])

    def test_logo_catalogue_does_not_create_uninstalled_shortcuts(self):
        info = {"packages": ("com.wbd.stream",), "launchers": {"com.cbs.ca": ("LAUNCHER", ".Main")}}
        self.assertEqual(app_logo.launchable_apps(info), [])
        self.assertIsNone(app_logo.package_icon("com.wbd.stream.other"))
        self.assertIsNone(app_logo.package_icon("ar.tvplayer.companion"))

    def test_follows_focus_across_tvs_and_apps(self):
        self.tv.data["session"]["package"] = "com.spotify.tv.android"
        for package, slug in (
            ("com.google.android.apps.tv.launcherx", "google-tv"),
            ("com.google.android.videos", "google-tv"),
            ("com.google.android.tvlauncher", "android-robot"),
            ("com.google.android.youtube.tv", "youtube"),
            ("com.netflix.ninja", "netflix"),
        ):
            self.tv.data["app_id"] = package
            url = f"{ICON_PATH}/{slug}.png"
            self.assertEqual(self.player.extra_state_attributes["app_icon"], url)
            self.assertEqual(self.player.extra_state_attributes["artwork_type"], "app_icon")
            self.assertEqual(self.app.entity_picture, url)
            self.assertEqual(self.player.media_image_local, url)
            self.assertIsNone(self.player.media_image_hash)

    def test_real_covers_and_wallpaper_keep_the_media_proxy(self):
        cls = media_player.MediaPlayerEntity
        with patch.object(cls, "media_image_local", new_callable=PropertyMock,
                          return_value="/api/media_player_proxy/test", create=True):
            for package, kind, slug in (("com.welove.itv", "programme", "itv"),
                                        ("com.gathin.tvhome", "wallpaper", "luma-dock")):
                self.tv.data.update(app_id=package, artwork_type=kind, cover_digest="real")
                attrs = self.player.extra_state_attributes
                self.assertEqual(attrs["app_icon"], f"{ICON_PATH}/{slug}.png")
                self.assertEqual(attrs["artwork_type"], kind)
                self.assertEqual(self.player.media_image_local, "/api/media_player_proxy/test")

    def test_no_stale_icon_or_device_supplied_path(self):
        for change in ({"hdmi_input": "HDMI 1"}, {"available": False}, {"on": False},
                       {"app_id": None}, {"app_id": "org.example.unknown"},
                       {"app_id": "../logo"}, {"app_id": "https://example.invalid"}):
            self.tv.data = dict(self.tv.data, app_id="com.netflix.ninja", on=True,
                                available=True, hdmi_input=None)
            self.assertTrue(self.app.entity_picture)
            self.tv.data.update(change)
            self.assertNotIn("app_icon", self.player.extra_state_attributes)
            self.assertIsNone(self.app.entity_picture)
            self.assertIsNone(self.player.media_image_local)
