"""Exercise the configuration flow without an HA installation or a real TV."""

import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch


def _load():
    class ConfigFlow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

    modules = {name: ModuleType(name) for name in (
        "probatio", "homeassistant", "homeassistant.helpers", "flow_test",
    )}
    modules["flow_test"].__path__ = [
        str(Path(__file__).resolve().parents[1] / "custom_components" / "wohnzimmer_adb")
    ]
    schema = modules["probatio"]
    schema.Required = schema.Optional = lambda name, **kwargs: name
    schema.Schema = dict
    modules["homeassistant"].config_entries = SimpleNamespace(ConfigFlow=ConfigFlow)
    helpers = modules["homeassistant.helpers"]
    helpers.config_validation = SimpleNamespace(port=int)
    helpers.entity_registry = SimpleNamespace(async_get=lambda hass: hass.registry)
    helpers.selector = SimpleNamespace(
        EntitySelector=dict, EntitySelectorConfig=dict, SelectSelector=dict, SelectSelectorConfig=dict
    )
    with patch.dict(sys.modules, modules):
        return importlib.import_module("flow_test.config_flow")


flow = _load()
DIRECT = {"host": "TV.Example.", "port": 5555, "use_ha_key": False, "name": " TV "}
LEGACY = {"name": "TV", "adb_player": "media_player.tv", "tv_remote": "remote.tv"}


def entity(platform, entity_id, uid):
    return SimpleNamespace(
        platform=platform, entity_id=entity_id, id=uid, disabled_by=None, config_entry_id=platform
    )


class DirectFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tv = flow.TVFlow()
        self.entry = SimpleNamespace(
            title="TV", unique_id="original", data={
                **LEGACY, "adb_entry": "androidtv", "adb_player_registry_id": "adb",
                "tv_remote_registry_id": "remote", "audio_player": "media_player.old",
                "audio_player_registry_id": "sound",
            },
        )
        self.source = SimpleNamespace(data={"host": "tv.example", "port": 5555})
        records = [
            entity("androidtv", "media_player.tv", "adb"),
            entity("androidtv_remote", "remote.tv", "remote"),
            entity("sonos", "media_player.sound", "sound"),
            entity("wohnzimmer_adb", "media_player.self", "loop"),
        ]
        self.items = {key: item for item in records for key in (item.id, item.entity_id)}
        self.stock = []
        self.tv.hass = SimpleNamespace(
            config_entries=SimpleNamespace(
                async_get_entry=lambda key: self.source if key == "androidtv" else None,
                async_entries=Mock(return_value=self.stock),
            ),
            registry=SimpleNamespace(async_get=self.items.get),
        )
        self.tv._async_current_entries = Mock(return_value=[])
        self.tv._get_reconfigure_entry = lambda: self.entry
        self.tv.async_create_entry = Mock(side_effect=lambda **kwargs: kwargs)
        self.tv.async_update_reload_and_abort = Mock(side_effect=lambda entry, **kwargs: kwargs)
        self.tv.async_abort = lambda **kwargs: kwargs
        self.tv.async_show_form = lambda **kwargs: kwargs
        self.tv.add_suggested_values_to_schema = lambda schema, suggested: (schema, suggested)
        self.tv.async_set_unique_id = AsyncMock()
        self.tv._abort_if_unique_id_configured = Mock()
        self.probe = AsyncMock()
        self.factory = Mock(return_value=self.probe)
        stub = patch.object(flow, "DirectADB", self.factory)
        stub.start()
        self.addCleanup(stub.stop)

    async def test_direct_without_any_bridge(self):
        self.assertEqual((await self.tv.async_step_user())["step_id"], "user")
        form = await self.tv.async_step_user({"mode": "direct"})
        self.assertNotIn("adb_player", form["data_schema"][0])
        result = await self.tv.async_step_direct({**DIRECT, "wake_mac": "02-00-00-00-00-0b"})
        self.assertEqual(result["title"], "TV")
        self.assertEqual(result["data"]["mode"], "direct")
        self.assertEqual(result["data"]["wake_mac"], "02:00:00:00:00:0B")
        self.assertNotIn("legacy", result["data"])
        self.factory.assert_called_once_with(self.tv.hass, "tv.example", 5555, use_ha_key=False)
        self.probe.connect.assert_awaited_once()
        self.probe.close.assert_awaited_once()

    async def test_switch_and_restore_with_same_identity(self):
        self.tv._async_current_entries.return_value = [self.entry]
        initial = await self.tv.async_step_reconfigure()
        self.assertEqual(initial["step_id"], "reconfigure")
        form = await self.tv.async_step_reconfigure({"mode": "direct"})
        suggested = form["data_schema"][1]
        self.assertEqual(suggested["host"], "tv.example")
        self.assertEqual(suggested["port"], 5555)
        self.assertTrue(suggested["use_ha_key"])
        self.assertEqual(suggested["audio_player"], "media_player.sound")
        self.items["adb"].disabled_by = "config_entry"
        result = await self.tv.async_step_direct({
            **DIRECT, "use_ha_key": True, "audio_player": "media_player.sound"
        })
        data = result["data"]
        self.assertNotIn("adb_entry", data)
        self.assertNotIn("tv_remote", data)
        self.assertEqual(data["audio_player_registry_id"], "sound")
        self.assertEqual(data["legacy"]["adb_entry"], "androidtv")
        self.assertEqual(data["legacy"]["tv_remote_registry_id"], "remote")
        self.tv.async_update_reload_and_abort.assert_called_once_with(
            self.entry, title="TV", data=data
        )
        self.entry.data = data
        self.factory.reset_mock()
        updated = await self.tv.async_step_direct({**DIRECT, "use_ha_key": True})
        self.assertNotIn("audio_player_registry_id", updated["data"])
        self.entry.data = updated["data"]
        back = await self.tv.async_step_reconfigure({"mode": "legacy"})
        self.assertEqual(back["data_schema"][1]["adb_player"], LEGACY["adb_player"])
        restored = await self.tv.async_step_legacy(LEGACY)
        self.assertEqual(restored["data"]["adb_entry"], "androidtv")
        self.assertEqual(restored["data"]["tv_remote_registry_id"], "remote")
        self.assertNotIn("host", restored["data"])
        self.factory.assert_not_called()
        self.tv.async_set_unique_id.assert_not_awaited()
        self.tv.async_create_entry.assert_not_called()

    async def test_legacy_and_conflict_guard(self):
        self.stock.append(self.source)
        result = await self.tv.async_step_direct(DIRECT)
        self.assertEqual(result["errors"]["base"], "adb_in_use")
        self.tv.hass.config_entries.async_entries.assert_called_once_with(
            "androidtv", include_ignore=False, include_disabled=False
        )
        self.factory.assert_not_called()
        self.assertEqual((await self.tv.async_step_user({"mode": "legacy"}))["step_id"], "legacy")
        legacy = await self.tv.async_step_legacy(LEGACY)
        self.assertEqual(legacy["data"]["adb_entry"], "androidtv")
        self.tv.async_set_unique_id.assert_awaited_once_with("androidtv")

    async def test_duplicate_address_rejected_before_probe(self):
        self.entry.data = {**DIRECT, "mode": "direct", "host": "tv.example"}
        self.tv._async_current_entries.return_value = [self.entry]
        for result in (await self.tv.async_step_direct(DIRECT), await self.tv.async_step_legacy(LEGACY)):
            self.assertEqual(result["reason"], "already_configured")
        self.factory.assert_not_called()

    async def test_failed_probe_always_closes_and_keeps_old_configuration(self):
        await self.tv.async_step_reconfigure({"mode": "direct"})
        for reason in ("not_authorized", "cannot_connect", "key_error"):
            self.probe.connect.side_effect = flow.ADBError(reason)
            form = await self.tv.async_step_direct(DIRECT)
            self.assertEqual(form["errors"]["base"], reason)
            self.assertEqual(form["data_schema"][1], DIRECT)
        self.assertEqual(self.probe.close.await_count, 3)
        self.tv.async_update_reload_and_abort.assert_not_called()

    async def test_invalid_inputs_never_connect(self):
        for field, value in (
            ("name", " "), ("host", "http://tv/path"), ("host", "999.1.1.1"),
            ("wake_mac", "ff:ff:ff:ff:ff:ff"), ("wake_mac", "not a mac"),
            ("audio_player", "media_player.self"), ("tv_player", "media_player.tv"),
        ):
            result = await self.tv.async_step_direct({**DIRECT, field: value})
            self.assertIn(field, result["errors"])
        self.factory.assert_not_called()
