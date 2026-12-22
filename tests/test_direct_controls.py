"""Verify direct ADB behavior without any Android integration or physical TV."""

import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from test_controls import coord, media_player, remote
from test_direct_state import snapshot, music

_INFO = (
    "__ATV_MODEL__\nTV\n__ATV_MANUFACTURER__\nManufacturer\n__ATV_ANDROID__\n11\n"
    "__ATV_PACKAGES__\npackage:com.netflix.ninja\npackage:org.droidtv.playtv\n"
)
_ACTIVE = snapshot(
    focus="mFocusedApp=ActivityRecord{x u0 com.netflix.ninja/.Home}",
    audio=music("2 (speaker): 15", "speaker"),
)
_SESSION = (
    "120.0 0.0\npackage=com.netflix.ninja\nactive=true\n"
    "state=PlaybackState {state=3, position=5000, speed=1.0, updated=119000}\n"
    "metadata: size=3, description=Episode, Series, null\n"
    "__ANDROIDTV_CEC_STATE__\nport_id: 1, type: HDMI_IN, address: 0x1000, cec: true"
)


class DirectControls(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.stock = []
        self.hass = SimpleNamespace(
            registry=None, states={}, services=SimpleNamespace(async_call=AsyncMock()),
            config_entries=SimpleNamespace(async_entries=lambda *a, **k: self.stock),
            async_create_task=asyncio.create_task,
        )
        self.entry = SimpleNamespace(
            data={"mode": "direct", "host": "tv.local", "port": 5555},
            unique_id="preserved", title="TV",
        )
        self.tv = coord.TVCoordinator(self.hass, self.entry)
        self.tv.async_request_refresh = AsyncMock()
        self.player = media_player.TVPlayer(self.tv, "player")
        self.client = self.tv.direct.client = SimpleNamespace(
            connected=True, last_connected=None, close=AsyncMock(), adb_shell=AsyncMock(),
        )
        self.shell = self.client.adb_shell
        self.tv.data = {"on": True, "inputs": ()}

    async def poll(self, *answers):
        self.shell.side_effect = answers
        self.tv.data = await self.tv._async_update_data()
        self.shell.side_effect = None
        self.shell.return_value = ""

    async def test_standalone_session_and_real_standby_shape(self):
        self.tv.listen()
        await self.poll(_ACTIVE, _INFO, _SESSION)
        self.assertEqual(self.player._attr_unique_id, "preserved_player")
        self.assertEqual(self.player.media_title, "Episode")
        self.assertEqual(self.player.app_name, "Netflix")
        self.assertEqual(self.player.volume_level, 0.15)
        self.assertEqual(self.player.extra_state_attributes["connection_mode"], "direct")
        self.assertIn("HDMI 1", self.player.source_list)
        self.assertTrue(self.tv.data["diagnostics"]["connected"])
        await self.poll("__ATV_UPTIME__\n110.2 0.0\n__ATV_POWER__\n  mWakefulness=Asleep\n"
                        "Display Power: state=OFF\n__ATV_NETWORK__\ndummy0\neth0\ndummy0\n")
        self.assertEqual(self.player.state, "off")
        self.assertEqual(self.tv.data["diagnostics"]["network"], "eth0")
        self.assertIsNone(self.player.media_title)
        self.assertIsNone(self.player.media_image_hash)
        self.assertEqual(self.shell.await_count, 4)
        self.hass.services.async_call.assert_not_called()

    async def test_more_info_only_when_module_registered(self):
        await self.poll(_ACTIVE, _INFO, _SESSION)
        self.entry.runtime_data = self.tv
        self.hass.data = {}
        players = []
        await media_player.async_setup_entry(self.hass, self.entry, players.extend)
        self.assertNotIn("custom_ui_more_info", players[0].extra_state_attributes)
        self.hass.data[media_player.DATA_MORE_INFO] = "wohnzimmer-adb-more-info"
        await media_player.async_setup_entry(self.hass, self.entry, players.extend)
        attrs = players[1].extra_state_attributes
        self.assertEqual(attrs["custom_ui_more_info"], "wohnzimmer-adb-more-info")
        self.assertEqual(attrs["connection_mode"], "direct")

    async def test_tcl_playstation_hdmi_session_and_app_switch(self):
        from test_cec import port, device
        from test_hdmi import session, connection, _SERVICE
        tv = _ACTIVE.replace("com.netflix.ninja", "com.tcl.tv")
        info = _INFO.replace("package:org.droidtv.playtv", "package:com.tcl.tv")
        cec = ("mHdmiControlEnabled: true\nmActiveSource: (0x04, 0x1000)\n"
               + port(1, "1000") + device("PlayStation 5", 4, "1000", 1))
        raw_cec = "Sessions Stack\n" + coord._CEC_MARKER + "\n" + cec
        service = "com.tcl.tvinput/.TvPassThroughService"
        inputs = ("sessionStateMap:\n" + session("abc", service + "/HDMI100004")
                  + "mainSessionToken: android.os.Binder@abc\n"
                  + connection(15, 1).replace(_SERVICE, service))
        self.hass.async_add_executor_job = AsyncMock(side_effect=lambda func: func())
        await self.poll(tv, info, raw_cec, inputs)
        self.assertEqual(self.player.source, "HDMI 1")
        self.assertEqual(self.player.app_name, "HDMI 1")
        self.assertEqual(self.player.app_id, "com.tcl.tv")
        self.assertEqual(self.player.media_title, "PlayStation 5")
        self.assertEqual(self.player.media_artist, "HDMI 1")
        self.assertEqual(self.player.extra_state_attributes["hdmi_device"], "PlayStation 5")
        self.assertEqual(self.player.extra_state_attributes["artwork_type"], "hdmi_logo")
        self.assertTrue(self.player.extra_state_attributes["hdmi_ports"]["1"]["active"])
        await self.poll(_ACTIVE, _SESSION.partition(coord._CEC_MARKER)[0] + coord._CEC_MARKER + "\n" + cec)
        self.assertEqual(self.player.app_name, "Netflix")
        self.assertEqual(self.player.media_title, "Episode")
        self.assertFalse(self.player.extra_state_attributes["hdmi_ports"]["1"]["active"])
        self.assertNotIn("hdmi_device", self.player.extra_state_attributes)

    async def test_activity_logos_preserve_original_names_order_and_service(self):
        await self.poll(_ACTIVE, _INFO, _SESSION)
        self.entry.runtime_data = self.tv
        self.hass.data = {}
        remotes = []
        await remote.async_setup_entry(self.hass, self.entry, remotes.extend)
        self.assertEqual(remotes[0].extra_state_attributes, {})
        self.hass.data[remote.DATA_MORE_INFO] = "wohnzimmer-adb-more-info"
        await remote.async_setup_entry(self.hass, self.entry, remotes.extend)
        control = remotes[1]
        self.assertEqual(control.activity_list, ["Netflix", "Live-TV"])
        self.assertEqual(control.current_activity, "Netflix")
        attrs = control.extra_state_attributes
        self.assertEqual(attrs["custom_ui_more_info"], "wohnzimmer-adb-activities")
        self.assertEqual(attrs["activity_icons"], {
            "Netflix": "/wohnzimmer_adb/app-icons-v1/netflix.png",
            "Live-TV": "/wohnzimmer_adb/app-icons-v1/live-tv.png",
        })
        self.assertIn("activity_icons", control._unrecorded_attributes)
        self.tv.source = AsyncMock()
        await control.async_turn_on(activity="Live-TV")
        self.tv.source.assert_awaited_once_with("Live-TV")
        self.tv.data.update(app="HBO Max", app_id="com.wbd.stream")
        self.assertEqual(control.extra_state_attributes["activity_icons"]["HBO Max"],
                         "/wohnzimmer_adb/app-icons-v1/hbo-max.png")
        self.assertNotIn("HBO Max", control.activity_list)
        self.tv.data.update(app="Other", app_id="unknown.example")
        self.assertEqual(control.extra_state_attributes["activity_icons"], attrs["activity_icons"])

    async def test_commands_use_own_connection(self):
        await self.poll(_ACTIVE, _INFO, _SESSION)
        self.shell.reset_mock()
        await self.tv.key("UP")
        await self.tv.key("CENTER", hold=1)
        await self.tv.key("MUTE")
        await self.player.async_volume_down()
        await self.player.async_volume_up()
        await self.player.async_set_volume_level(0.32)
        await self.player.async_select_source("HDMI 1")
        await self.player.async_turn_off()
        await self.player.async_turn_on()
        self.assertEqual([x.args[0] for x in self.shell.await_args_list], [
            "input keyevent 19", "input keyevent --longpress 23", "input keyevent 164",
            "input keyevent 25", "input keyevent 24", "cmd media_session volume --stream 3 --set 32",
            "input keyevent 243", "input keyevent 223", "input keyevent 224",
        ])
        self.hass.services.async_call.assert_not_called()

    async def test_app_tiles_open_the_advertised_tv_and_standard_activities(self):
        info = (_INFO + "package:com.example.demoPlayer\npackage:com.hidden.service\n"
                "__ATV_LEANBACK__\ncom.netflix.ninja/.Home\n"
                "__ATV_LAUNCHER__\ncom.example.demoPlayer/.Main$TV\n")
        await self.poll(_ACTIVE, info, _SESSION)
        attrs = self.player.extra_state_attributes
        self.assertIn("launchable_apps", self.player._unrecorded_attributes)
        self.assertEqual(attrs["launchable_apps"], [
            {"package": "com.netflix.ninja", "name": "Netflix",
             "icon": "/wohnzimmer_adb/app-icons-v1/netflix.png"},
            {"package": "com.example.demoPlayer", "name": "Demo Player", "icon": None},
        ])
        self.assertEqual(self.shell.await_count, 3)
        for app, category, activity in zip(
            attrs["launchable_apps"], ("LEANBACK_LAUNCHER", "LAUNCHER"), (".Home", ".Main$TV")
        ):
            await self.player.async_select_source(app["package"])
            self.shell.assert_awaited_with("am start --user current -a android.intent.action.MAIN "
                                           f"-c android.intent.category.{category} "
                                           f"-n '{app['package']}/{activity}'")
        self.shell.return_value = "Error: Activity not started, unable to resolve Intent"
        with self.assertRaises(RuntimeError):
            await self.player.async_select_source("com.netflix.ninja")
        self.hass.services.async_call.assert_not_called()

    async def test_default_home_and_setup_services(self):
        info = (_INFO + "package:com.gathin.tvhome\npackage:org.droidtv.devicesetup\n"
                "__ATV_LEANBACK__\ncom.gathin.tvhome/.Main\norg.droidtv.devicesetup/.Start\n"
                "__ATV_HOME__\ncom.gathin.tvhome/.Main\n")
        await self.poll(_ACTIVE, info, "")
        tiles = self.player.extra_state_attributes["launchable_apps"]
        self.assertEqual([app["name"] for app in tiles], ["Luma Dock"])
        await self.player.async_select_source("com.gathin.tvhome")
        self.shell.assert_awaited_with("input keyevent 3")

    async def test_fire_tv_home_and_legacy_package_fallback(self):
        info = (_INFO + "package:com.amazon.tv.launcher\npackage:com.amazon.firetv.youtube\n"
                "package:com.amazon.tv.forcedotaupdater.v2\npackage:com.unknown.daemon\n")
        await self.poll(_ACTIVE.replace("com.netflix.ninja", "com.amazon.tv.launcher"), info, "")
        self.assertEqual(self.player.app_name, "Fire TV")
        self.assertEqual(self.player.source, "Fire TV")
        self.assertEqual(self.player.media_image_local, "/wohnzimmer_adb/app-icons-v1/fire-tv.png")
        tiles = self.player.extra_state_attributes["launchable_apps"]
        self.assertEqual({t["name"] for t in tiles}, {"Netflix", "Live-TV", "Fire TV", "YouTube"})
        await self.player.async_select_source("com.amazon.tv.launcher")
        self.shell.assert_awaited_with("input keyevent 3")
        await self.poll(_ACTIVE.replace("com.netflix.ninja", "com.amazon.tv.forcedotaupdater.v2"), "", "")
        self.assertEqual(self.player.app_name, "Fire TV · Systemupdate")

    async def test_safe_sources(self):
        await self.poll(_ACTIVE, _INFO, _SESSION)
        await self.tv.source("Netflix")
        self.assertIn("monkey -p com.netflix.ninja ", self.shell.await_args.args[0])
        await self.tv.source("!com.netflix.ninja")
        self.shell.assert_awaited_with("am force-stop com.netflix.ninja")
        uri = "content://android.media.tv/passthrough/org.example.input%2F.Service%2FHDMI1234"
        await self.tv.source(uri)
        self.shell.assert_awaited_with(f"am start -a android.intent.action.VIEW -d '{uri}'")
        self.shell.reset_mock()
        for bad in ("!org.droidtv.playtv", "!!com.netflix.ninja", "other.missing",
                    "com.netflix.ninja; id", uri + "'; id", uri + "%0a", uri + "?x=y"):
            with self.assertRaises(ValueError):
                await self.tv.source(bad)
        self.shell.assert_not_called()

    async def test_absolute_mute_checks_current_state(self):
        self.shell.side_effect = [_ACTIVE, "", _ACTIVE, ""]
        await self.player.async_mute_volume(True)
        await self.player.async_mute_volume(False)
        self.assertEqual(sum(call.args[0] == "input keyevent 164"
                             for call in self.shell.await_args_list), 1)
        with self.assertRaises(RuntimeError):
            await self.player.async_mute_volume(True)

    async def test_connection_loss_does_not_repeat_commands_or_leak_data(self):
        await self.poll(_ACTIVE, _INFO, _SESSION)
        boot = self.tv.data["diagnostics"]["boot_time"]
        stamp = self.tv.data["diagnostics"]["last_updated"]
        self.client.connected = False
        await self.poll(coord.ADBError("cannot_connect"))
        self.assertFalse(self.tv.data["available"])
        self.assertIsNone(self.player.media_title)
        self.assertFalse(self.tv.data["diagnostics"]["connected"])
        self.assertEqual(self.tv.data["diagnostics"]["model"], "TV")
        self.assertEqual(self.tv.data["diagnostics"]["boot_time"], boot)
        self.assertNotIn("launchable_apps", self.tv.data["diagnostics"])
        self.assertIsNone(self.player.volume_level)
        await self.poll()
        self.assertEqual(self.shell.await_count, 4)
        self.assertEqual(self.tv.data["diagnostics"]["last_updated"], stamp)
        self.tv.direct._retry_after = 0
        self.client.connected = True
        await self.poll(_ACTIVE, _SESSION)
        self.assertEqual(self.player.media_title, "Episode")

    async def test_blank_poll_does_not_advance_last_reading(self):
        await self.poll(_ACTIVE, _INFO, _SESSION)
        first = self.tv.data["diagnostics"]
        await self.poll("Permission denied", "")
        self.assertIsNone(self.tv.direct.snapshot.get("sampled_at"))
        self.client.connected = False
        await self.poll(coord.ADBError("cannot_connect"))
        self.assertEqual(self.tv.data["diagnostics"]["last_updated"], first["last_updated"])

    async def test_standalone_conflict_and_unload(self):
        self.stock.append(SimpleNamespace(data={"host": "TV.local", "port": 5555}))
        await self.poll()
        self.client.close.assert_awaited_once()
        self.shell.assert_not_called()
        self.stock.clear()
        await self.tv.direct.close()
        with self.assertRaises(RuntimeError):
            await self.tv.key("HOME")
        self.shell.assert_not_called()

    async def test_wake_only_on_explicit_turn_on_when_offline(self):
        wake = AsyncMock()
        self.tv.direct.mac = "02:00:00:00:00:01"
        self.shell.side_effect = coord.ADBError("cannot_connect")
        with patch.dict(self.tv.direct.power.__func__.__globals__, {"async_wake": wake}):
            with self.assertRaises(RuntimeError):
                await self.player.async_turn_off()
            wake.assert_not_called()
            await self.player.async_turn_on()
            wake.assert_awaited_once_with(self.hass, self.tv.direct.mac)
            self.shell.side_effect = coord.ADBError("not_authorized")
            with self.assertRaises(RuntimeError):
                await self.player.async_turn_on()
            self.assertEqual(wake.await_count, 1)

    async def test_configured_audio_has_no_implicit_fallback(self):
        self.entry.data.update(audio_player="media_player.external")
        tv = coord.TVCoordinator(self.hass, self.entry)
        tv.direct.client = self.client
        with self.assertRaises(RuntimeError):
            await tv.key("VOLUME_DOWN")
        self.shell.assert_not_called()
        self.hass.states["media_player.external"] = SimpleNamespace(
            state="playing", attributes={"volume_level": 0.44}
        )
        self.assertEqual(tv.audio["volume_level"], 0.44)
        await tv.key("VOLUME_UP")
        self.hass.services.async_call.assert_awaited_once()
        self.shell.assert_not_called()
