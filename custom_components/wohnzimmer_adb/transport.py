"""One authenticated ADB connection per TV, independent of HA's Android entries."""

import asyncio
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
import re
import socket
from tempfile import TemporaryDirectory
from threading import Lock
from time import sleep

_KEY_LOCK = Lock()
_TCP_TIMEOUT = 4
_AUTH_TIMEOUT = 15
_SHELL_TIMEOUT = 12


class ADBError(Exception):
    """Expose stable error codes without device responses, commands or key paths."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _load_identity(storage: str, use_ha_key: bool):
    """Load the selected identity in the executor. Never replace an existing pair."""
    from adb_shell.adb_device_async import AdbDeviceTcpAsync
    from adb_shell.auth.keygen import keygen
    from adb_shell.auth.sign_cryptography import CryptographySigner

    root = Path(storage)
    if use_ha_key:
        # Explicit opt-in during migration. Do not generate or repair HA's key.
        key = root / "androidtv_adbkey"
    else:
        directory = root / "wohnzimmer_adb_key"
        key = directory / "adbkey"
        # Several config flows or devices can initialize in parallel. Publish both
        # files together, including if setup is cancelled during key generation.
        with _KEY_LOCK:
            if not directory.exists():
                root.mkdir(parents=True, mode=0o700, exist_ok=True)
                with TemporaryDirectory(dir=root) as temp:
                    private = Path(temp) / "adbkey"
                    keygen(str(private))
                    private.chmod(0o600)
                    for attempt in range(5):
                        try:
                            Path(temp).rename(directory)
                            break
                        except PermissionError as exc:
                            # Windows scanners sometimes retain a handle just
                            # after the key files close. Retry the rename only.
                            if getattr(exc, "winerror", None) != 5 or attempt == 4:
                                raise
                            sleep(0.05 * (attempt + 1))
    return AdbDeviceTcpAsync, CryptographySigner(str(key))


class DirectADB:
    """Serialize commands and invalidate failed connections without replaying keys."""

    def __init__(self, hass, host: str, port: int, *, use_ha_key: bool = False):
        self._hass = hass
        self._host = host
        self._port = port
        self._use_ha_key = use_ha_key
        self._identity = None
        self._device = None
        self._lock = asyncio.Lock()
        self.last_connected: datetime | None = None

    @property
    def connected(self) -> bool:
        return bool(self._device and self._device.available)

    async def close(self) -> None:
        """Release the socket. A subsequent connection can reuse our identity."""
        async with self._lock:
            await self._disconnect()

    async def _disconnect(self) -> None:
        device, self._device = self._device, None
        if device is not None:
            with suppress(Exception):
                await asyncio.wait_for(device.close(), timeout=2)

    async def connect(self) -> None:
        """Authorize on first use and reconnect after a failed poll."""
        async with self._lock:
            await self._connect()

    async def _connect(self) -> None:
        if self.connected:
            return
        await self._disconnect()
        if self._identity is None:
            try:
                self._identity = await self._hass.async_add_executor_job(
                    _load_identity, self._hass.config.path(".storage"), self._use_ha_key
                )
            except Exception:
                raise ADBError("key_error") from None
        factory, signer = self._identity
        reason = "cannot_connect"

        def needs_authorization(_manager):
            # adb-shell calls this after signature rejection, before the TV prompt.
            nonlocal reason
            reason = "not_authorized"

        try:
            self._device = factory(self._host, self._port, default_transport_timeout_s=_TCP_TIMEOUT)
            authenticated = await asyncio.wait_for(
                self._device.connect(
                    rsa_keys=[signer],
                    auth_timeout_s=_AUTH_TIMEOUT,
                    read_timeout_s=_AUTH_TIMEOUT,
                    auth_callback=needs_authorization,
                ),
                timeout=_TCP_TIMEOUT + _AUTH_TIMEOUT + 1,
            )
            if not authenticated or not self.connected:
                raise ADBError(reason)
        except asyncio.CancelledError:
            await self._disconnect()
            raise
        except Exception:
            await self._disconnect()
            raise ADBError(reason) from None
        self.last_connected = datetime.now(timezone.utc)

    async def adb_shell(self, command: str) -> str:
        """Execute one internal command. Artwork commands already return Base64."""
        async with self._lock:
            await self._connect()
            try:
                result = await asyncio.wait_for(
                    self._device.shell(command, decode=False), timeout=_SHELL_TIMEOUT
                )
                return result.decode("utf-8", errors="replace")
            except asyncio.CancelledError:
                await self._disconnect()
                raise
            except Exception:
                await self._disconnect()
                raise ADBError("cannot_connect") from None


def normalize_mac(mac: str) -> str:
    """Accept an individual hardware address in plain, colon or hyphen notation."""
    if not isinstance(mac, str) or not re.fullmatch(
        r"[0-9a-fA-F]{2}([:-]?)(?:[0-9a-fA-F]{2}\1){4}[0-9a-fA-F]{2}", mac.strip()
    ):
        raise ValueError("Invalid MAC address")
    address = bytes.fromhex(mac.strip().replace("-", "").replace(":", ""))
    if address[0] & 1 or not any(address):
        raise ValueError("Expected a unicast MAC address")
    return address.hex(":").upper()


def _send_wake(mac: str) -> None:
    address = bytes.fromhex(normalize_mac(mac).replace(":", ""))
    packet = b"\xff" * 6 + address * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, ("255.255.255.255", 9))


async def async_wake(hass, mac: str) -> None:
    """Send a single LAN magic packet for an explicitly configured TV."""
    try:
        await hass.async_add_executor_job(_send_wake, mac)
    except (OSError, ValueError):
        raise ADBError("cannot_connect") from None
