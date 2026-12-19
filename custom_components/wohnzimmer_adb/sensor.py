"""Expose session information as individual states for dashboard and automation use."""

from homeassistant.components.sensor import SensorEntity

from .coordinator import TVEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        TVSensor(entry.runtime_data, "app", "App", "mdi:apps"),
        TVSensor(entry.runtime_data, "source", "Aktive Quelle", "mdi:video-input-hdmi"),
        TVSensor(entry.runtime_data, "title", "Medientitel", "mdi:movie-open-outline"),
        TVSensor(entry.runtime_data, "subtitle", "Untertitel", "mdi:subtitles-outline"),
        TVSensor(entry.runtime_data, "state", "MediaSession", "mdi:play-circle-outline"),
    ])


class TVSensor(TVEntity, SensorEntity):
    """No invented titles or stale values when the TV turns off."""

    def __init__(self, coordinator, key, name, icon):
        super().__init__(coordinator, key)
        self._key = key
        self._attr_name = name
        self._attr_icon = icon

    @property
    def native_value(self):
        data = self.coordinator.data
        if self._key in ("app", "source"):
            return data.get(self._key)
        if self._key == "state":
            return data["session"].get("state", data["status"])
        return data["session"].get(self._key)
