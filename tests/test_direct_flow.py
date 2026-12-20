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
        EntitySelector=dict, EntitySelectorConfig=dict
    )
    with patch.dict(sys.modules, modules):
        return importlib.import_module("flow_test.config_flow")


flow = _load()
DIRECT = {"host": "TV.Example.", "port": 5555, "name": " TV "}


def entity(platform, entity_id, uid):
    return SimpleNamespace(platform=platform, entity_id=entity_id, id=uid, disabled_by=None)


class DirectFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tv = flow.TVFlow()
        self.entry = SimpleNamespace(
            title="TV", unique_id="original", data={
                "name": "TV", "adb_entry": "androidtv", "adb_player": "media_player.tv",
                "tv_remote": "remote.tv", "audio_player": "media_player.old",
                "audio_player_registry_id": "sound", "tv_player": "media_player.panel",
            },
        )
        records = [
            entity("androidtv", "media_player.tv", "adb"),
            entity("androidtv_remote", "media_player.remote", "remote"),
            entity("sonos", "media_player.sound", "sound"),
            entity("philips_js", "media_player.panel", "panel"),
            entity("wohnzimmer_adb", "media_player.self", "loop"),
        ]
        self.items = {key: item for item in records for key in (item.id, item.entity_id)}
        self.stock = []
        self.tv.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=Mock(return_value=self.stock)),
            registry=SimpleNamespace(
                async_get=self.items.get, entities={e.entity_id: e for e in records}
            ),
        )
        self.tv.context = {}
        self.tv._async_current_entries = Mock(return_value=[])
        self.tv._async_in_progress = Mock(return_value=[])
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

    async def test_one_step_standalone_setup(self):
        form = await self.tv.async_step_user()
        self.assertEqual(form["step_id"], "user")
        schema, suggested = form["data_schema"]
        self.assertEqual(list(schema), [
            "name", "host", "port", "wake_mac", "tv_player", "audio_player",
        ])
        self.assertEqual(suggested, {})
        for key in ("tv_player", "audio_player"):
            self.assertCountEqual(schema[key]["exclude_entities"], [
                "media_player.tv", "media_player.remote", "media_player.self",
            ])
        result = await self.tv.async_step_user({**DIRECT, "wake_mac": "02-00-00-00-00-0b"})
        self.assertEqual(result["title"], "TV")
        self.assertEqual(result["data"], {
            "host": "tv.example", "name": "TV", "port": 5555, "mode": "direct",
            "wake_mac": "02:00:00:00:00:0B",
        })
        self.factory.assert_called_once_with(self.tv.hass, "tv.example", 5555)
        self.probe.connect.assert_awaited_once()
        self.probe.close.assert_awaited_once()

    async def test_convert_old_entry_without_importing_old_connection(self):
        self.tv._async_current_entries.return_value = [self.entry]
        form = await self.tv.async_step_reconfigure()
        self.assertEqual(form["step_id"], "reconfigure")
        suggested = form["data_schema"][1]
        self.assertEqual(suggested, {
            "name": "TV", "audio_player": "media_player.sound", "tv_player": "media_player.panel"
        })
        result = await self.tv.async_step_reconfigure({**DIRECT, **suggested})
        data = result["data"]
        self.assertEqual(data["mode"], "direct")
        for key in ("adb_entry", "tv_remote", "adb_player", "use_ha_key", "legacy"):
            self.assertNotIn(key, data)
        self.assertEqual(data["audio_player_registry_id"], "sound")
        self.assertEqual(data["tv_player_registry_id"], "panel")
        self.tv.async_update_reload_and_abort.assert_called_once_with(
            self.entry, title="TV", data=data
        )
        self.probe.connect.assert_awaited_once()
        self.tv.async_set_unique_id.assert_not_awaited()
        self.tv.async_create_entry.assert_not_called()

    async def test_existing_endpoint_keeps_key_and_never_opens_duplicate_socket(self):
        self.entry.data = {
            **DIRECT, "mode": "direct", "host": "tv.example", "use_ha_key": True,
            "legacy": {"tv_remote": "remote.tv"}, "wake_mac": "02:00:00:00:00:0B",
        }
        self.tv._async_current_entries.return_value = [self.entry]
        suggested = (await self.tv.async_step_reconfigure())["data_schema"][1]
        self.assertEqual(suggested, {
            "name": "TV", "host": "tv.example", "port": 5555, "wake_mac": "02:00:00:00:00:0B"
        })
        updated = await self.tv.async_step_reconfigure(DIRECT)
        self.assertTrue(updated["data"]["use_ha_key"])
        self.assertNotIn("legacy", updated["data"])
        self.assertNotIn("wake_mac", updated["data"])
        self.factory.assert_not_called()
        changed = await self.tv.async_step_reconfigure({**DIRECT, "host": "new.example"})
        self.assertNotIn("use_ha_key", changed["data"])
        self.factory.assert_called_once_with(self.tv.hass, "new.example", 5555)

    async def test_conflict_guard(self):
        self.stock.append(SimpleNamespace(data={"host": "tv.example", "port": 5555}))
        result = await self.tv.async_step_user(DIRECT)
        self.assertEqual(result["errors"]["base"], "adb_in_use")
        self.tv.hass.config_entries.async_entries.assert_called_once_with(
            "androidtv", include_ignore=False, include_disabled=False
        )
        self.factory.assert_not_called()

    async def test_duplicate_address_rejected_before_probe(self):
        self.entry.data = {**DIRECT, "mode": "direct", "host": "tv.example"}
        self.tv._async_current_entries.return_value = [self.entry]
        self.assertEqual((await self.tv.async_step_user(DIRECT))["reason"], "already_configured")
        self.tv._async_current_entries.return_value = []
        self.tv._async_in_progress.return_value = [{"flow_id": "earlier"}]
        result = await self.tv.async_step_user(DIRECT)
        self.assertEqual(result["reason"], "already_in_progress")
        self.tv._async_in_progress.assert_called_once_with(
            include_uninitialized=True, match_context={"adb_endpoint": "[tv.example]:5555"}
        )
        self.factory.assert_not_called()

    async def test_failed_probe_always_closes_and_keeps_old_configuration(self):
        for reason in ("not_authorized", "cannot_connect", "key_error"):
            self.probe.connect.side_effect = flow.ADBError(reason)
            form = await self.tv.async_step_reconfigure(DIRECT)
            self.assertEqual(form["errors"]["base"], reason)
            self.assertEqual(form["data_schema"][1], DIRECT)
            self.assertNotIn("adb_endpoint", self.tv.context)
        self.assertEqual(self.probe.close.await_count, 3)
        self.tv.async_update_reload_and_abort.assert_not_called()

    async def test_invalid_inputs_never_connect(self):
        for field, value in (
            ("name", " "), ("host", "http://tv/path"), ("host", "999.1.1.1"),
            ("wake_mac", "ff:ff:ff:ff:ff:ff"), ("wake_mac", "not a mac"),
            ("audio_player", "media_player.self"), ("tv_player", "media_player.tv"),
            ("tv_player", "media_player.remote"), ("audio_player", "media_player.remote"),
        ):
            result = await self.tv.async_step_user({**DIRECT, field: value})
            self.assertIn(field, result["errors"])
        self.factory.assert_not_called()
