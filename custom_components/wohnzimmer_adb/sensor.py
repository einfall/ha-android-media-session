"""Expose session information as individual states for dashboard and automation use."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .app_logo import icon_url
from .coordinator import TVEntity
from .diagnostic_cache import system_label

PARALLEL_UPDATES = 0
_POWER = {
    "on": "Eingeschaltet", "standby": "Standby", "turning_on": "Wird eingeschaltet",
    "turning_off": "Wechselt in Standby",
}
_DIAGNOSTICS = (
    ("connected", "ADB-Verbindung", "mdi:connection"),
    ("last_connected", "Letzte ADB-Verbindung", "mdi:clock-check-outline"),
    ("last_updated", "Letzte Aktualisierung", "mdi:clock-outline"),
    ("manufacturer", "Hersteller", "mdi:factory"),
    ("model", "Modell", "mdi:television"),
    ("tv_system", "TV-System", "mdi:television-classic"),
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
        # Preserve numeric Android version states and IDs for existing automations.
        self._attr_entity_registry_visible_default = key != "android_version"
        if key == "last_connected":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key == "uptime":
            # HA's uptime class suppresses small differences in poll latency.
            self._attr_device_class = getattr(
                SensorDeviceClass, "UPTIME", SensorDeviceClass.TIMESTAMP
            )
            self._attr_uptime_drift_tolerance = 10

    @property
    def diagnostics(self):
        return (self.coordinator.data or {}).get("diagnostics", {})

    @property
    def available(self):
        # An unknown fact has not been observed yet. Only the optional live
        # package list requires a connection. Media entities keep their own rules.
        return self._key != "packages" or self.diagnostics.get("connected") is True

    @property
    def native_value(self):
        data = self.diagnostics
        value = data.get(self._key)
        if self._key == "connected":
            return "Verbunden" if value else "Getrennt"
        if self._key == "tv_system":
            return system_label(data)
        if self._key == "uptime":
            return data.get("boot_time")
        if not self.available or value is None:
            return None
        if self._key == "last_updated":
            # HA renders timestamp-class states as relative time on the device page.
            return dt_util.as_local(value).strftime("%d.%m.%Y %H:%M:%S")
        if self._key == "packages":
            return len(value)
        return value

    @property
    def extra_state_attributes(self):
        if self._key == "connected":
            return {"connected": bool(self.diagnostics.get("connected"))}
        if self._key == "packages":
            packages = self.diagnostics.get("packages") if self.available else None
            return {"packages": list(packages)} if packages is not None else None
        data = self.diagnostics
        attrs = {"cached": not data.get("connected")} if data.get("last_updated") else {}
        if self._key == "last_updated" and (stamp := data.get("last_updated")):
            attrs["timestamp"] = stamp.isoformat()
        if self._key == "tv_system":
            attrs.update({key: data[key] for key in ("tv_system", "android_version", "fire_os_version")
                          if data.get(key)})
        return attrs or None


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
