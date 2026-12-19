"""Read the cover exported by the active Luma Dock wallpaper session."""

import base64
import binascii
import hashlib
import logging
import re
from datetime import datetime, timezone

LUMA_PACKAGE = "com.gathin.tvhome"
_MODES = {"Live-Hintergrund", "Standbild", "Bildschirmschoner"}
_PATH = f"/sdcard/Android/data/{LUMA_PACKAGE}/files/wallpaper-media/cover.jpg"
_MAX_JPEG_BYTES = 512 * 1024
_MAX_BASE64_BYTES = 4 * ((_MAX_JPEG_BYTES + 2) // 3)
COVER_DIGEST_COMMAND = (
    f"size=$(wc -c < '{_PATH}' 2>/dev/null) && "
    f'[ "$size" -le {_MAX_JPEG_BYTES} ] && sha256sum \'{_PATH}\''
)
COVER_READ_COMMAND = f"head -c {_MAX_JPEG_BYTES + 1} '{_PATH}' 2>/dev/null | base64"
_DIGEST = re.compile(r"[0-9a-f]{64}")
_LOGGER = logging.getLogger(__name__)


class WallpaperCover:
    """Keep only the latest verified cover from the TV."""

    mime = "image/jpeg"

    def __init__(self):
        self.clear()

    def _drop_image(self):
        self.content = self.digest = self.updated = None

    def clear(self):
        self._drop_image()
        self._mode = None
        self._previous_digest = None

    async def refresh(self, client, session):
        mode = session.get("subtitle")
        if (session.get("package") != LUMA_PACKAGE or session.get("active") is False
                or session.get("title") != "Luma Dock" or mode not in _MODES):
            self.clear()
            return

        if mode != self._mode:
            # Luma may update the mode before atomically replacing the JPEG.
            self._previous_digest = self.digest or self._previous_digest
            self._mode = mode
            self._drop_image()

        try:
            checksum = await client.adb_shell(COVER_DIGEST_COMMAND)
            if isinstance(checksum, bytes):
                checksum = checksum.decode("ascii")
            fields = (checksum or "").split(maxsplit=1)
            digest = fields[0] if fields else ""
            if not _DIGEST.fullmatch(digest) or digest == self._previous_digest:
                self._drop_image()
                return
            if digest == self.digest:
                return

            response = await client.adb_shell(COVER_READ_COMMAND)
            content = _decode_cover(response, digest)
        except Exception as exc:
            # An optional image must not make the session or controls unavailable.
            _LOGGER.debug("Wallpaper cover read skipped (%s)", type(exc).__name__)
            content = None

        if content is None:
            self._drop_image()
            return
        self.content = content
        self.digest = digest
        self.updated = datetime.now(timezone.utc)
        self._previous_digest = None


def _decode_cover(response, digest):
    if not response or len(response) > _MAX_BASE64_BYTES + 20_000:
        return None
    empty = b"" if isinstance(response, bytes) else ""
    encoded = empty.join(response.splitlines())
    if len(encoded) > _MAX_BASE64_BYTES:
        return None
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None
    if (len(content) <= _MAX_JPEG_BYTES and content.startswith(b"\xff\xd8")
            and content.endswith(b"\xff\xd9") and hashlib.sha256(content).hexdigest() == digest):
        return content
    return None
