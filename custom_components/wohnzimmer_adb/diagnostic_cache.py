"""Keep a small, per-TV snapshot of diagnostics, separate from live controls."""

from datetime import datetime, timedelta, timezone
import logging

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_FACTS = ("manufacturer", "model", "android_version", "network", "tv_system",
          "fire_os_version")
_TIMES = ("boot_time", "last_connected", "last_updated")
_CHECKPOINT = timedelta(minutes=15)
_DISPLAY_INTERVAL = timedelta(minutes=1)


def store_key(entry):
    return f"{DOMAIN}.diagnostics.{entry.entry_id}"


def system_label(data):
    """Keep the TV environment distinct from the underlying Android release."""
    system, version = data.get("tv_system"), data.get("android_version")
    if system == "Fire TV" and (fire := data.get("fire_os_version")):
        return f"Fire TV (Fire OS {fire})"
    if not version:
        return system
    if system in ("Fire TV", "Google TV"):
        return f"{system} (Android {version})"
    return f"{system or 'Android'} {version}"


class DiagnosticCache:
    """Never infer power, playback or ADB connectivity from an old reading."""

    def __init__(self):
        self._values = {}
        self._store = None
        self._saved = {}
        self._displayed = None
        self._connected = False

    async def async_load(self, store, host, port):
        """A reconfigured entry may now point to a completely different TV."""
        self._store = store
        self._endpoint = [host, port]
        try:
            record = await store.async_load()
            if not isinstance(record, dict):
                return
            if record.get("endpoint") != self._endpoint:
                await store.async_remove()
                return
            facts = record.get("facts")
            if not isinstance(facts, dict):
                return
            restored = {k: v for k in _FACTS if isinstance(v := facts.get(k), str)
                        and 0 < len(v) <= 128 and v.isprintable()}
            for key in _TIMES:
                if key in facts:
                    value = datetime.fromisoformat(facts[key])
                    if value.tzinfo is None:
                        return
                    restored[key] = value.astimezone(timezone.utc)
            if "last_updated" in restored:
                self._values = restored
                self._saved = restored.copy()
        except (HomeAssistantError, OSError, ValueError, TypeError) as err:
            self._store = None
            _LOGGER.warning("Unable to restore TV diagnostics (%s)", type(err).__name__)

    async def async_save(self):
        """Save only whitelisted facts. Never write apps, images or session data."""
        if not self._store or not self._values or self._values == self._saved:
            return
        snapshot = self._values.copy()
        facts = {k: v.isoformat() if k in _TIMES else v for k, v in snapshot.items()}
        try:
            await self._store.async_save({"endpoint": self._endpoint, "facts": facts})
        except (HomeAssistantError, OSError, ValueError) as err:
            _LOGGER.warning("Unable to save TV diagnostics (%s)", type(err).__name__)
        else:
            self._saved = snapshot

    def _record(self, live, stamp):
        values = self._values
        # Do not mix facts if a replacement TV reuses an address.
        if any(values.get(k) and live.get(k) and live[k] != values[k]
               for k in ("manufacturer", "model")):
            values.clear()
        if live.get("tv_system") and live["tv_system"] != "Fire TV":
            values.pop("fire_os_version", None)
        for key in (*_FACTS, "last_connected"):
            if value := live.get(key):
                values[key] = value
        if (uptime := live.get("uptime")) is not None and 0 <= uptime < 2**31:
            boot = stamp - timedelta(seconds=uptime)
            # ADB latency can shift the estimate, even during the same boot.
            if "boot_time" not in values or abs(boot - values["boot_time"]) > timedelta(seconds=10):
                values["boot_time"] = boot
        values["last_updated"] = stamp

    async def async_update(self, live, sampled):
        """Freeze the last successful sample at disconnect, including its seconds."""
        connected = bool(sampled and live.get("connected"))
        stamp = live.get("sampled_at") if sampled else None
        if stamp is not None:
            self._record(live, stamp)
        latest = self._values.get("last_updated")
        transition = connected != self._connected
        self._connected = connected
        if latest and (not connected or transition or not self._displayed
                       or abs(latest - self._displayed) >= _DISPLAY_INTERVAL):
            self._displayed = latest
        saved = self._saved.get("last_updated")
        if latest and (transition or not saved or abs(latest - saved) >= _CHECKPOINT
                       or any(self._values.get(k) != self._saved.get(k)
                              for k in (*_FACTS, "boot_time", "last_connected"))):
            await self.async_save()
        result = {**self._values, "connected": connected, "last_updated": self._displayed}
        if connected:
            for key in ("packages", "launchable_apps"):
                if key in live:
                    result[key] = live[key]
        return result
