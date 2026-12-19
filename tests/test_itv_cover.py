"""Verify iTV session ownership, size limits and native player output."""

import base64
import hashlib
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest.mock import AsyncMock

PATH = Path(__file__).resolve().parents[1] / "custom_components/wohnzimmer_adb/itv_cover.py"
spec = importlib.util.spec_from_file_location("itv_cover", PATH)
art = importlib.util.module_from_spec(spec)
spec.loader.exec_module(art)
LIVE = {"package": "com.welove.itv", "title": "Channel One HD", "subtitle": "Saturday Night",
        "state": "playing", "description": "Live-TV"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQ"
    "FxQYGBcUFhYaHSUfGhsjHBYWICwgIyYnKSopGR8tMC0oMCUoKSj/wAALCAABAAEBAREA"
    "/8QAFAABAAAAAAAAAAAAAAAAAAAACP/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEA"
    "AD8AKj//2Q=="
)


def fixture(session, main=PNG, scene=JPEG):
    pair = session["title"] + ", " + (session.get("subtitle") or "null")
    key = hashlib.sha256(pair.encode()).digest()
    buf = struct.pack(">5s32sII", b"ITVA1", key, len(main), len(scene)) + main + scene
    return hashlib.sha256(buf).hexdigest() + "  session.bin", base64.encodebytes(buf)


class Artwork(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cover = art.ITVArtwork()
        self.adb = AsyncMock()

    async def test_live_and_cache(self):
        checksum, data = fixture(LIVE)
        self.adb.adb_shell.side_effect = [checksum, data, checksum]
        await self.cover.refresh(self.adb, LIVE)
        self.assertEqual(self.cover.kind, "programme")
        self.assertEqual(self.cover.primary.content, JPEG)
        self.assertEqual(self.cover.poster.content, PNG)
        stamp = self.cover.primary.updated
        await self.cover.refresh(self.adb, {**LIVE, "state": "paused"})
        self.assertEqual(self.adb.adb_shell.await_count, 3)
        self.assertEqual(stamp, self.cover.primary.updated)

    async def test_no_epg_fallback_logo(self):
        self.adb.adb_shell.side_effect = fixture(LIVE, scene=b"")
        await self.cover.refresh(self.adb, LIVE)
        self.assertEqual(self.cover.kind, "channel_logo")
        self.assertEqual(self.cover.primary.mime, "image/png")

    async def test_movies_and_series(self):
        for category in ("Film", "Serie"):
            session = {**LIVE, "description": category, "title": "Köln, nachts", "subtitle": None}
            self.cover.clear()
            self.adb.adb_shell.side_effect = fixture(session)
            await self.cover.refresh(self.adb, session)
            self.assertEqual(self.cover.kind, "poster")
            self.assertEqual(self.cover.primary.content, PNG)
            self.assertEqual(self.cover.background.mime, "image/jpeg")

    async def test_old_channel_never_reused(self):
        self.adb.adb_shell.side_effect = [*fixture(LIVE), *fixture(LIVE)]
        await self.cover.refresh(self.adb, LIVE)
        await self.cover.refresh(self.adb, {**LIVE, "title": "Anderer Sender"})
        self.assertIsNone(self.cover.primary)
        self.assertIsNone(self.cover.background)

    async def test_corrupt_incomplete_missing(self):
        checksum, data = fixture(LIVE)
        for responses in ([checksum, data[:-8]], [checksum, "bad!"], ["0"*64, data],
                          [checksum, "x" * 1500000], [TimeoutError()], [""],
                          fixture(LIVE, main=b"not a png")):
            self.adb.adb_shell.side_effect = responses
            await self.cover.refresh(self.adb, LIVE)
            self.assertIsNone(self.cover.primary)

    async def test_never_reads_for_other_apps(self):
        for replacement in ({"package": "org.example"}, {"active": False}, {"state": "stopped"}):
            await self.cover.refresh(self.adb, {**LIVE, **replacement})
        self.adb.adb_shell.assert_not_awaited()
