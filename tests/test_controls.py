"""Offline contract tests. Replace only the HA boundary, exercise real component code."""

import asyncio
import base64
from datetime import datetime, timezone
from enum import IntFlag
import hashlib
import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch


def _load():
    modules = {}
    for path in (
        "homeassistant", "homeassistant.const", "homeassistant.core", "homeassistant.exceptions",
        "homeassistant.helpers", "homeassistant.helpers.entity_registry",
        "homeassistant.helpers.device_registry", "homeassistant.helpers.event",
        "homeassistant.helpers.update_coordinator", "homeassistant.util",
        "homeassistant.components", "homeassistant.components.remote",
        "homeassistant.components.media_player", "homeassistant.components.image",
        "homeassistant.components.sensor", "tv_test",
    ):
        modules[path] = ModuleType(path)
        if "." in path:
            parent, name = path.rsplit(".", 1)
            setattr(modules[parent], name, modules[path])
    modules["tv_test"].__path__ = [
        str(Path(__file__).resolve().parents[1] / "custom_components" / "wohnzimmer_adb")
    ]
    ha = modules["homeassistant"]
    ha.const.EntityCategory = SimpleNamespace(DIAGNOSTIC="diagnostic")
    ha.components.sensor.SensorDeviceClass = SimpleNamespace(TIMESTAMP="timestamp", UPTIME="uptime")
    ha.core.callback = lambda f: f
    ha.exceptions.HomeAssistantError = RuntimeError
    ha.exceptions.ServiceValidationError = ValueError
    ha.helpers.entity_registry.async_get = lambda h: h.registry
    ha.helpers.device_registry.DeviceInfo = dict
    ha.helpers.event.async_track_state_change_event = lambda *a: None
    ha.helpers.update_coordinator.CoordinatorEntity = type("Entity", (), {
        "__init__": lambda self, coordinator: setattr(self, "coordinator", coordinator),
        "available": True,
    })
    ha.helpers.update_coordinator.DataUpdateCoordinator = type("Coordinator", (), {
        "__init__": lambda self, hass, *a, **kwargs: setattr(self, "hass", hass),
    })
    ha.util.dt = SimpleNamespace(utcnow=lambda: datetime.now(timezone.utc))
    ha.components.remote.RemoteEntity = type("Remote", (), {})
    ha.components.sensor.SensorEntity = type("SensorEntity", (), {})
    ha.components.image.ImageEntity = type("ImageEntity", (), {
        "__init__": lambda self, hass: setattr(self, "hass", hass),
    })
    ha.components.remote.RemoteEntityFeature = SimpleNamespace(ACTIVITY=4)
    player = ha.components.media_player
    player.MediaPlayerEntity = type("MediaPlayer", (), {})
    player.MediaPlayerDeviceClass = SimpleNamespace(TV="tv")
    player.MediaPlayerEntityFeature = IntFlag(
        "Features", "TURN_ON TURN_OFF PAUSE PLAY STOP NEXT_TRACK PREVIOUS_TRACK "
        "VOLUME_MUTE VOLUME_STEP VOLUME_SET SELECT_SOURCE",
    )
    player.MediaPlayerState = SimpleNamespace(
        PLAYING="playing", PAUSED="paused", BUFFERING="buffering",
        IDLE="idle", ON="on", OFF="off",
    )
    with patch.dict(sys.modules, modules):
        return tuple(importlib.import_module(f"tv_test.{name}")
                     for name in ("coordinator", "remote", "media_player", "image", "sensor"))


coord, remote, media_player, image_platform, sensor = _load()

_LUMA_SESSION = (
    "110.0 0.0\npackage=com.gathin.tvhome\nactive=true\n"
    "state=PlaybackState {state=0, position=-1, actions=0}\n"
    "metadata: size=7, description=Luma Dock, Standbild, null"
)


class Controls(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.shell = AsyncMock()
        self.service = AsyncMock()
        self.states = {
            "media_player.tv": SimpleNamespace(state="paused", attributes={"app_id": "com.gathin.tvhome"}),
            "remote.tv": SimpleNamespace(state="on", attributes={}),
            "media_player.sound": SimpleNamespace(state="playing", attributes={"is_volume_muted": False}),
        }
        source = SimpleNamespace(runtime_data=SimpleNamespace(aftv=SimpleNamespace(adb_shell=self.shell)))
        hass = SimpleNamespace(
            registry=None, services=SimpleNamespace(async_call=self.service),
            states=self.states, config_entries=SimpleNamespace(async_get_entry=lambda _: source),
        )
        self.tv = coord.TVCoordinator(hass, SimpleNamespace(data={
            "adb_entry": "adb", "adb_player": "media_player.tv", "tv_remote": "remote.tv",
            "audio_player": "media_player.sound",
        }))
        self.tv.data = {"on": True, "inputs": ()}
        self.control = SimpleNamespace(coordinator=self.tv)

    async def test_hdmi_player_sensor_and_app_switch(self):
        self.tv.entry.title = "Android TV Plus"
        self.tv.entry.unique_id = "test"
        self.tv._apps_read = True
        self.states["media_player.tv"].attributes.update(
            app_id="org.droidtv.playtv", hdmi_input="HW1"
        )
        self.shell.side_effect = [
            "110.0 0.0\npackage=org.droidtv.playtv\nactive=true\n"
            "metadata: size=1, description=Audiosystem, null, null",
            b"inputId: com.mediatek.tvinput/.hdmi.HDMIInputService/HW5\n"
            b"sessionToken: android.os.Binder@a1\nmainSessionToken: android.os.Binder@a1\n"
            b"5: Connection{ mHardwareInfo: TvInputHardwareInfo {id=5, type=9, hdmi_port=1}, "
            b"mInfo: TvInputInfo{id=com.mediatek.tvinput/.hdmi.HDMIInputService/HW5, pkg=test}}",
            "120.0 0.0\npackage=com.netflix.ninja\nactive=true\n"
            "metadata: size=1, description=Example, null, null",
        ]
        player = media_player.TVPlayer(self.tv, "player")
        source = sensor.TVSensor(self.tv, "source", "Aktive Quelle", "mdi:video-input-hdmi")
        self.tv.data = await self.tv._async_update_data()
        self.assertEqual(source.native_value, "HDMI 1")
        self.assertEqual(player.source, "HDMI 1")
        self.assertEqual(player.media_title, "HDMI 1")
        self.assertEqual(player.extra_state_attributes["hdmi_port"], 1)
        self.assertEqual(player.extra_state_attributes["session_title"], "Audiosystem")
        self.states["media_player.tv"].attributes["app_id"] = "com.netflix.ninja"
        self.tv.data = await self.tv._async_update_data()
        self.assertEqual(source.native_value, "Netflix")
        self.assertEqual(player.media_title, "Example")
        self.assertNotIn("hdmi_port", player.extra_state_attributes)
        self.states["remote.tv"].state = "off"
        self.tv.data = await self.tv._async_update_data()
        self.assertIsNone(source.native_value)
        self.assertEqual(self.shell.await_count, 3)

    async def test_cec_name_logo_ports_and_audio_follow_real_tv_input(self):
        from test_cec import _TV
        from test_hdmi import dump

        self.tv.hass.async_add_executor_job = AsyncMock(side_effect=lambda func: func())
        self.tv.entry.title = "Android TV Plus"
        self.tv.entry.unique_id = "test"
        self.tv.entry.runtime_data = self.tv
        self.tv.entry.async_on_unload = Mock()
        self.tv.async_add_listener = Mock()
        self.tv._apps_read = True
        discovered = []
        await sensor.async_setup_entry(self.tv.hass, self.tv.entry, discovered.extend)
        listener = self.tv.async_add_listener.call_args.args[0]
        self.assertEqual(len(discovered), 8)
        self.states["media_player.tv"].attributes.update(app_id="org.droidtv.playtv")
        raw = (
            "110.0 0.0\npackage=org.droidtv.playtv\nactive=true\n"
            "state=PlaybackState {state=1, position=-1, actions=0}\n"
            "metadata: size=1, description=Audiosystem, null, null\n"
            + coord._CEC_MARKER + "\n" + _TV.replace("Game Console", "PlayStation 5")
        )
        self.shell.side_effect = [
            raw, dump(), raw, dump(),
            raw.replace("org.droidtv.playtv", "com.netflix.ninja"),
            raw.partition(coord._CEC_MARKER)[0], dump(),
        ]
        player = media_player.TVPlayer(self.tv, "player")
        art = image_platform.TVPicture(self.tv, "poster", "Cover")
        self.tv.data = await self.tv._async_update_data()
        listener()
        by_name = {s._attr_name: s for s in discovered}
        self.assertEqual(len(discovered), 12)
        self.assertEqual(player.media_title, "PlayStation 5")
        self.assertEqual(player.media_artist, "HDMI 1")
        self.assertEqual(player.state, "on")
        attrs = player.extra_state_attributes
        self.assertEqual(attrs["hdmi_audio_device"], "Sound System")
        self.assertTrue(attrs["arc_established"])
        self.assertEqual(attrs["hdmi_power"], "on")
        self.assertEqual(attrs["session_title"], "Audiosystem")
        self.assertEqual(by_name["HDMI 1"].native_value, "PlayStation 5")
        self.assertTrue(by_name["HDMI 1"].extra_state_attributes["active"])
        self.assertFalse(by_name["HDMI 2"].extra_state_attributes["active"])
        self.assertEqual(by_name["HDMI 3"].native_value, "Kein CEC-Gerät erkannt")
        self.assertEqual(by_name["HDMI-Gerätestatus"].native_value, "Eingeschaltet")
        self.assertEqual(by_name["HDMI-Audioausgabe"].native_value, "Sound System")
        self.assertEqual(by_name["Untertitel"].native_value, "HDMI 1")
        png = await art.async_image()
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(await player.async_get_media_image(), (png, "image/png"))
        stamp = art.image_last_updated
        self.tv.data = await self.tv._async_update_data()
        listener()
        self.assertEqual(len(discovered), 12)
        self.assertEqual(stamp, art.image_last_updated)
        self.tv.hass.async_add_executor_job.assert_awaited_once()
        self.states["media_player.tv"].attributes.update(app_id="com.netflix.ninja")
        self.tv.data = await self.tv._async_update_data()
        self.assertFalse(by_name["HDMI 1"].extra_state_attributes["active"])
        self.assertEqual(by_name["HDMI 1"].extra_state_attributes["power"], "on")
        self.assertIsNone(by_name["HDMI-Gerät"].native_value)
        self.assertIsNone(await art.async_image())
        self.assertIsNone(player.media_image_hash)
        self.states["media_player.tv"].attributes.update(app_id="org.droidtv.playtv")
        self.tv.data = await self.tv._async_update_data()
        self.assertEqual(player.media_title, "HDMI 1")
        self.assertFalse(by_name["HDMI 1"].available)
        self.assertIsNone(by_name["HDMI-Audioausgabe"].native_value)
        self.assertIsNone(player.media_image_hash)

    async def test_navigation_and_volume(self):
        await remote.TVRemote.async_send_command(
            self.control, ["RIGHT", "LEFT", "MUTE", "VOLUME_DOWN"], delay_secs=0
        )
        calls = self.service.await_args_list
        self.assertEqual([c.args[1] for c in calls], [
            "send_command", "send_command", "volume_mute", "volume_down",
        ])
        self.assertEqual(calls[0].args[2]["command"], ["DPAD_RIGHT"])
        self.assertTrue(calls[2].args[2]["is_volume_muted"])
        self.assertEqual(calls[2].kwargs["target"], {"entity_id": "media_player.sound"})
        self.shell.assert_not_called()

    async def test_no_arbitrary_commands_or_partial_sequences(self):
        with self.assertRaises(ValueError):
            await remote.TVRemote.async_send_command(self.control, ["HOME", "unknown command"])
        with self.assertRaises(ValueError):
            await self.tv.source("!org.example.player")
        self.service.assert_not_called()
        self.shell.assert_not_called()

    async def test_no_audio_fallback(self):
        del self.states["media_player.sound"]
        with self.assertRaises(RuntimeError):
            await self.tv.key("VOLUME_UP")
        self.service.assert_not_called()

    async def test_adb_fallback(self):
        del self.states["remote.tv"]
        await self.tv.key("CENTER")
        self.shell.assert_awaited_once_with("input keyevent 23")

    async def test_passthrough_survives_switch_back(self):
        uri = "content://android.media.tv/passthrough/org.example.input%2F.Service%2FHDMI1234"
        await self.tv.source(uri)
        self.shell.assert_awaited_once_with(f"am start -a android.intent.action.VIEW -d '{uri}'")
        with self.assertRaises(ValueError):
            await self.tv.source(uri + "'; id")
        self.assertEqual(self.shell.await_count, 1)

    async def test_timing_and_off(self):
        self.shell.side_effect = [
            "package:com.gathin.tvhome",
            "110.0 0.0\npackage=com.gathin.tvhome\nactive=true\n"
            "state=PlaybackState {state=3, position=5000, speed=1.5, updated=100000}\n"
            "metadata: size=3, description=Test, null, null",
        ]
        data = await self.tv._async_update_data()
        self.assertEqual(data["position"], 20)
        self.assertEqual(data["app"], "Luma Dock")
        self.assertEqual(data["session"]["title"], "Test")
        self.states["remote.tv"].state = "off"
        data = await self.tv._async_update_data()
        self.assertFalse(data["on"])
        self.assertEqual(data["session"], {})
        self.assertEqual(self.shell.await_count, 2)

    async def test_itv_session_serves_two_images_and_clears_on_app_change(self):
        from test_itv_cover import LIVE, fixture, PNG, JPEG

        self.tv.entry.title = "Android TV Plus"
        self.tv.entry.unique_id = "test"
        self.states["media_player.tv"].attributes["app_id"] = "com.welove.itv"
        self.shell.side_effect = [
            "package:com.welove.itv",
            "110.0 0.0\npackage=com.welove.itv\nactive=true\n"
            "state=PlaybackState {state=3, position=0, actions=0}\n"
            "metadata: size=7, description=Channel One HD, Saturday Night, Live-TV",
            *fixture(LIVE),
            "120.0 0.0\npackage=org.example.other\nactive=true\n"
            "metadata: size=1, description=Other media, null, null",
        ]
        self.tv.data = await self.tv._async_update_data()
        logo = image_platform.TVPicture(self.tv, "poster", "Logo")
        background = image_platform.TVPicture(self.tv, "background", "Sendung")
        get_image = media_player.TVPlayer.async_get_media_image
        image_hash = media_player.TVPlayer.media_image_hash.fget
        self.assertEqual(self.tv.data["artwork_type"], "programme")
        self.assertEqual(image_hash(self.control), hashlib.sha256(JPEG).hexdigest())
        self.assertEqual(await get_image(self.control), (JPEG, "image/jpeg"))
        for entity, content, mime in ((logo, PNG, "image/png"), (background, JPEG, "image/jpeg")):
            self.assertTrue(entity.available)
            self.assertIsNotNone(entity.image_last_updated)
            self.assertEqual(entity.content_type, mime)
            self.assertEqual(await entity.async_image(), content)
        self.states["media_player.tv"].attributes["app_id"] = "org.example.other"
        self.tv.data = await self.tv._async_update_data()
        self.assertIsNone(image_hash(self.control))
        self.assertEqual(await get_image(self.control), (None, None))
        for entity in (logo, background):
            self.assertFalse(entity.available)
            self.assertIsNone(await entity.async_image())

    async def test_wallpaper_is_an_image_entity_only_for_the_active_background(self):
        from test_itv_cover import JPEG

        self.tv.entry.title = "Android TV Plus"
        self.tv.entry.unique_id = "test"
        poster = image_platform.TVPicture(self.tv, "poster", "Cover")
        background = image_platform.TVPicture(self.tv, "background", "Hintergrund")
        digest = hashlib.sha256(JPEG).hexdigest()
        for mode in ("Live-Hintergrund", "Standbild", "Bildschirmschoner"):
            self.tv._apps_read = True
            session = _LUMA_SESSION.replace("Standbild", mode)
            self.shell.side_effect = [
                session, digest, base64.encodebytes(JPEG),
                session, digest,
                "110.0 0.0\npackage=org.droidtv.playtv\nactive=true\n"
                "metadata: size=1, description=Audiosystem, null, null",
            ]
            self.tv.data = await self.tv._async_update_data()
            self.assertEqual(self.tv.data["artwork_type"], "wallpaper")
            self.assertTrue(background.available)
            self.assertEqual(await background.async_image(), JPEG)
            self.tv.data["available"] = False
            self.assertIsNone(await background.async_image())
            self.tv.data["available"] = True
            self.assertEqual(background.content_type, "image/jpeg")
            self.assertFalse(poster.available)
            stamp = background.image_last_updated
            self.assertIsNotNone(stamp)
            self.tv.data = await self.tv._async_update_data()
            self.assertEqual(stamp, background.image_last_updated)
            self.tv.data = await self.tv._async_update_data()
            self.assertFalse(background.available)
            self.assertIsNone(background.image_last_updated)
            self.assertIsNone(await background.async_image())

    async def test_wallpaper_proxy_serves_only_the_current_cover(self):
        image = base64.b64decode(
            "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQ"
            "FxQYGBcUFhYaHSUfGhsjHBYWICwgIyYnKSopGR8tMC0oMCUoKSj/wAALCAABAAEBAREA"
            "/8QAFAABAAAAAAAAAAAAAAAAAAAACP/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEA"
            "AD8AKj//2Q=="
        )
        digest = hashlib.sha256(image).hexdigest()
        self.shell.side_effect = [
            "package:com.gathin.tvhome",
            _LUMA_SESSION,
            f"{digest}  cover.jpg",
            base64.encodebytes(image),
            "110.0 0.0\npackage=org.example.other\nactive=true\n"
            "metadata: size=1, description=Other media, null, null",
        ]
        get_image = media_player.TVPlayer.async_get_media_image
        image_hash = media_player.TVPlayer.media_image_hash.fget
        self.tv.data = await self.tv._async_update_data()
        self.assertEqual(image_hash(self.control), digest)
        self.assertEqual(await get_image(self.control), (image, "image/jpeg"))
        self.assertEqual(self.tv.data["session"]["subtitle"], "Standbild")

        self.tv.data = await self.tv._async_update_data()
        self.assertIsNone(image_hash(self.control))
        self.assertEqual(await get_image(self.control), (None, None))
        self.assertEqual(self.tv.data["session"]["title"], "Other media")
        self.assertEqual(self.shell.await_count, 5)

    async def test_cover_connection_error_keeps_session_metadata_available(self):
        self.shell.side_effect = [
            "package:com.gathin.tvhome",
            _LUMA_SESSION,
            TimeoutError("timed out"),
        ]
        data = await self.tv._async_update_data()
        self.assertIsNone(data["cover_digest"])
        self.assertEqual(data["status"], "active")
        self.assertEqual(data["session"]["title"], "Luma Dock")
        self.assertEqual(data["session"]["subtitle"], "Standbild")


if __name__ == "__main__":
    unittest.main()
