"""Remote platform. Only known key names are accepted."""

import asyncio

from homeassistant.components.remote import RemoteEntity, RemoteEntityFeature
from homeassistant.exceptions import ServiceValidationError

from .app_logo import icon_url, package_icon
from .const import ALIASES, APPS, COMMANDS, DATA_MORE_INFO
from .coordinator import TVEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    remote = TVRemote(entry.runtime_data, "remote")
    if hass.data.get(DATA_MORE_INFO):
        remote.more_info = "wohnzimmer-adb-activities"
    async_add_entities([remote])


class TVRemote(TVEntity, RemoteEntity):
    """TV keys, repeats, long presses and app activities."""

    _attr_supported_features = RemoteEntityFeature.ACTIVITY
    more_info: str | None = None
    _unrecorded_attributes = getattr(RemoteEntity, "_unrecorded_attributes", frozenset()) | frozenset(
        {"activity_icons", "custom_ui_more_info"}
    )

    @property
    def is_on(self):
        return self.coordinator.data["on"]

    @property
    def current_activity(self):
        return self.coordinator.data.get("app")

    @property
    def activity_list(self):
        return list(self.coordinator.apps)

    @property
    def extra_state_attributes(self):
        """Keep the original activity strings for services and automations."""
        if not self.more_info:
            return {}
        icons = {}
        for package, label in APPS.items():
            if label in self.coordinator.apps and (url := package_icon(package)):
                icons.setdefault(label, url)
        # A foreground app can be known to the icon catalogue without being
        # one of the remote's selectable activities.
        if self.current_activity and (url := icon_url(self.coordinator.data)):
            icons[self.current_activity] = url
        return {"custom_ui_more_info": self.more_info, "activity_icons": icons}

    async def async_turn_on(self, **kwargs):
        if not self.is_on:
            await self.coordinator.power(True)
        if activity := kwargs.get("activity"):
            await self.coordinator.source(activity)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.power(False)

    async def async_send_command(self, command, **kwargs):
        keys = [k.strip().upper().removeprefix("KEYCODE_") for k in command]
        keys = [ALIASES.get(k, k) for k in keys]
        repeats = int(kwargs.get("num_repeats", 1))
        delay = float(kwargs.get("delay_secs", 0.25))
        hold = float(kwargs.get("hold_secs", 0))
        if not keys or any(key not in COMMANDS for key in keys):
            raise ServiceValidationError("Unbekannte Fernbedienungstaste.")
        if not 1 <= repeats * len(keys) <= 50 or not 0 <= hold <= 5 or not 0 <= delay <= 10:
            raise ServiceValidationError("Ungültige Anzahl, Tastendauer oder Pause.")
        async with self.coordinator.lock:
            for index, key in enumerate(keys * repeats):
                if index and delay:
                    await asyncio.sleep(delay)
                await self.coordinator.key(key, hold)
