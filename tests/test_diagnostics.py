"""Verify the optional diagnostics alongside the existing HA entity contracts."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_controls import sensor


class Diagnostics(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        self.diagnostics = {
            "connected": True,
            "last_connected": self.now,
            "manufacturer": "Example",
            "model": "Android TV",
            "android_version": "14",
            "network": "eth0",
            "uptime": 900.25,
            "packages": ("com.example.app", "com.example.tv"),
        }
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
        self.assertEqual(len(self.entities), 8)
        for key in ("manufacturer", "model", "android_version", "network"):
            item = self.entities[key]
            self.assertTrue(item.available)
            self.assertEqual(item._attr_entity_category, "diagnostic")
            self.assertEqual(item._attr_unique_id, f"tv_adb_{key}")
            self.assertEqual(item.native_value, self.diagnostics[key])
        self.assertEqual(self.entities["connected"].native_value, "Verbunden")
        self.assertEqual(self.entities["last_connected"]._attr_device_class, "timestamp")

    def test_offline_preserves_connection_status_without_stale_values(self):
        self.tv.data["available"] = False
        self.diagnostics["connected"] = False
        status = self.entities["connected"]
        self.assertTrue(status.available)
        self.assertEqual(status.native_value, "Getrennt")
        self.assertEqual(status.extra_state_attributes, {"connected": False})
        self.assertTrue(self.entities["last_connected"].available)
        self.assertEqual(self.entities["last_connected"].native_value, self.now)
        self.assertIsNone(self.entities["uptime"].native_value)
        self.assertIsNone(self.entities["packages"].extra_state_attributes)
        self.tv.data["available"] = True  # A Wake-on-LAN target can still be available.
        self.assertFalse(self.entities["uptime"].available)
        self.assertIsNone(self.entities["network"].native_value)

    def test_first_connection_pending(self):
        self.tv.data = {"available": False, "diagnostics": {"connected": False}}
        self.assertEqual(self.entities["connected"].native_value, "Getrennt")
        self.assertIsNone(self.entities["last_connected"].native_value)
        self.assertIsNone(self.entities["packages"].native_value)

    def test_stable_boot_time_and_reboot(self):
        boot = self.entities["uptime"]
        expected = self.now - timedelta(seconds=900.25)
        with patch.object(sensor.dt_util, "utcnow", return_value=self.now) as clock:
            self.assertEqual(boot.native_value, expected)
            clock.return_value += timedelta(seconds=3)
            self.assertEqual(boot.native_value, expected)
        self.diagnostics.update(sampled_at=self.now + timedelta(seconds=10), uptime=910.25)
        self.assertEqual(boot.native_value, expected)
        self.diagnostics.update(sampled_at=self.now + timedelta(seconds=35), uptime=5)
        self.assertEqual(boot.native_value, self.now + timedelta(seconds=30))
        self.diagnostics["uptime"] = None
        self.assertIsNone(boot.native_value)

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
