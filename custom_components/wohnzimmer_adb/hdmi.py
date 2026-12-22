"""Identify a TV's current HDMI port without exposing connected device names."""

from __future__ import annotations

import re

# Read only the session links and the corresponding port map. A CEC route may
# outlive the activity that selected it. It is not evidence of the current input.
INPUT_COMMAND = (
    "dumpsys tv_input 2>/dev/null | grep -Ei "
    "'^[[:space:]]*(m?(sessionStateMap|inputId|sessionToken|hardwareSessionToken|"
    "mainSessionToken)[[:space:]]*[:=]|[[:digit:]]+:[[:space:]]*Connection.*hdmi_port=)' "
    "| sed 's/, *pkg=.*//;s/, *mCallback:.*//' | cut -c 1-768 | head -n 160"
)

_TV_APPS = {
    "", "org.droidtv.playtv", "com.android.tv", "com.google.android.tv",
    "com.sony.dtv.tvx", "com.tcl.tv", "com.mediatek.wwtv.tvcenter",
    "com.mediatek.tvinput", "com.android.tvinput", "com.droidlogic.tvsource",
    "com.droidlogic.tvinput", "com.google.android.tv.live_channels",
}
_OTHER_APP = re.compile(
    r"launcher|tvhome|youtube|smarttube|netflix|amazonvideo|primevideo|disneyplus|"
    r"spotify|plexapp|tivimate|waipu|(?:^|\.)(?:itv|kodi|vlc|vending|settings|"
    r"tvplayer|screensaver|dreams|home)(?:\.|$)"
)
_LABEL = re.compile(
    r"HDMI[\s_-]*([1-9]\d?)(?:\s*\([^()]*\)|\s*\[[^\[\]]*\]|\s+[\u2013:\-]\s+.+)?",
    re.I,
)
_FIELD = re.compile(
    r"m?(sessionStateMap|inputId|sessionToken|hardwareSessionToken|mainSessionToken)"
    r"\s*[:=]\s*(\S*)",
    re.I,
)
_HARDWARE = re.compile(r"TvInputHardwareInfo\s*\{([^}]*)\}", re.I)
_INFO = re.compile(r"mInfo\s*[:=]\s*TvInputInfo\s*\{\s*id\s*=\s*([^,\s}]+)", re.I)
_CEC_INPUT = re.compile(r"[^/\s]+/[^/\s]+/(HDMI[0-9A-F]{6})", re.I)


def _package(app_id: str | None) -> str:
    return (app_id or "").strip().partition("/")[0].lower()


def should_poll(app_id: str | None) -> bool:
    """Skip TV input queries while a known unrelated activity has focus."""
    return not _OTHER_APP.search(_package(app_id))


def _label(value: str | None) -> str | None:
    value = (value or "").strip()
    match = _LABEL.fullmatch(value)
    if not match or value.upper().count("HDMI") != 1:
        return None
    return f"HDMI {match[1]}"


def _hardware_port(line: str, input_id: str) -> str | None:
    """Match one hardware row by exact input ID, never by position in a list."""
    hardware = _HARDWARE.search(line)
    if not hardware:
        return None
    fields = dict(re.findall(r"\b(id|type|hdmi_port)\s*=\s*(-?\d+)\b", hardware[1]))
    port = fields.get("hdmi_port", "")
    if fields.get("type") != "9" or not re.fullmatch(r"[1-9]\d?", port):
        return None
    info = _INFO.search(line)
    if info:
        if info[1] != input_id:
            return None
    elif not (
        "hdmi" in input_id.lower()
        and "id" in fields
        and input_id.endswith("/HW" + fields["id"])
    ):
        return None
    return f"HDMI {port}"


def _main_port(dump: str, cec_inputs: dict[str, int]) -> str | None:
    """Follow mainSessionToken to a single hardware-backed TV session."""
    sessions: dict[str, dict[str, str]] = {}
    row: dict[str, str] = {}
    mains: set[str] = set()
    hardware = []
    for line in dump.splitlines():
        if "TvInputHardwareInfo" in line:
            hardware.append(line)
            continue
        if not (match := _FIELD.match(line.strip())):
            continue
        field, value = match[1].lower(), match[2]
        if field == "sessionstatemap":
            row = {}
        elif field == "mainsessiontoken":
            mains.add(value)
            row = {}
        elif field == "inputid":
            row = {"input": value}
        elif field == "sessiontoken" and row and value and value != "null":
            if value in sessions:
                return None
            sessions[value] = row
        elif field == "hardwaresessiontoken" and row and value and value != "null":
            row["parent"] = value

    if len(mains) != 1:
        return None
    token = mains.pop()
    # A CEC child can refer to a physical hardware session. Removing a visited
    # token also terminates broken cyclic links without using recursion.
    while session := sessions.pop(token, None):
        if "parent" in session:
            token = session["parent"]
            continue
        ports = {
            port for line in hardware
            if (port := _hardware_port(line, session["input"]))
        }
        # Some TVs (including TCL) expose a CEC-device session directly with
        # no hardwareSessionToken. Resolve its exact Android input ID using
        # the physical port/device inventory, never just the active CEC route.
        if match := _CEC_INPUT.fullmatch(session["input"]):
            number = cec_inputs.get(match[1].upper())
            if number is not None:
                ports.add(f"HDMI {number}")
        return ports.pop() if len(ports) == 1 else None
    return None


def active_hdmi(
    tv_source: str | None,
    adb_input: str | None,
    app_id: str | None,
    dump: str | bytes | None,
    cec_inputs: dict[str, int] | None = None,
) -> str | None:
    """Return a canonical source only when the available evidence agrees."""
    if not should_poll(app_id):
        return None
    tv, adb = _label(tv_source), _label(adb_input)
    if tv and adb and tv != adb:
        return None
    if not tv and (tv_source or "").strip().lower() not in {
        "", "unknown", "unavailable", "null", "none",
    }:
        return None
    known_tv = _package(app_id) in _TV_APPS
    if not known_tv and not tv:
        return None
    if isinstance(dump, bytes):
        dump = dump.decode("utf-8", errors="replace")
    explicit = tv or adb
    if dump and re.search(r"\b(?:m?mainSessionToken|m?sessionStateMap)\b", dump, re.I):
        active = _main_port(dump, cec_inputs or {})
        if explicit and active != explicit:
            return None
        return active
    # Some TVs expose a selected input through the manufacturer integration
    # only. Unknown foreground apps require both a label and a matching session.
    return explicit if known_tv else None
