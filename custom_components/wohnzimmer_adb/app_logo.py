"""Identify the current foreground app without fetching or exposing its APK."""

import re

from .const import APPS, DOMAIN

ICON_PATH = f"/{DOMAIN}/app-icons-v1"

# The filenames are fixed here. Never use a package, title or URL reported by
# a device as a path. Phone and TV variants can have different package names.
ICONS = {
    "com.amazon.tv.launcher": "fire-tv",
    "com.amazon.tv.forcedotaupdater.v2": "fire-tv",
    "com.amazon.firetv.youtube": "youtube",
    "com.amazon.firetv.youtube.kids": "youtube-kids",
    "com.amazon.firebat": "prime-video",
    "com.amazon.avod": "prime-video",
    "com.apple.atve.amazon.appletv": "apple-tv-plus",
    "com.amazon.tv.settings": "settings",
    "com.amazon.tv.settings.v2": "settings",
    "com.android.tv.settings": "settings",
    "com.google.android.tv.settings": "settings",
    "org.droidtv.playtv": "live-tv",
    "com.tcl.tv": "live-tv",
    "com.gathin.tvhome": "luma-dock",
    "com.google.android.apps.tv.launcherx": "google-tv",
    "com.google.android.videos": "google-tv",
    "com.google.android.tvlauncher": "android-robot",
    "com.google.android.apps.mediashell": "chromecast",
    "com.android.vending": "google-play",
    "com.google.android.youtube.tv": "youtube",
    "com.google.android.youtube": "youtube",
    "com.google.android.youtube.tvmusic": "youtube-music",
    "com.google.android.apps.youtube.music": "youtube-music",
    "com.google.android.youtube.tvkids": "youtube-kids",
    "com.google.android.apps.youtube.kids": "youtube-kids",
    "com.google.android.youtube.tvunplugged": "youtube-tv",
    "com.netflix.ninja": "netflix",
    "com.netflix.mediaclient": "netflix",
    "com.amazon.amazonvideo.livingroom": "prime-video",
    "com.amazon.avod.thirdpartyclient": "prime-video",
    "com.disney.disneyplus": "disney-plus",
    "com.spotify.tv.android": "spotify",
    "com.spotify.music": "spotify",
    "de.exaring.waipu": "waipu-tv",
    "com.welove.itv": "itv",
    "com.welove.itv.test": "itv",
    "org.xbmc.kodi": "kodi",
    "com.plexapp.android": "plex",
    "org.jellyfin.androidtv": "jellyfin",
    "tv.twitch.android.app": "twitch",
    "com.apple.atve.androidtv.appletv": "apple-tv-plus",
    "com.cbs.ott": "paramount-plus",
    "com.cbs.ca": "paramount-plus",
    "com.crunchyroll.crunchyroid": "crunchyroll",
    "com.stremio.one": "stremio",
    "tv.pluto.android": "pluto-tv",
}

# Additional display names do not change the set of launchable sources.
LABELS = {
    "fire-tv": "Fire TV",
    "google-tv": "Google TV",
    "chromecast": "Google Cast",
    "youtube": "YouTube",
    "youtube-music": "YouTube Music",
    "youtube-kids": "YouTube Kids",
    "youtube-tv": "YouTube TV",
    "netflix": "Netflix",
    "prime-video": "Prime Video",
    "spotify": "Spotify",
    "jellyfin": "Jellyfin",
    "twitch": "Twitch",
    "apple-tv-plus": "Apple TV",
    "paramount-plus": "Paramount+",
    "crunchyroll": "Crunchyroll",
    "stremio": "Stremio",
    "pluto-tv": "Pluto TV",
}


_DISPLAY_ONLY = {"com.amazon.tv.forcedotaupdater.v2": "Fire TV · Systemupdate"}


def display_name(package):
    """Keep the launcher, Amazon's update screen and Prime Video distinct."""
    return (_DISPLAY_ONLY.get(package) or APPS.get(package)
            or LABELS.get(ICONS.get(package)))


def package_icon(package):
    if slug := ICONS.get(package):
        return f"{ICON_PATH}/{slug}.png"
    return None


def icon_url(data):
    """Only show the app in focus, never a paused session behind HDMI or standby."""
    if not data.get("on") or not data.get("available") or data.get("hdmi_input"):
        return None
    return package_icon(data.get("app_id"))


def _short_name(package):
    """Use a readable package segment when the TV provides no display label."""
    parts = package.split(".")
    while len(parts) > 2 and parts[-1].lower() in {
        "android", "tv", "androidtv", "firetv", "app", "player", "atv", "mobile",
    }:
        parts.pop()
    label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", parts[-1].replace("_", " ")).strip()
    return label[:1].upper() + label[1:] if label else package


def launchable_apps(info):
    """Build tiles only for this TV. Avoid exposing its full package inventory."""
    installed = set(info.get("packages", ()))
    launchers = info.get("launchers")
    if launchers is None:
        # Older Fire OS builds may not support package activity queries.
        candidates = installed.intersection(APPS.keys() | ICONS.keys())
        candidates.discard("com.google.android.apps.mediashell")
    else:
        candidates = installed.intersection(launchers)
    tiles = []
    for package in sorted(candidates - _DISPLAY_ONLY.keys()):
        tiles.append({
            "package": package,
            "name": display_name(package) or _short_name(package),
            "icon": package_icon(package),
        })
    tiles.sort(key=lambda t: (not t["icon"], t["name"].casefold()))
    return tiles
