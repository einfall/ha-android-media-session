"""Read Android TV state directly over ADB without a companion HA integration."""

from __future__ import annotations

import re

# Android often keeps default routes in per-network routing tables. Only send
# interface names to HA, never addresses, gateways, SSIDs or complete routes.
_NETWORK = (
    "echo __ATV_NETWORK__; "
    r"ip route show table all 2>/dev/null | sed -n 's/^default .*dev \([^ ]*\).*/\1/p' "
    "| cut -c 1-16 | head -n 8"
)

# One round trip per snapshot. Only use the more expensive activity dump when
# WindowManager has no usable focus, and skip both focus and audio in standby.
SNAPSHOT_COMMAND = (
    "echo __ATV_UPTIME__; cat /proc/uptime 2>/dev/null; "
    "echo __ATV_POWER__; "
    "p=$(dumpsys power 2>/dev/null | grep -E "
    "'^[[:space:]]*(mWakefulness=|Display Power:|mScreenOn=|mScreenState=|mInteractive=)' "
    "| cut -c 1-160 | head -n 10); "
    "echo \"$p\"; "
    "case \"$p\" in "
    "*mWakefulness=Asleep*|*mWakefulness=Dozing*|*mScreenOn=false*) ;; "
    "*) echo __ATV_FOCUS__; "
    "f=$(dumpsys window windows 2>/dev/null | grep -E "
    "'^[[:space:]]*(mCurrentFocus|mFocusedApp|mObscuringWindow|mInputMethod(Input)?Target|"
    "ime(Input|Layering|Control)Target)[=:].*/' | cut -c 1-360 | head -n 12); "
    "if [ -n \"$f\" ]; then echo \"$f\"; else "
    "dumpsys activity activities 2>/dev/null | grep -E "
    "'^[[:space:]]*(mResumedActivity|topResumedActivity|ResumedActivity)[=:]' "
    "| cut -c 1-360 | head -n 4; fi; "
    "echo __ATV_AUDIO__; "
    "dumpsys audio 2>/dev/null | grep -E -A 12 '^[[:space:]]*- STREAM_MUSIC:' "
    "| cut -c 1-1400 | head -n 13 ;; esac; "
    + _NETWORK
)

# Keep package enumeration out of the hot path. Include pre-installed apps,
# since Android TV launchers and streaming apps are often system packages.
INFO_COMMAND = (
    "echo __ATV_MANUFACTURER__; getprop ro.product.manufacturer; "
    "echo __ATV_MODEL__; getprop ro.product.model; "
    "echo __ATV_ANDROID__; getprop ro.build.version.release; "
    "echo __ATV_FIREOS__; getprop ro.build.version.name; "
    "echo __ATV_FEATURES__; pm list features 2>/dev/null "
    "| grep -E '(AMATI_EXPERIENCE|fire_tv|leanback|television)(=|$)' | cut -c 1-96 | head -n 8; "
    + _NETWORK
    + "; echo __ATV_PACKAGES__; pm list packages 2>/dev/null | grep -E '^package:[a-zA-Z0-9_.]{3,255}$' "
    "| head -n 2048; "
    "for c in LEANBACK_LAUNCHER LAUNCHER; do echo __ATV_${c%_LAUNCHER}__; "
    "cmd package query-activities --components --user current -a android.intent.action.MAIN "
    "-c android.intent.category.$c 2>/dev/null | cut -c 1-512 | head -n 512; done"
    "; echo __ATV_HOME__; cmd package resolve-activity --brief --user current "
    "-a android.intent.action.MAIN -c android.intent.category.HOME 2>/dev/null "
    "| cut -c 1-512 | head -n 8"
)

_HEADER = re.compile(r"__ATV_([A-Z]+)__")
_TV_LAUNCHERS = {
    "com.amazon.tv.launcher": "Fire TV",
    "com.google.android.apps.tv.launcherx": "Google TV",
    "com.google.android.tvlauncher": "Android TV",
    "com.google.android.leanbacklauncher": "Android TV",
}
_PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+"
_LAUNCH_COMPONENT = re.compile(rf"({_PACKAGE})/(\.?[A-Za-z_$][A-Za-z0-9_$.]*)")
_COMPONENT = re.compile(rf"(?:^|[\s{{=:])({_PACKAGE})/")
_FOCUS_FIELDS = (
    "mFocusedApp", "topResumedActivity", "mResumedActivity", "ResumedActivity",
    "mCurrentFocus", "imeInputTarget", "mInputMethodInputTarget", "mInputMethodTarget",
    "imeLayeringTarget", "imeControlTarget", "mObscuringWindow",
)


def _sections(raw: str | bytes | None) -> dict[str, list[str]]:
    """Keep missing values and unrelated shell diagnostics in their own sections."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    sections = {}
    lines = []
    for row in (raw or "").splitlines():
        line = row.strip()
        if match := _HEADER.fullmatch(line):
            lines = sections[match[1]] = []
        elif line:
            lines.append(line)
    return sections


def _network(lines: list[str]) -> str | None:
    interfaces = {
        s for s in lines if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,14}", s)
        and not re.fullmatch(r"(?:lo|dummy\d*)", s)
    }
    return interfaces.pop() if len(interfaces) == 1 else None


def _power(lines: list[str]) -> bool | None:
    """A sleeping TV may retain an ON display flag, or run with the panel off."""
    power = "\n".join(lines)
    wake = re.search(r"^mWakefulness=(\w+)", power, re.M | re.I)
    screen = re.search(
        r"^(?:Display Power:\s*state=|mScreenState=|mScreenOn=)(\w+)", power, re.M | re.I,
    )
    state = wake[1].lower() if wake else ""
    display = screen[1].lower() if screen else ""
    if state in ("asleep", "dozing") or display in (
        "off", "false", "doze", "doze_suspend", "on_suspend",
    ):
        return False
    if state in ("awake", "dreaming") or display in ("on", "true", "vr"):
        return True
    if active := re.search(r"^mInteractive=(true|false)\b", power, re.M | re.I):
        return active[1].lower() == "true"
    return None


def _foreground(lines: list[str]) -> str | None:
    """Prefer the focused activity over transient overlays, e.g. a volume OSD."""
    candidates = {}
    for line in lines:
        field = re.split("[=:]", line, maxsplit=1)[0].strip()
        if field in _FOCUS_FIELDS and (match := _COMPONENT.search(line)):
            candidates.setdefault(field, match[1])
    return next((candidates[f] for f in _FOCUS_FIELDS if f in candidates), None)


def _volume_index(current: str, devices: str) -> int | None:
    """Read the selected output only. Android stores separate levels per route."""
    if re.fullmatch(r"[0-9]{1,4}", current):
        return int(current)
    values = {}
    for number, name, level in re.findall(
        r"(?:^|,)\s*([0-9a-f]+)\s*(?:\(([^)]+)\))?:\s*([0-9]{1,4})\b", current, re.I,
    ):
        values[number.lower()] = int(level)
        if name:
            values[name.lower()] = int(level)
    # Older firmware prints e.g. "hdmi", newer versions use "hdmi(400)".
    selected = set()
    for device in devices.lower().split(","):
        key = re.fullmatch(r"([\w-]+)\s*(?:\(([0-9a-f]+)\))?", device.strip(), re.I)
        if key:
            if key[2] in values:
                selected.add(values[key[2]])
            elif key[1] in values:
                selected.add(values[key[1]])
    if len(selected) == 1:
        return selected.pop()
    if not devices and len(set(values.values())) == 1:
        return next(iter(values.values()))
    return None


def _audio(lines: list[str]) -> tuple[float | None, int | None, bool | None]:
    fields = {}
    music = False
    for line in lines:
        if line.startswith("- "):
            if music:
                break
            music = line.startswith("- STREAM_MUSIC:")
        elif music:
            field, _, value = line.partition(":")
            fields[field] = value.strip()
    muted = {"true": True, "false": False}.get(fields.get("Muted", "").lower())
    maximum = fields.get("Max", "")
    if not re.fullmatch(r"[0-9]{1,4}", maximum) or not int(maximum):
        return None, None, muted
    maximum = int(maximum)
    index = _volume_index(fields.get("Current", ""), fields.get("Devices", ""))
    # Recent Android versions also publish the resolved stream volume.
    resolved = fields.get("streamVolume", "")
    if index is None and re.fullmatch(r"[0-9]{1,4}", resolved):
        index = int(resolved)
    level = index / maximum if index is not None and 0 <= index <= maximum else None
    return level, maximum, muted


def parse_snapshot(text: str | bytes | None) -> dict:
    """Return real values or None when a service is absent or access is denied."""
    sections = _sections(text)
    uptime = re.match(
        r"^([0-9]{1,12}(?:\.[0-9]{1,8})?)(?:\s|$)", " ".join(sections.get("UPTIME", [])),
    )
    on = _power(sections.get("POWER", []))
    level, maximum, muted = _audio(sections.get("AUDIO", []))
    return {
        "on": on,
        "app_id": _foreground(sections.get("FOCUS", [])) if on is not False else None,
        "volume_level": level,
        "volume_max": maximum,
        "is_volume_muted": muted,
        "uptime": float(uptime[1]) if uptime else None,
        "network": _network(sections.get("NETWORK", [])),
    }


def _tv_system(lines: list[str], packages: set[str], home: str | None) -> str | None:
    """Prefer platform features, even when a third-party launcher owns Home."""
    features = {
        m[1] for line in lines
        if (m := re.fullmatch(r"feature:([A-Za-z0-9._]+)(?:=[0-9]+)?", line))
    }
    if "amazon.hardware.fire_tv" in features:
        return "Fire TV"
    if "com.google.android.feature.AMATI_EXPERIENCE" in features:
        return "Google TV"
    if home in _TV_LAUNCHERS:
        return _TV_LAUNCHERS[home]
    # Older firmware may lack feature flags. Avoid guessing between launchers.
    installed = {_TV_LAUNCHERS[p] for p in _TV_LAUNCHERS if p in packages}
    if installed:
        return installed.pop() if len(installed) == 1 else None
    if features & {"android.software.leanback", "android.hardware.type.television"}:
        return "Android TV"
    return None


def parse_info(text: str | bytes | None) -> dict:
    """Extract only the selected static properties and valid app IDs."""
    sections = _sections(text)

    def prop(name):
        lines = sections.get(name, [])
        if len(lines) != 1 or len(lines[0]) > 128 or not lines[0].isprintable():
            return None
        if lines[0].lower() in {"unknown", "null", "permission denied"}:
            return None
        return lines[0]

    packages = {
        m[1] for line in sections.get("PACKAGES", [])
        if len(line) <= 263 and (m := re.fullmatch(rf"package:({_PACKAGE})", line))
    }
    info = {
        "manufacturer": prop("MANUFACTURER"),
        "model": prop("MODEL"),
        "android_version": prop("ANDROID"),
        "network": _network(sections.get("NETWORK", [])),
        "packages": tuple(sorted(packages)),
    }
    # Keep the first advertised activity, preferring the television interface.
    # Components are internal to this connection. The UI only sends package IDs.
    launchers = {}
    for section, category in (("LEANBACK", "LEANBACK_LAUNCHER"), ("LAUNCHER", "LAUNCHER")):
        for line in sections.get(section, []):
            match = _LAUNCH_COMPONENT.fullmatch(line)
            if match and match[1] in packages:
                launchers.setdefault(match[1], (category, match[2]))
    for line in sections.get("HOME", []):
        match = _LAUNCH_COMPONENT.fullmatch(line)
        if match and match[1] in packages:
            info["home_package"] = match[1]
            break
    if launchers or all("No activities found" in sections.get(key, [])
                        for key in ("LAUNCHER", "LEANBACK")):
        info["launchers"] = launchers
    if system := _tv_system(sections.get("FEATURES", []), packages, info.get("home_package")):
        info["tv_system"] = system
        if system == "Fire TV":
            # Fire OS reports its Android base release separately.
            version = re.fullmatch(
                r"Fire OS ([0-9]+(?:\.[0-9]+){0,4})(?: \([^)]+\))?", prop("FIREOS") or "",
            )
            if version:
                info["fire_os_version"] = version[1]
    return info
