"""Local, fixed Android commands. Never execute arbitrary user input."""

DOMAIN = "wohnzimmer_adb"
DATA_MORE_INFO = f"{DOMAIN}_more_info"
POLL_COMMAND = (
    "cat /proc/uptime; dumpsys media_session | grep -Ei 'Sessions Stack|Media button session|"
    "^[[:space:]]*(package=|active=|state=PlaybackState|metadata:|metadata=|android.media.metadata.|"
    "duration=|artist=|album=|title=|subtitle=|description=)' | cut -c 1-1024 | head -n 180"
)

APPS = {
    "com.gathin.tvhome": "Luma Dock",
    "com.google.android.youtube.tv": "YouTube",
    "com.netflix.ninja": "Netflix",
    "com.amazon.amazonvideo.livingroom": "Prime Video",
    "de.exaring.waipu": "waipu.tv",
    "ar.tvplayer.tv": "TiviMate",
    "com.welove.itv": "iTV",
    "com.welove.itv.test": "iTV Test",
    "org.droidtv.playtv": "Live-TV",
    "com.tcl.tv": "Live-TV",
    "com.amazon.tv.launcher": "Fire TV",
    "com.amazon.firetv.youtube": "YouTube",
    "com.amazon.firetv.youtube.kids": "YouTube Kids",
    "com.amazon.firebat": "Prime Video",
    "com.amazon.avod": "Prime Video",
    "com.apple.atve.amazon.appletv": "Apple TV",
    "com.amazon.venezia": "Amazon Appstore",
    "com.amazon.tv.settings": "Einstellungen",
    "com.amazon.tv.settings.v2": "Einstellungen",
    "com.google.android.tvlauncher": "Android TV Home",
    "com.google.android.apps.tv.launcherx": "Google TV",
    "com.android.tv.settings": "Einstellungen",
    "com.google.android.tv.settings": "Einstellungen",
    "com.android.vending": "Play Store",
    "com.disney.disneyplus": "Disney+",
    "com.spotify.tv.android": "Spotify",
    "org.xbmc.kodi": "Kodi",
    "com.plexapp.android": "Plex",
}

# Android KeyEvent name and number for direct ADB.
KEYS = {
    "HOME": ("HOME", 3), "BACK": ("BACK", 4), "MENU": ("MENU", 82),
    "UP": ("DPAD_UP", 19), "DOWN": ("DPAD_DOWN", 20),
    "LEFT": ("DPAD_LEFT", 21), "RIGHT": ("DPAD_RIGHT", 22),
    "CENTER": ("DPAD_CENTER", 23), "ENTER": ("ENTER", 66),
    "PLAY_PAUSE": ("MEDIA_PLAY_PAUSE", 85), "PLAY": ("MEDIA_PLAY", 126),
    "PAUSE": ("MEDIA_PAUSE", 127), "STOP": ("MEDIA_STOP", 86),
    "NEXT": ("MEDIA_NEXT", 87), "PREVIOUS": ("MEDIA_PREVIOUS", 88),
    "REWIND": ("MEDIA_REWIND", 89), "FAST_FORWARD": ("MEDIA_FAST_FORWARD", 90),
    "CHANNEL_UP": ("CHANNEL_UP", 166), "CHANNEL_DOWN": ("CHANNEL_DOWN", 167),
    "GUIDE": ("GUIDE", 172), "INFO": ("INFO", 165), "SETTINGS": ("SETTINGS", 176),
    "INPUT": ("TV_INPUT", 178), "TV": ("TV", 170), "SEARCH": ("SEARCH", 84),
    **{f"HDMI_{i}": (f"TV_INPUT_HDMI_{i}", 242 + i) for i in range(1, 5)},
    "CAPTIONS": ("CAPTIONS", 175), "APP_SWITCH": ("APP_SWITCH", 187),
    "RED": ("PROG_RED", 183), "GREEN": ("PROG_GREEN", 184),
    "YELLOW": ("PROG_YELLOW", 185), "BLUE": ("PROG_BLUE", 186),
    **{str(i): (str(i), 7 + i) for i in range(10)},
}
ALIASES = {code: key for key, (code, _) in KEYS.items()}
ALIASES.update({"OK": "CENTER", "SELECT": "CENTER", "VOLUME_MUTE": "MUTE"})
AUDIO = {"VOLUME_UP", "VOLUME_DOWN", "MUTE"}
COMMANDS = set(KEYS) | AUDIO | {"POWER"}
