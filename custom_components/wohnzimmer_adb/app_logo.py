"""Identify the current foreground app without fetching or exposing its APK."""

from .const import DOMAIN

ICON_PATH = f"/{DOMAIN}/app-icons-v1"

# The filenames are fixed here. Never use a package, title or URL reported by
# a device as a path. Phone and TV variants can have different package names.
ICONS = {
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


def icon_url(data):
    """Only show the app in focus, never a paused session behind HDMI or standby."""
    if not data.get("on") or not data.get("available") or data.get("hdmi_input"):
        return None
    if slug := ICONS.get(data.get("app_id")):
        return f"{ICON_PATH}/{slug}.png"
    return None
