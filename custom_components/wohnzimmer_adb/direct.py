"""Direct Android TV control. Only bounded, purpose-specific ADB commands."""

import asyncio
import re
from time import monotonic

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from .app_logo import launchable_apps
from .const import APPS
from .direct_state import INFO_COMMAND, SNAPSHOT_COMMAND, parse_info, parse_snapshot
from .transport import ADBError, DirectADB, async_wake

# Accept a single Android TV input ID in a passthrough URI. Nothing else can
# be supplied to am start. This also supports CEC IDs behind a receiver.
_PASSTHROUGH = re.compile(
    r"content://android\.media\.tv/passthrough/"
    r"[A-Za-z][A-Za-z0-9_.]*%2[Ff][.A-Za-z0-9_]+%2[Ff](?:HDMI|HW)[0-9A-Fa-f]+"
)
_STREAMING = frozenset({
    "com.google.android.youtube.tv", "com.netflix.ninja", "com.amazon.amazonvideo.livingroom",
    "de.exaring.waipu", "ar.tvplayer.tv", "com.welove.itv", "com.welove.itv.test",
    "com.disney.disneyplus", "com.spotify.tv.android", "org.xbmc.kodi", "com.plexapp.android",
})
_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:[.][A-Za-z][A-Za-z0-9_]*)+")


def passthrough_command(name):
    """Translate only a well-formed Android TV input URI to a fixed command."""
    if len(name) <= 512 and _PASSTHROUGH.fullmatch(name):
        return f"am start -a android.intent.action.VIEW -d '{name}'"
    return None


class DirectTV:
    """Own one connection and its cached capabilities for one config entry."""

    def __init__(self, hass, data):
        self.hass = hass
        self.host = data["host"]
        self.port = data["port"]
        self.mac = data.get("wake_mac")
        self.client = DirectADB(hass, self.host, self.port, use_ha_key=data.get("use_ha_key", False))
        self.info = {}
        self.snapshot = {}
        self._refresh_info_at = 0
        self._retry_after = 0
        self._retry_delay = 10
        self._closed = False
        self._mute_lock = asyncio.Lock()

    def _conflict(self):
        return any(
            str(e.data.get("host", "")).lower().rstrip(".") == self.host
            and int(e.data.get("port") or 5555) == self.port
            for e in self.hass.config_entries.async_entries(
                "androidtv", include_ignore=False, include_disabled=False
            )
        )

    async def close(self):
        self._closed = True
        await self.client.close()

    async def adb_shell(self, command):
        if self._closed or self._conflict():
            if self.client.connected:
                await self.client.close()
            raise ADBError("adb_in_use" if not self._closed else "cannot_connect")
        return await self.client.adb_shell(command)

    @property
    def diagnostics(self):
        return {
            **self.info, "connected": self.client.connected,
            "last_connected": self.client.last_connected,
            "network": self.snapshot.get("network") or self.info.get("network"),
            "uptime": self.snapshot.get("uptime"), "sampled_at": self.snapshot.get("sampled_at"),
        }

    async def poll(self):
        """Check standby even without an Android remote or any other HA entity."""
        if not self.client.connected and monotonic() < self._retry_after:
            return None
        try:
            reconnect = not self.client.connected
            snapshot = parse_snapshot(await self.adb_shell(SNAPSHOT_COMMAND))
            # A blank or rejected shell response is not a successful reading.
            if any(value is not None for value in snapshot.values()):
                snapshot["sampled_at"] = dt_util.utcnow()
            if reconnect or monotonic() >= self._refresh_info_at:
                self.info = parse_info(await self.adb_shell(INFO_COMMAND))
                if "sampled_at" not in snapshot and any(self.info.values()):
                    snapshot["sampled_at"] = dt_util.utcnow()
                self.info["launchable_apps"] = launchable_apps(self.info)
                self._refresh_info_at = monotonic() + (900 if self.info["packages"] else 60)
            if snapshot.get("network"):
                # A later missing route must not revert to an older interface.
                self.info["network"] = snapshot["network"]
        except ADBError as exc:
            self.snapshot = {}
            self._retry_after = monotonic() + self._retry_delay
            self._retry_delay = min(60, self._retry_delay * 2)
            if exc.reason == "not_authorized":
                self._retry_after = monotonic() + 300
            raise
        self.snapshot = snapshot
        self._retry_delay = 10
        self._retry_after = 0
        return snapshot

    async def _send(self, command):
        try:
            result = await self.adb_shell(command)
        except ADBError as exc:
            raise HomeAssistantError(f"ADB-Verbindung fehlgeschlagen ({exc.reason}).") from exc
        if re.search(r"(?im)^\s*(?:error[: ]|exception|securityexception|permission denial|"
                     r"unknown command|.*no activities found|.*not found$|.*monkey aborted)", result):
            raise HomeAssistantError("Der Fernseher hat den Befehl abgelehnt.")
        return result

    async def key(self, number, hold=0):
        switch = "--longpress " if hold else ""
        await self._send(f"input keyevent {switch}{int(number)}")

    async def power(self, on):
        """Never toggle blindly, and only send Wake-on-LAN on explicit wake."""
        try:
            await self.key(224 if on else 223)
        except HomeAssistantError as exc:
            if not (on and self.mac and isinstance(exc.__cause__, ADBError)
                    and exc.__cause__.reason == "cannot_connect"):
                raise
            try:
                await async_wake(self.hass, self.mac)
            except ADBError as err:
                raise HomeAssistantError("Wake-on-LAN fehlgeschlagen.") from err
        self._retry_after = 0

    async def source(self, name):
        if command := passthrough_command(name):
            await self._send(command)
            return
        packages = self.info.get("packages", ())
        if name.startswith("!") and name[1:] in _STREAMING and name[1:] in packages:
            await self._send(f"am force-stop {name[1:]}")
            return
        package = next((p for p, label in APPS.items() if label == name and p in packages), name)
        if not _PACKAGE.fullmatch(package) or package not in packages:
            raise ServiceValidationError("Unbekannte oder nicht installierte App.")
        if package == self.info.get("home_package"):
            await self.key(3)
            return
        category, activity = self.info.get("launchers", {}).get(package, (None, None))
        if category in ("LEANBACK_LAUNCHER", "LAUNCHER") and re.fullmatch(
            r"\.?[A-Za-z_$][A-Za-z0-9_$.]*", activity or ""
        ):
            # Some TV launchers don't resolve implicit intents. Quote nested
            # activity classes so a literal dollar sign survives the shell.
            await self._send("am start --user current -a android.intent.action.MAIN "
                             f"-c android.intent.category.{category} -n '{package}/{activity}'")
            return
        if package == "com.amazon.tv.launcher":
            await self.key(3)
            return
        await self._send(f"monkey -p {package} -c android.intent.category.LAUNCHER "
                         "-c android.intent.category.LEANBACK_LAUNCHER 1")

    async def audio(self, action, **data):
        if action in ("volume_up", "volume_down", "toggle_mute"):
            await self.key({"volume_up": 24, "volume_down": 25, "toggle_mute": 164}[action])
        elif action == "volume_mute":
            # KEYCODE_VOLUME_MUTE toggles. Re-read inside the lock, not from
            # the coordinator's last ten-second poll, before an absolute mute.
            async with self._mute_lock:
                current = parse_snapshot(await self._send(SNAPSHOT_COMMAND))["is_volume_muted"]
                if current is None:
                    raise HomeAssistantError("Der Stummstatus ist nicht verfügbar.")
                if current != data["is_volume_muted"]:
                    await self.key(164)
        elif action == "volume_set":
            maximum = self.snapshot.get("volume_max")
            level = data["volume_level"]
            if not maximum or not 0 <= level <= 1:
                raise ServiceValidationError("Lautstärkebereich nicht verfügbar oder ungültig.")
            version = (self.info.get("android_version") or "").split(".")[0]
            cmd = "cmd media_session" if version.isdecimal() and int(version) >= 11 else "media"
            await self._send(f"{cmd} volume --stream 3 --set {round(maximum * level)}")
        else:
            raise ServiceValidationError("Unbekannte Audioaktion.")
