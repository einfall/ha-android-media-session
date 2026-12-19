"""Remote platform. Only known key names are accepted."""

import asyncio

from homeassistant.components.remote import RemoteEntity, RemoteEntityFeature
from homeassistant.exceptions import ServiceValidationError

from .const import ALIASES, COMMANDS
from .coordinator import TVEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([TVRemote(entry.runtime_data, "remote")])


class TVRemote(TVEntity, RemoteEntity):
    """TV keys, repeats, long presses and app activities."""

    _attr_supported_features = RemoteEntityFeature.ACTIVITY

    @property
    def is_on(self):
        return self.coordinator.data["on"]

    @property
    def current_activity(self):
        return self.coordinator.data.get("app")

    @property
    def activity_list(self):
        return list(self.coordinator.apps)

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
