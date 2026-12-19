"""Expose session information as individual states for dashboard and automation use."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback

from .coordinator import TVEntity

PARALLEL_UPDATES = 0
_POWER = {
    "on": "Eingeschaltet", "standby": "Standby", "turning_on": "Wird eingeschaltet",
    "turning_off": "Wechselt in Standby",
}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        TVSensor(entry.runtime_data, "app", "App", "mdi:apps"),
        TVSensor(entry.runtime_data, "source", "Aktive Quelle", "mdi:video-input-hdmi"),
        TVSensor(entry.runtime_data, "hdmi_device", "HDMI-Gerät", "mdi:devices"),
        TVSensor(entry.runtime_data, "hdmi_power", "HDMI-Gerätestatus", "mdi:power"),
        TVSensor(entry.runtime_data, "hdmi_audio_device", "HDMI-Audioausgabe", "mdi:soundbar"),
        TVSensor(entry.runtime_data, "title", "Medientitel", "mdi:movie-open-outline"),
        TVSensor(entry.runtime_data, "subtitle", "Untertitel", "mdi:subtitles-outline"),
        TVSensor(entry.runtime_data, "state", "MediaSession", "mdi:play-circle-outline"),
    ])
    known = set()

    @callback
    def discover_ports():
        # ADB can become ready after the integration has already loaded.
        ports = entry.runtime_data.data.get("hdmi", {}).get("hdmi_ports", {})
        added = sorted(set(ports) - known, key=int)
        if added:
            known.update(added)
            async_add_entities([HDMIPort(entry.runtime_data, port) for port in added])

    entry.async_on_unload(entry.runtime_data.async_add_listener(discover_ports))
    discover_ports()


class HDMIPort(TVEntity, SensorEntity):
    """A stable sensor for each physical input, even if its device changes."""

    _attr_icon = "mdi:video-input-hdmi"

    def __init__(self, coordinator, port):
        super().__init__(coordinator, f"hdmi_port_{port}")
        self._port = port
        self._attr_name = f"HDMI {port}"

    @property
    def info(self):
        return self.coordinator.data.get("hdmi", {}).get("hdmi_ports", {}).get(self._port)

    @property
    def available(self):
        return super().available and self.info is not None

    @property
    def native_value(self):
        info = self.info
        if info is None:
            return None
        if self.coordinator.data["hdmi"].get("hdmi_cec_enabled") is False:
            return "CEC deaktiviert"
        if info.get("name"):
            return info["name"]
        if info.get("device_type"):
            return "CEC-Gerät ohne Namen"
        return "Kein CEC-Gerät erkannt"

    @property
    def extra_state_attributes(self):
        return {"port": int(self._port), **(self.info or {})}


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
        details = data.get("hdmi", {})
        if self._key == "hdmi_power":
            return _POWER.get(details.get("hdmi_power"))
        if self._key in ("hdmi_device", "hdmi_audio_device"):
            return details.get(self._key)
        if details.get("hdmi_device"):
            if self._key == "title":
                return details["hdmi_device"]
            if self._key == "subtitle":
                return data.get("hdmi_input")
        if self._key == "state":
            return data["session"].get("state", data["status"])
        return data["session"].get(self._key)
