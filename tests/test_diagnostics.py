"""Verify the optional diagnostics alongside the existing HA entity contracts."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_controls import coord, sensor


class Diagnostics(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        self.raw = {
            "connected": True,
            "last_connected": self.now,
            "sampled_at": self.now,
            "manufacturer": "Example",
            "model": "Android TV",
            "tv_system": "Google TV",
            "android_version": "14",
            "network": "eth0",
            "uptime": 900.25,
            "packages": ("com.example.app", "com.example.tv"),
            "launchable_apps": [{"name": "Example"}],
        }
        self.cache = coord.DiagnosticCache()
        self.store = AsyncMock()
        self.store.async_load.return_value = None
        await self.cache.async_load(self.store, "tv.local", 5555)
        self.diagnostics = await self.cache.async_update(self.raw, True)
        entry = SimpleNamespace(
            data={"mode": "direct"}, unique_id="tv", title="TV", async_on_unload=Mock()
        )
        self.tv = entry.runtime_data = SimpleNamespace(
            entry=entry,
            data={"available": True, "on": False, "diagnostics": self.diagnostics},
            async_add_listener=Mock(),
        )
        entities = []
        await sensor.async_setup_entry(None, entry, entities.extend)
        self.entities = {
            item._key: item for item in entities if isinstance(item, sensor.ADBDiagnostic)
        }

    def test_device_facts_in_standby(self):
        self.assertEqual(len(self.entities), 10)
        for key in ("manufacturer", "model", "android_version", "network"):
            item = self.entities[key]
            self.assertTrue(item.available)
            self.assertEqual(item._attr_entity_category, "diagnostic")
            self.assertEqual(item._attr_unique_id, f"tv_adb_{key}")
            self.assertEqual(item.native_value, self.diagnostics[key])
        self.assertEqual(self.entities["connected"].native_value, "Verbunden")
        self.assertEqual(self.entities["last_connected"]._attr_device_class, "timestamp")
        self.assertEqual(self.entities["tv_system"].native_value, "Google TV (Android 14)")
        self.assertFalse(self.entities["android_version"]._attr_entity_registry_visible_default)
        update = self.entities["last_updated"]
        zone = timezone(timedelta(hours=1))
        with patch.object(sensor.dt_util, "as_local", lambda dt: dt.astimezone(zone), create=True):
            self.assertEqual(update.native_value, "20.12.2026 11:00:00")
        self.assertEqual(update.extra_state_attributes["timestamp"], self.now.isoformat())

    def test_system_and_version_fallbacks(self):
        display = self.entities["tv_system"]
        self.diagnostics["tv_system"] = "Android TV"
        self.assertEqual(display.native_value, "Android TV 14")
        self.diagnostics.update(tv_system="Fire TV", android_version="9")
        self.assertEqual(display.native_value, "Fire TV (Android 9)")
        self.diagnostics["fire_os_version"] = "7.7.1.3"
        self.assertEqual(display.native_value, "Fire TV (Fire OS 7.7.1.3)")
        del self.diagnostics["tv_system"]
        self.assertEqual(display.native_value, "Android 9")

    async def test_offline_preserves_only_diagnostic_values(self):
        self.tv.data["available"] = False
        self.tv.data["diagnostics"] = await self.cache.async_update({}, False)
        status = self.entities["connected"]
        self.assertTrue(status.available)
        self.assertEqual(status.native_value, "Getrennt")
        self.assertEqual(status.extra_state_attributes, {"connected": False})
        self.assertTrue(self.entities["last_connected"].available)
        self.assertEqual(self.entities["last_connected"].native_value, self.now)
        self.assertEqual(self.entities["uptime"].native_value, self.now - timedelta(seconds=900.25))
        self.assertTrue(self.entities["model"].extra_state_attributes["cached"])
        self.assertNotIn("launchable_apps", self.tv.data["diagnostics"])
        self.assertIsNone(self.entities["packages"].extra_state_attributes)
        self.tv.data["available"] = True  # A Wake-on-LAN target can still be available.
        self.assertTrue(self.entities["uptime"].available)
        self.assertEqual(self.entities["network"].native_value, "eth0")

    def test_first_connection_pending(self):
        self.tv.data = {"available": False, "diagnostics": {"connected": False}}
        self.assertEqual(self.entities["connected"].native_value, "Getrennt")
        self.assertIsNone(self.entities["last_connected"].native_value)
        self.assertIsNone(self.entities["packages"].native_value)
        self.assertIsNone(self.entities["last_updated"].native_value)
        self.assertIsNone(self.entities["tv_system"].native_value)

    async def test_stable_boot_time_and_reboot(self):
        boot = self.entities["uptime"]
        expected = self.now - timedelta(seconds=900.25)
        self.assertEqual(boot.native_value, expected)
        self.raw.update(sampled_at=self.now + timedelta(seconds=10), uptime=910.09)
        self.tv.data["diagnostics"] = await self.cache.async_update(self.raw, True)
        self.assertEqual(boot.native_value, expected)
        self.raw.update(sampled_at=self.now + timedelta(seconds=35), uptime=5)
        self.tv.data["diagnostics"] = await self.cache.async_update(self.raw, True)
        self.assertEqual(boot.native_value, self.now + timedelta(seconds=30))
        self.raw.update(uptime=None, network=None, model=None)
        self.tv.data["diagnostics"] = await self.cache.async_update(self.raw, True)
        self.assertEqual(boot.native_value, self.now + timedelta(seconds=30))
        self.assertEqual(self.entities["network"].native_value, "eth0")
        self.assertEqual(self.entities["model"].native_value, "Android TV")

    async def test_disconnect_freezes_exact_sample_across_restart(self):
        for seconds in range(10, 100, 10):
            stamp = self.now + timedelta(seconds=seconds)
            self.raw.update(sampled_at=stamp, uptime=900.25 + seconds)
            online = await self.cache.async_update(self.raw, True)
        self.assertEqual(online["last_updated"], self.now + timedelta(minutes=1))
        self.assertEqual(self.store.async_save.await_count, 1)
        self.raw.update(sampled_at=None)
        await self.cache.async_update(self.raw, True)
        offline = await self.cache.async_update({}, False)
        self.assertEqual(offline["last_updated"], stamp)
        self.assertEqual(offline["last_connected"], self.now)
        self.assertEqual(await self.cache.async_update(self.raw, False), offline)
        self.assertEqual(self.store.async_save.await_count, 2)
        record = self.store.async_save.await_args.args[0]
        self.assertNotIn("packages", record["facts"])
        self.assertNotIn("launchable_apps", record["facts"])
        self.assertNotIn("connected", record["facts"])
        self.store.async_load.return_value = record
        cold = coord.DiagnosticCache()
        await cold.async_load(self.store, "tv.local", 5555)
        self.assertEqual(await cold.async_update({}, False), offline)
        later = self.now + timedelta(hours=5)
        self.raw.update(sampled_at=later, last_connected=later, android_version="15")
        new = await cold.async_update(self.raw, True)
        self.assertTrue(new["connected"])
        self.assertEqual(new["android_version"], "15")
        self.assertEqual(new["last_updated"], later)

    async def test_reconfiguration_and_bad_cache(self):
        self.store.async_load.return_value = self.store.async_save.await_args.args[0]
        cold = coord.DiagnosticCache()
        await cold.async_load(self.store, "different.local", 5555)
        self.store.async_remove.assert_awaited_once()
        self.assertNotIn("model", await cold.async_update({}, False))
        self.store.async_load.return_value["facts"]["last_updated"] = "invalid"
        with self.assertLogs("tv_test.diagnostic_cache", level="WARNING"):
            await cold.async_load(self.store, "tv.local", 5555)
        self.assertIsNone((await cold.async_update({}, False))["last_updated"])
        self.assertEqual((await cold.async_update(self.raw, True))["android_version"], "14")

    async def test_checkpoint_and_no_stale_facts_after_device_change(self):
        self.raw.update(sampled_at=self.now + timedelta(minutes=15), uptime=1800.25)
        await self.cache.async_update(self.raw, True)
        self.assertEqual(self.store.async_save.await_count, 2)
        new = await self.cache.async_update(
            {"connected": True, "sampled_at": self.now + timedelta(days=1), "model": "Other TV"},
            True,
        )
        self.assertNotIn("android_version", new)
        self.assertNotIn("boot_time", new)
        self.assertNotIn("network", new)

    def test_package_list_is_opt_in_and_not_recorded(self):
        item = self.entities["packages"]
        self.assertFalse(item._attr_entity_registry_enabled_default)
        self.assertIn("packages", item._unrecorded_attributes)
        self.assertEqual(item.native_value, 2)
        self.assertEqual(item.extra_state_attributes, {"packages": list(self.diagnostics["packages"])})
        self.diagnostics["packages"] = ()
        self.assertEqual(item.native_value, 0)
        del self.diagnostics["packages"]
        self.assertIsNone(item.native_value)
        self.assertIsNone(item.extra_state_attributes)


if __name__ == "__main__":
    unittest.main()
