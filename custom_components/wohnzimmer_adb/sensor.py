"""Expose session information as individual states for dashboard and automation use."""

from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .app_logo import icon_url
from .coordinator import TVEntity

PARALLEL_UPDATES = 0
_POWER = {
    "on": "Eingeschaltet", "standby": "Standby", "turning_on": "Wird eingeschaltet",
    "turning_off": "Wechselt in Standby",
}
_DIAGNOSTICS = (
    ("connected", "ADB-Verbindung", "mdi:connection"),
    ("last_connected", "Letzte ADB-Verbindung", "mdi:clock-check-outline"),
    ("manufacturer", "Hersteller", "mdi:factory"),
    ("model", "Modell", "mdi:television"),
    ("android_version", "Android-Version", "mdi:android"),
    ("network", "Netzwerkschnittstelle", "mdi:lan-connect"),
    ("uptime", "Letzter Systemstart", "mdi:restart"),
    ("packages", "Installierte Apps", "mdi:apps"),
)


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
    async_add_entities([
        ADBDiagnostic(entry.runtime_data, *spec) for spec in _DIAGNOSTICS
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


class ADBDiagnostic(TVEntity, SensorEntity):
    """Direct ADB diagnostics remain separate from playback and power state."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"packages"})

    def __init__(self, coordinator, key, name, icon):
        super().__init__(coordinator, f"adb_{key}")
        self._key = key
        self._attr_name = name
        self._attr_icon = icon
        self._attr_entity_registry_enabled_default = key != "packages"
        if key == "last_connected":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key == "uptime":
            # HA's uptime class suppresses small differences in poll latency.
            self._attr_device_class = getattr(
                SensorDeviceClass, "UPTIME", SensorDeviceClass.TIMESTAMP
            )
            self._attr_uptime_drift_tolerance = 10
            self._sample = None
            self._boot_time = None

    @property
    def diagnostics(self):
        return (self.coordinator.data or {}).get("diagnostics", {})

    @property
    def available(self):
        if self._key in ("connected", "last_connected"):
            return True
        return super().available and self.diagnostics.get("connected") is True

    @property
    def native_value(self):
        data = self.diagnostics
        value = data.get(self._key)
        if self._key == "connected":
            return "Verbunden" if value else "Getrennt"
        if self._key == "last_connected":
            return value
        if not self.available or value is None:
            return None
        if self._key == "packages":
            return len(value)
        if self._key == "uptime":
            # Never advance the boot time on unrelated speaker state changes.
            sample = (value, data.get("sampled_at"))
            if self._sample != sample:
                sampled_at = sample[1] or dt_util.utcnow()
                self._boot_time = sampled_at - timedelta(seconds=value)
                self._sample = sample
            return self._boot_time
        return value

    @property
    def extra_state_attributes(self):
        if self._key == "connected":
            return {"connected": bool(self.diagnostics.get("connected"))}
        if self._key == "packages" and self.available:
            packages = self.diagnostics.get("packages")
            if packages is not None:
                return {"packages": list(packages)}
        return None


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
    def entity_picture(self):
        if self._key == "app":
            return icon_url(self.coordinator.data)
        return None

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
