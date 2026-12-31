"""Read and control Android TV over the integration’s own ADB connection."""

import asyncio
from datetime import timedelta
import logging
from pathlib import Path
import re

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .app_logo import display_name
from .cec import CEC_COMMAND, is_fire_tv, parse_cec
from .const import APPS, AUDIO, DOMAIN, KEYS, POLL_COMMAND
from .diagnostic_cache import DiagnosticCache
from .direct import DirectTV
from .hdmi import INPUT_COMMAND, active_hdmi, should_poll
from .itv_cover import ITVArtwork, _picture
from .media_session import parse_media_session
from .transport import ADBError
from .wallpaper_cover import WallpaperCover

_LOGGER = logging.getLogger(__name__)
_OFFLINE = {"unknown", "unavailable"}
_FIELDS = ("tv_player", "audio_player")
_CEC_MARKER = "__ANDROIDTV_CEC_STATE__"
_POLL = f"{POLL_COMMAND}; echo {_CEC_MARKER}; {CEC_COMMAND}"
_PLAYSTATION = re.compile(r"^(?:sony\s+)?(?:playstation|ps\s*[345])(?:[\s®™_-]|$)", re.I)


def _hdmi_data(cec, hdmi):
    """Keep the live TV input authoritative even when CEC remembers a prior route."""
    number = int(hdmi.split()[-1]) if hdmi else None
    ports = {
        str(key): {**item, "active": key == number}
        for key, item in cec.get("ports", {}).items()
    }
    active = ports.get(str(number), {})
    audio = cec.get("audio_device")
    if not audio and cec.get("system_audio") is True:
        audio = "Externes Audiosystem"
    result = {
        "hdmi_ports": ports,
        "hdmi_device": active.get("name"),
        "hdmi_power": active.get("power") if hdmi else None,
        "hdmi_audio_device": audio,
        "hdmi_audio_port": cec.get("audio_port"),
        "hdmi_cec_enabled": cec.get("enabled"),
    }
    for key in ("arc_established", "earc_enabled", "system_audio", "system_audio_muted"):
        result[key] = cec.get(key)
    if hdmi:
        result.update(hdmi_input=hdmi, hdmi_port=number)
    return {k: v for k, v in result.items() if v is not None}


class TVCoordinator(DataUpdateCoordinator):
    """Keep ADB work on one timer, independent of dashboard connections."""

    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=10), always_update=False)
        self.entry = entry
        self.direct = DirectTV(hass, entry.data)
        self.diagnostic_cache = DiagnosticCache()
        self.direct_audio = not entry.data.get("audio_player")
        self.lock = asyncio.Lock()
        self.registry = er.async_get(hass)
        self._timing = None
        self._position = (None, None)
        self.apps = ()
        self.wallpaper_cover = WallpaperCover()
        self.itv = ITVArtwork()
        self.hdmi_logo = None
        self._hdmi_logo_file = None

    async def async_shutdown(self):
        """Release only our own connection on unload or reconfiguration."""
        await super().async_shutdown()
        await self.direct.close()
        await self.diagnostic_cache.async_save()

    async def _update_logo(self, device):
        filename = None
        if _PLAYSTATION.match(device or ""):
            filename = "playstation.png"
        elif is_fire_tv(device or ""):
            filename = "app_icons/fire-tv.png"

        if filename == self._hdmi_logo_file and self.hdmi_logo is not None:
            return
        # Clear the previous device even if reading the new artwork fails.
        self.hdmi_logo = None
        self._hdmi_logo_file = filename
        if filename:
            try:
                path = Path(__file__).parent / filename
                self.hdmi_logo = _picture(await self.hass.async_add_executor_job(path.read_bytes))
            except (OSError, ValueError):
                _LOGGER.debug("HDMI artwork missing or invalid (%s)", filename)

    def target(self, field):
        data = self.entry.data
        if field not in _FIELDS:
            return None
        if registry_id := data.get(field + "_registry_id"):
            item = self.registry.async_get(registry_id)
            if not item or item.platform == DOMAIN or item.disabled_by:
                return None
            return item.entity_id
        return data.get(field)

    def state(self, field):
        entity_id = self.target(field)
        item = self.hass.states.get(entity_id) if entity_id else None
        return item if item and item.state not in _OFFLINE else None

    @callback
    def listen(self):
        sources = {entity for field in _FIELDS if (entity := self.target(field))}
        if not sources:
            return

        @callback
        def changed(event):
            old, new = event.data.get("old_state"), event.data.get("new_state")
            if event.data["entity_id"] == self.target("audio_player"):
                self.async_update_listeners()
            if old and new and old.state == new.state and all(
                old.attributes.get(k) == new.attributes.get(k)
                for k in ("app_id", "app_name", "source", "source_list")
            ):
                return
            if event.data["entity_id"] == self.target("tv_player"):
                self.hass.async_create_task(self.async_request_refresh())

        self.entry.async_on_unload(async_track_state_change_event(self.hass, sources, changed))

    @property
    def audio(self):
        if self.direct_audio:
            return self.direct.snapshot
        source = self.state("audio_player")
        return source.attributes if source else {}

    def timing(self, session, uptime):
        # Keep a stable timestamp until the device updates its playback anchor.
        key = tuple(session.get(k) for k in (
            "package", "title", "state", "position_ms", "updated_ms", "speed", "duration_ms"
        ))
        if key != self._timing:
            self._timing = key
            position = session.get("position_ms")
            self._position = (None, None)
            if position is not None:
                pos = position / 1000
                updated = session.get("updated_ms", 0) / 1000
                if session.get("state") == "playing" and 0 < updated <= uptime:
                    pos += (uptime - updated) * session.get("speed", 1)
                if duration := session.get("duration_ms"):
                    pos = min(pos, duration / 1000)
                self._position = (max(0, int(pos)), dt_util.utcnow())
        return self._position

    def _off(self, available):
        self.timing({}, 0)
        self.wallpaper_cover.clear()
        self.itv.clear()
        self.hdmi_logo = None
        return {"available": available, "on": False, "session": {}, "status": "off"}

    async def _async_update_data(self):
        tv = self.state("tv_player")
        tv_attrs = tv.attributes if tv else {}
        try:
            state = await self.direct.poll()
        except ADBError as exc:
            _LOGGER.debug("Direct ADB poll unavailable (%s)", exc.reason)
            state = None
        packages = self.direct.info.get("packages", ())
        self.apps = tuple(dict.fromkeys(v for k, v in APPS.items() if k in packages))
        if state is None:
            # Keep the wake button available if a MAC was explicitly configured.
            data = self._off(bool(self.direct.mac))
        elif state["on"] is False:
            data = self._off(True)
        else:
            data = await self._collect(state, tv_attrs)
        data["diagnostics"] = await self.diagnostic_cache.async_update(
            self.direct.diagnostics, state is not None
        )
        return data

    async def _collect(self, attrs, tv_attrs):
        """Read media, input data and artwork directly from this TV."""
        app_id = attrs.get("app_id")
        app = display_name(app_id)
        if not app and app_id and app_id in (tv_attrs.get("app_id") or ""):
            app = tv_attrs.get("app_name")
        app = app or app_id
        session, uptime, status = {}, 0, "unavailable"
        input_dump = ""
        cec = {}
        try:
            result = await self.direct.adb_shell(_POLL)
            if isinstance(result, bytes):
                result = result.decode("utf-8", errors="replace")
            if result:
                result, _, raw_cec = result.partition(_CEC_MARKER)
                cec = parse_cec(raw_cec)
            if result and ("Sessions Stack" in result or "package=" in result):
                if stamp := re.match(r"^\s*(\d+(?:\.\d+)?)\s", result):
                    uptime = float(stamp[1])
                session = parse_media_session(result, app_id)
                status = "active" if session else "empty"
        except Exception as exc:
            # A failed optional query must not replace the power state.
            _LOGGER.debug("Session read skipped (%s)", type(exc).__name__)
        await self.wallpaper_cover.refresh(self.direct, session)
        await self.itv.refresh(self.direct, session)
        if should_poll(app_id):
            try:
                input_dump = await self.direct.adb_shell(INPUT_COMMAND) or ""
                if isinstance(input_dump, bytes):
                    input_dump = input_dump.decode("utf-8", errors="replace")
            except Exception as exc:
                _LOGGER.debug("TV input query unavailable (%s)", type(exc).__name__)
        pos, stamp = self.timing(session, uptime)
        reported_source = tv_attrs.get("source")
        hdmi = active_hdmi(reported_source, attrs.get("hdmi_input"),
                           app_id, input_dump, cec.get("input_ports"))
        details = _hdmi_data(cec, hdmi)
        await self._update_logo(details.get("hdmi_device"))
        if hdmi:
            # A paused Android app may still advertise artwork behind a physical input.
            self.itv.clear()
            self.wallpaper_cover.clear()
            pos, stamp = None, None
        primary = self.hdmi_logo or self.itv.primary
        # A TV integration may retain its last hardware input while an app is open.
        if reported_source and ("hdmi" in reported_source.lower() or not should_poll(app_id)):
            reported_source = None
        inputs = list(tv_attrs.get("source_list") or ())
        for port in sorted(cec.get("ports", {})):
            if 1 <= int(port) <= 4 and f"HDMI {port}" not in inputs:
                inputs.append(f"HDMI {port}")
        return {
            "available": True, "on": True, "app_id": app_id, "app": app,
            "session": session, "status": status, "position": pos, "timestamp": stamp,
            "source": hdmi or reported_source or app,
            "hdmi_input": hdmi,
            "hdmi": details,
            "inputs": tuple(inputs),
            "cover_digest": primary.digest if primary else self.wallpaper_cover.digest,
            "itv_packet": self.itv.packet_hash,
            "artwork_type": "hdmi_logo" if self.hdmi_logo else (
                self.itv.kind or ("wallpaper" if self.wallpaper_cover.digest else None)
            ),
        }

    async def service(self, field, action, **data):
        if field == "audio_player" and self.direct_audio:
            await self.direct.audio(action, **data)
            self.hass.async_create_task(self.async_request_refresh())
            return
        target = self.target(field)
        if not target or not self.state(field):
            raise HomeAssistantError(f"Ziel nicht erreichbar: {target or field}")
        await self.hass.services.async_call(
            target.split(".")[0], action, data,
            target={"entity_id": target}, blocking=True,
        )

    async def power(self, on):
        await self.direct.power(on)
        self.hass.async_create_task(self.async_request_refresh())

    async def source(self, name):
        if name in self.data.get("inputs", ()):
            if re.fullmatch(r"HDMI [1-4]", name) and not (
                (tv := self.state("tv_player")) and name in (tv.attributes.get("source_list") or ())
            ):
                await self.key(f"HDMI_{name[-1]}")
            else:
                await self.service("tv_player", "select_source", source=name)
            return
        await self.direct.source(name)
        self.hass.async_create_task(self.async_request_refresh())

    async def key(self, key, hold=0):
        if key == "POWER":
            await self.power(not self.data["on"])
        elif key in AUDIO:
            if key == "MUTE" and self.direct_audio:
                await self.service("audio_player", "toggle_mute")
            elif key == "MUTE":
                muted = self.audio.get("is_volume_muted")
                if not isinstance(muted, bool):
                    raise HomeAssistantError("Stummstatus ist nicht verfügbar.")
                await self.service("audio_player", "volume_mute", is_volume_muted=not muted)
            else:
                await self.service("audio_player", key.lower())
        else:
            await self.direct.key(KEYS[key][1], hold)
            if (key in ("HOME", "BACK", "PLAY", "PLAY_PAUSE", "PAUSE", "STOP", "INPUT")
                    or key.startswith("HDMI_")):
                self.hass.async_create_task(self.async_request_refresh())


class TVEntity(CoordinatorEntity):
    """Use a stable identity shared by this TV’s entities."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        entry = coordinator.entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)}, name=entry.title,
            model="Android TV · MediaSession", manufacturer="Android TV",
        )

    @property
    def available(self):
        return super().available and self.coordinator.data["available"]
