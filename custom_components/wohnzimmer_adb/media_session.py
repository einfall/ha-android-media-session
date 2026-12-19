"""Extract a single Android TV session from the text of dumpsys media_session."""

from __future__ import annotations

import re
from typing import Any

# android.media.session.PlaybackState, including pre-Android 12 numeric output.
_STATES = (
    "none", "stopped", "paused", "playing", "fast_forwarding", "rewinding",
    "buffering", "error", "connecting", "skipping_to_previous",
    "skipping_to_next", "skipping_to_queue_item",
)
_PRIORITY = {
    "playing": 5, "fast_forwarding": 5, "rewinding": 5, "buffering": 4,
    "connecting": 4, "skipping_to_previous": 4, "skipping_to_next": 4,
    "skipping_to_queue_item": 4, "paused": 3, "stopped": 2, "error": 1,
}
_PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*"
_BUTTON = re.compile(rf"Media button session is\s+({_PACKAGE})/", re.I)
_SESSION = re.compile(rf"package\s*=\s*({_PACKAGE})(?:\s*,.*)?", re.I)
_STATE = re.compile(
    r"(?:state\s*=\s*)?(?:PlaybackState(?:Compat)?\s*\{\s*state\s*=\s*)?"
    r"(?:STATE_)?([a-z_]+|\d{1,2})\b", re.I
)
_NUMBERS = {
    "position": "position_ms", "buffered position": "buffered_position_ms",
    "updated": "updated_ms", "actions": "actions", "duration": "duration_ms",
}
_TEXT_FIELDS = {
    "title": "title", "display_title": "title", "subtitle": "subtitle",
    "display_subtitle": "subtitle", "description": "description",
    "display_description": "description", "artist": "artist", "album": "album",
    "media_id": "media_id", "mediaid": "media_id",
}
_FIELD = re.compile(
    r"(?:android\.media\.metadata\.|METADATA_KEY_)?"
    r"(duration|metadata|" + "|".join(_TEXT_FIELDS) + r")\s*[:=]\s*(.*)",
    re.I,
)
_UNSAFE = re.compile(
    r"://|(?:^|\s)(?:/\S|www\.|data:|file:|content:|Bearer\s)|"
    r"(?:token|signature|api[_-]?key|password|authorization|cookie|secret)\s*[:=]|"
    r"[?&]\w+=|(?:Bundle|Intent)\s*[\[{]", re.I,
)


def _number(data: dict[str, Any], key: str, value: str) -> None:
    """Keep unknown positions (-1) and unset durations out of HA state."""
    if key == "speed":
        if re.fullmatch(r"[+-]?\d{1,5}(?:\.\d{1,12})?", value):
            data["speed"] = float(value)
    elif key in _NUMBERS and re.fullmatch(r"\d{1,19}", value):
        number = int(value)
        if number <= 2**63 - 1 and (key != "duration" or number):
            data[_NUMBERS[key]] = number


def _playback(data: dict[str, Any], line: str) -> None:
    """Parse only the fixed fields before app-defined actions and extras."""
    head, *parts = line.partition("custom actions")[0].rstrip("} ").split(",")
    if match := _STATE.match(head):
        name = match[1].lower()
        if name.isdecimal() and int(name) < len(_STATES):
            name = _STATES[int(name)]
        if name in _STATES:
            data["state"] = name
    for part in parts:
        key, _, value = part.partition("=")
        _number(data, key.strip().lower(), value.strip())


def _text(data: dict[str, Any], key: str, value: str) -> None:
    """Never export paths, URLs, credentials, or opaque Android bundles."""
    value = " ".join(value.split())
    if not value or value.lower() in {"null", "<null>", "(null)"} or _UNSAFE.search(value):
        return
    if key == "media_id" and not re.fullmatch(r"[\w.:-]{1,128}", value):
        return
    data[key] = value[:255]


def _metadata(data: dict[str, Any], line: str) -> None:
    """Decode AOSP's summary or individual vendor-supplied metadata fields."""
    if match := re.match(r"metadata\s*[:=]\s*(.*)", line, re.I):
        line = re.sub(r"^size\s*=\s*\d+\s*,\s*", "", match[1], flags=re.I)
        if summary := re.match(r"description\s*=\s*(.*)", line, re.I):
            # MediaDescription.toString() concatenates three unescaped fields.
            # Split from the end to retain commas in titles when possible.
            parts = summary[1].rsplit(", ", 2)
            for key, value in zip(("title", "subtitle", "description"), parts, strict=False):
                _text(data, key, value)
            return
        line = line.removeprefix("Bundle[{").removesuffix("}]")
    # Some builds expose explicitly named keys alongside the AOSP summary.
    for part in re.split(r",\s*(?=[\w.]+\s*=)", line):
        if field := _FIELD.fullmatch(part):
            key = field[1].lower()
            if key in _TEXT_FIELDS:
                _text(data, _TEXT_FIELDS[key], field[2])
            elif key == "duration":
                _number(data, key, field[2])


def parse_media_session(raw: str, package: str | None = None) -> dict[str, Any]:
    """Choose one active session, weighing playback above foreground focus.

    Every value belongs to the same record. Timing is in milliseconds and
    updated_ms is measured since TV boot. The regular Android summary does
    not identify artist/album or include duration. Do not infer these from
    a subtitle, description, or buffered position.
    """
    records: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    button_package = None
    for row in raw.splitlines():
        line = row.strip()
        if not line:
            continue
        if match := _BUTTON.match(line):
            button_package = match[1]
        elif match := _SESSION.fullmatch(line):
            current = {"package": match[1]}
            records.append(current)
        elif line.startswith(("queueTitle=", "ownerPid=", "Audio playback")):
            current = None
        elif current is not None:
            if active := re.fullmatch(r"active\s*=\s*(true|false)", line, re.I):
                current["active"] = active[1].lower() == "true"
            elif re.match(r"(?:state\s*=|PlaybackState)", line, re.I):
                _playback(current, line)
            elif _FIELD.fullmatch(line):
                _metadata(current, line)

    def rank(record: dict[str, Any]) -> tuple[int, bool, bool, bool, int]:
        return (
            _PRIORITY.get(record.get("state"), 0),
            record["package"] == package,
            record["package"] == button_package,
            "title" in record,
            record.get("updated_ms", 0),
        )

    return max(
        (record for record in records if record.get("active", True)
         and ("state" in record or "title" in record or "active" in record)),
        key=rank,
        default={},
    )
