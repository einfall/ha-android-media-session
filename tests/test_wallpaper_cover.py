"""Verify the Luma artwork cache without Home Assistant or a connected TV."""

import base64
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, call


_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "wohnzimmer_adb"
    / "wallpaper_cover.py"
)
_SPEC = importlib.util.spec_from_file_location("wallpaper_cover", _PATH)
cover = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cover)

_COVER_PATH = "/sdcard/Android/data/com.gathin.tvhome/files/wallpaper-media/cover.jpg"
# Original 1-by-1 grayscale fixtures, each a complete JPEG.
_STILL = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQ"
    "FxQYGBcUFhYaHSUfGhsjHBYWICwgIyYnKSopGR8tMC0oMCUoKSj/wAALCAABAAEBAREA"
    "/8QAFAABAAAAAAAAAAAAAAAAAAAACP/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEA"
    "AD8AKj//2Q=="
)
_SAVER = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQ"
    "FxQYGBcUFhYaHSUfGhsjHBYWICwgIyYnKSopGR8tMC0oMCUoKSj/wAALCAABAAEBAREA"
    "/8QAFAABAAAAAAAAAAAAAAAAAAAABv/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEA"
    "AD8AUv/Z"
)
_HOME = {
    "package": cover.LUMA_PACKAGE,
    "active": True,
    "title": "Luma Dock",
    "subtitle": "Standbild",
}


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _digest_reply(data):
    return f"{_digest(data)}  {_COVER_PATH}\r\n"


def _art_reply(data):
    return base64.encodebytes(data).decode("ascii").replace("\n", "\r\n")


class WallpaperCoverTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.wallpaper = cover.WallpaperCover()
        self.shell = AsyncMock()
        self.client = SimpleNamespace(adb_shell=self.shell)

    def assert_no_artwork(self):
        self.assertIsNone(self.wallpaper.digest)
        self.assertIsNone(self.wallpaper.content)
        self.assertIsNone(self.wallpaper.updated)

    async def test_publish_and_reuse_unchanged_jpeg(self):
        self.shell.side_effect = [
            _digest_reply(_STILL),
            _art_reply(_STILL),
            _digest_reply(_STILL),
        ]
        await self.wallpaper.refresh(self.client, _HOME)
        self.assertEqual(self.wallpaper.digest, _digest(_STILL))
        self.assertEqual(self.wallpaper.content, _STILL)
        timestamp = self.wallpaper.updated
        self.assertIsNotNone(timestamp.tzinfo)

        await self.wallpaper.refresh(self.client, _HOME)
        self.assertEqual(self.wallpaper.digest, _digest(_STILL))
        self.assertEqual(self.wallpaper.content, _STILL)
        self.assertEqual(timestamp, self.wallpaper.updated)
        self.assertEqual(self.shell.await_args_list, [
            call(cover.COVER_DIGEST_COMMAND),
            call(cover.COVER_READ_COMMAND),
            call(cover.COVER_DIGEST_COMMAND),
        ])

    async def test_mode_change_waits_for_the_new_jpeg(self):
        self.shell.side_effect = [
            _digest_reply(_STILL),
            _art_reply(_STILL),
            _digest_reply(_STILL),
            _digest_reply(_SAVER),
            _art_reply(_SAVER),
        ]
        await self.wallpaper.refresh(self.client, _HOME)
        self.assertEqual(self.wallpaper.content, _STILL)
        saver = {**_HOME, "subtitle": "Bildschirmschoner"}

        await self.wallpaper.refresh(self.client, saver)
        self.assert_no_artwork()
        await self.wallpaper.refresh(self.client, saver)
        self.assertEqual(self.wallpaper.digest, _digest(_SAVER))
        self.assertEqual(self.wallpaper.content, _SAVER)
        self.assertEqual(self.shell.await_args_list.count(call(cover.COVER_READ_COMMAND)), 2)

    async def test_refresh_changed_jpeg_in_the_same_mode(self):
        self.shell.side_effect = [
            _digest_reply(_STILL),
            _art_reply(_STILL),
            _digest_reply(_SAVER),
            _art_reply(_SAVER),
        ]
        await self.wallpaper.refresh(self.client, _HOME)
        self.assertEqual(self.wallpaper.digest, _digest(_STILL))
        await self.wallpaper.refresh(self.client, _HOME)
        self.assertEqual(self.wallpaper.digest, _digest(_SAVER))
        self.assertEqual(self.wallpaper.content, _SAVER)

    async def test_only_reads_artwork_for_an_active_luma_wallpaper_session(self):
        for session in (
            {},
            {**_HOME, "package": "org.example.other"},
            {**_HOME, "title": "Unrelated media"},
            {**_HOME, "subtitle": "Unrelated mode"},
            {**_HOME, "active": False},
        ):
            with self.subTest(session=session):
                self.shell.reset_mock()
                self.shell.side_effect = [_digest_reply(_STILL), _art_reply(_STILL)]
                await self.wallpaper.refresh(self.client, _HOME)
                self.assertEqual(self.wallpaper.content, _STILL)
                self.shell.reset_mock()

                await self.wallpaper.refresh(self.client, session)
                self.assert_no_artwork()
                self.shell.assert_not_awaited()

    async def test_missing_and_malformed_digest_do_not_fetch_the_file(self):
        for response in ("", "sha256sum: no such file", "g" * 64):
            with self.subTest(response=response):
                self.shell.reset_mock()
                self.shell.return_value = response
                await self.wallpaper.refresh(self.client, _HOME)
                self.assert_no_artwork()
                self.shell.assert_awaited_once_with(cover.COVER_DIGEST_COMMAND)

    async def test_rejects_malformed_mismatched_truncated_and_oversized_art(self):
        truncated = _STILL[:-2]
        oversized = b"\xff\xd8" + (b"x" * (1024 * 1024)) + b"\xff\xd9"
        cases = {
            "invalid Base64": (_STILL, "@@@invalid"),
            "file changed after hashing": (_STILL, _art_reply(_SAVER)),
            "truncated JPEG": (truncated, _art_reply(truncated)),
            "over the receive limit": (oversized, _art_reply(oversized)),
        }
        for label, (data, art_reply) in cases.items():
            with self.subTest(label=label):
                self.shell.reset_mock()
                self.shell.side_effect = [_digest_reply(data), art_reply]
                await self.wallpaper.refresh(self.client, _HOME)
                self.assert_no_artwork()

    async def test_clear_discards_the_published_cover(self):
        self.shell.side_effect = [_digest_reply(_STILL), _art_reply(_STILL)]
        await self.wallpaper.refresh(self.client, _HOME)
        self.assertEqual(self.wallpaper.content, _STILL)
        self.wallpaper.clear()
        self.assert_no_artwork()


if __name__ == "__main__":
    unittest.main()

