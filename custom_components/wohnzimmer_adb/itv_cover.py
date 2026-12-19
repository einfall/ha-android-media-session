"""Read only artwork which the paired iTV app exported for this session."""

import base64
import hashlib
import logging
import re
import struct
from dataclasses import dataclass
from datetime import datetime, timezone

_LOGGER = logging.getLogger(__name__)
ITV_PACKAGE = "com.welove.itv"
_FILE = "/sdcard/Android/data/com.welove.itv/files/itv-media/session.bin"
_HEADER = struct.Struct(">5s32sII")
_MAX_IMAGE = 512 * 1024
_MAX_PACKET = _HEADER.size + _MAX_IMAGE * 2
_MAX_B64 = 4 * ((_MAX_PACKET + 2) // 3)
CHECK = (
    f"if [ -f '{_FILE}' ]; then n=$(wc -c < '{_FILE}'); "
    f'[ "$n" -le {_MAX_PACKET} ] && sha256sum ' + f"'{_FILE}'; fi"
)
READ = f"head -c {_MAX_PACKET + 1} '{_FILE}' 2>/dev/null | base64"


@dataclass(frozen=True)
class Picture:
    content: bytes
    mime: str
    digest: str
    updated: datetime


def _picture(data):
    if not data:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        mime = "image/jpeg"
    else:
        raise ValueError("Invalid thumbnail")
    return Picture(data, mime, hashlib.sha256(data).hexdigest(), datetime.now(timezone.utc))


def _identity(session):
    label = ", ".join(session.get(key) or "null" for key in ("title", "subtitle"))
    return hashlib.sha256(label.encode("utf-8")).digest()


def _packet(response, digest, identity):
    if not response or len(response) > _MAX_B64 + 40000:
        raise ValueError("Missing or oversized response")
    encoded = (b"" if isinstance(response, bytes) else "").join(response.splitlines())
    if len(encoded) > _MAX_B64:
        raise ValueError("Oversized base64")
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) < _HEADER.size or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Incomplete or changed packet")
    magic, key, size, other = _HEADER.unpack_from(raw)
    if (magic != b"ITVA1" or key != identity or size > _MAX_IMAGE or other > _MAX_IMAGE
            or len(raw) != _HEADER.size + size + other):
        raise ValueError("Packet does not belong to the current session")
    end = _HEADER.size + size
    return _picture(raw[_HEADER.size:end]), _picture(raw[end:])


class ITVArtwork:
    """Keep only the in-memory artwork of the selected iTV session."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.poster = self.background = self.primary = None
        self.packet_hash = self.kind = self._key = None

    async def refresh(self, client, session):
        if (session.get("package") != ITV_PACKAGE or session.get("active") is False
                or not session.get("title") or session.get("state") in ("error", "stopped")):
            self.clear()
            return
        identity = _identity(session)
        if self._key != identity:
            self.clear()
        try:
            checksum = await client.adb_shell(CHECK)
            if isinstance(checksum, bytes):
                checksum = checksum.decode("ascii")
            fields = (checksum or "").split(maxsplit=1)
            if not fields or not re.fullmatch("[0-9a-f]{64}", fields[0]):
                self.clear()
                return
            digest = fields[0]
            if digest == self.packet_hash:
                return
            response = await client.adb_shell(READ)
            poster, background = _packet(response, digest, identity)
        except Exception as exc:
            _LOGGER.debug("iTV thumbnail unavailable (%s)", type(exc).__name__)
            self.clear()
            return
        self._key, self.packet_hash = identity, digest
        self.poster, self.background = poster, background
        live = (session.get("description") or "").startswith(("Live-TV", "TV-Archiv"))
        self.primary = (background or poster) if live else (poster or background)
        if self.primary is None:
            self.kind = None
        elif self.primary is background:
            self.kind = "programme" if live else "backdrop"
        else:
            self.kind = "channel_logo" if live else "poster"
