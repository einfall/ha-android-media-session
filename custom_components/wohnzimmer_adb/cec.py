"""Read current HDMI-CEC devices, port capabilities and TV audio status."""

from __future__ import annotations

import re
from typing import NamedTuple
import unicodedata

# Exclude CEC history, logs, local device details and unrelated settings on TV.
CEC_COMMAND = (
    "dumpsys hdmi_control 2>/dev/null | grep -Ei "
    "'^[[:space:]]*((m(HdmiControlEnabled|HdmiCecEnabled|ArcEstablished|"
    "EarcControlFeatureEnabled|EarcEnabled|SystemAudioActivated|SystemAudioMute|"
    "ActiveSource)|(hdmi_cec_enabled|earc_enabled)([[:space:]]+[(]int[)])?)"
    "[[:space:]]*[:=]|port_id:[[:space:]]*[0-9]+,[[:space:]]*type:[[:space:]]*"
    "HDMI_IN|CEC:[[:space:]]*logical_address:)' | cut -c 1-512 | head -n 100"
)

_FLAGS = {
    "mhdmicontrolenabled": "enabled",
    "mhdmicecenabled": "enabled",
    "hdmi_cec_enabled": "enabled",
    "marcestablished": "arc_established",
    "mearccontrolfeatureenabled": "earc_enabled",
    "mearcenabled": "earc_enabled",
    "earc_enabled": "earc_enabled",
    "msystemaudioactivated": "system_audio",
    "msystemaudiomute": "system_audio_muted",
}
_BOOL = {"true": True, "false": False, "1": True, "0": False}
_POWER = {0: "on", 1: "standby", 2: "turning_on", 3: "turning_off"}
_KIND = {
    0: "tv", 1: "recorder", 3: "tuner", 4: "playback", 5: "audio_system",
    6: "switch", 7: "video_processor",
}
_FLAG = re.compile(r"(\w+)(?:\s+\(int\))?\s*[:=]\s*(true|false|1|0)(?=\s|$)", re.I)
_ACTIVE = re.compile(
    r"mActiveSource\s*[:=]\s*\(\s*(0x[\da-f]{1,2})\s*,\s*(0x[\da-f]{4})\s*\)", re.I,
)
_PORT = re.compile(
    r"port_id:\s*([1-9]\d?)\s*,\s*type:\s*HDMI_IN\s*,\s*address:\s*0x([\da-f]{4})"
    r"(?:\s*,\s*(.*))?", re.I,
)
_DEVICE = re.compile(
    r"CEC:\s*logical_address:\s*(0x[\da-f]{1,2})\s+device_type:\s*(-?\d{1,2})\s+"
    r"(?:cec_version:\s*\S+\s+)?(?:vendor_id:\s*\S+\s+)?"
    r"display_name:\s*(.*?)\s*power_status:\s*(-?\d{1,3})\s+"
    r"physical_address:\s*0x([\da-f]{4})\s+port_id:\s*(-?\d{1,2})", re.I,
)
_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*\x07)")
_PRIVATE = re.compile(r"://|[?&]\w+=|(?:token|secret|password|api[_-]?key)\s*[:=]", re.I)
_FIRE_TV = re.compile(r"(?:amazon[ _-]+)?fire[ _?\ufffd-]*tv(?=$|[ _-]|stick\b|cube\b)", re.I)
_FIRE_TV_SHORT = re.compile(r"amazon fire[ ?\ufffd-]t", re.I)


def is_fire_tv(name: str) -> bool:
    """Match CEC names, including a truncated Amazon label with a broken separator."""
    return bool(_FIRE_TV.match(name) or _FIRE_TV_SHORT.fullmatch(name))


class _Device(NamedTuple):
    port: int
    logical: int
    physical: str
    kind: str | None
    name: str | None
    power: str


def _name(raw: str) -> str | None:
    """Keep printable display text, dropping terminal and bidi control codes."""
    clean = "".join(
        char for char in _ESCAPE.sub("", raw) if not unicodedata.category(char).startswith("C")
    )
    clean = " ".join(clean.split())
    if clean.lower() in {"", "null", "<null>", "unknown", "<unknown>"} or _PRIVATE.search(clean):
        return None
    if _FIRE_TV_SHORT.fullmatch(clean):
        return "Amazon Fire TV"
    if _FIRE_TV.match(clean):
        clean = re.sub(r"(?<=fire)[?\ufffd](?=tv)", " ", clean, flags=re.I)
    return clean[:64]


def parse_cec(text: str | bytes | None) -> dict:
    """Return one representative CEC device per physical input, including empty ports.

    The CEC active source is a hint, not a guarantee of the TV's current input.
    ARC and system audio may involve a different device from the active source.
    """
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    if not text:
        return {}
    flags = dict.fromkeys(_FLAGS.values())
    ports, addresses = {}, {}
    devices: list[_Device] = []
    active = set()
    for row in text.split("\n"):
        line = row.strip()
        if not line or len(line) > 1024:
            continue
        if match := _FLAG.match(line):
            if key := _FLAGS.get(match[1].lower()):
                flags[key] = _BOOL[match[2].lower()]
        elif match := _ACTIVE.fullmatch(line):
            active.add((int(match[1], 16), match[2].lower()[2:]))
        elif match := _PORT.fullmatch(line):
            port = int(match[1])
            addresses[port] = match[2].lower()
            caps = dict(re.findall(r"\b(cec|arc):\s*(true|false|0|1)\b", (match[3] or "").lower()))
            ports[port] = {
                "name": None, "power": "unknown", "device_type": None, "cec_active": False,
                "cec_capable": _BOOL.get(caps.get("cec")), "arc_capable": _BOOL.get(caps.get("arc")),
            }
        elif match := _DEVICE.fullmatch(line):
            devices.append(_Device(
                int(match[6]), int(match[1], 16), match[5].lower(),
                _KIND.get(int(match[2])), _name(match[3]), _POWER.get(int(match[4]), "unknown"),
            ))

    if not ports and all(value is None for value in flags.values()):
        return {}
    result = {**flags, "ports": ports, "audio_device": None, "audio_port": None,
              "input_ports": {}}
    if flags["enabled"] is False:
        return result
    source = active.pop() if len(active) == 1 else None
    audio = set()
    input_ports: dict[str, set[int]] = {}
    for port, info in ports.items():
        if info["cec_capable"] is False:
            continue
        # A receiver or switch can have several child devices under its path.
        # Port numbers need not equal the first physical address digit.
        parent = addresses[port].rstrip("0")
        candidates = [
            d for d in devices if d.port == port and 0 < d.logical < 15 and parent
            and d.physical.startswith(parent) and d.physical != "ffff"
        ]
        if not candidates:
            continue
        # Android TvInputInfo identifies CEC inputs by physical address and
        # device ID (for CEC devices, the logical address). Keep the mapping
        # independent of the CEC active-source hint, which can be stale.
        for candidate in candidates:
            input_id = f"HDMI{candidate.physical.upper()}{candidate.logical:02X}"
            input_ports.setdefault(input_id, set()).add(port)
        audio.update((port, d.name) for d in candidates if d.kind == "audio_system")
        device = max(candidates, key=lambda d: (
            (d.logical, d.physical) == source,
            d.physical == addresses[port],
            d.power == "on",
            -d.logical,
        ))
        info.update(
            name=device.name, device_type=device.kind, power=device.power,
            cec_active=(device.logical, device.physical) == source,
        )
    if len(audio) == 1 and (flags["system_audio"] or flags["arc_established"]):
        result["audio_port"], result["audio_device"] = audio.pop()
    result["input_ports"] = {
        key: matches.pop() for key, matches in input_ports.items() if len(matches) == 1
    }
    return result
