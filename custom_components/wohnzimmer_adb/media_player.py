"""A single Android TV player with real session metadata and selectable audio."""

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature as F,
    MediaPlayerState as S,
)

from .app_logo import icon_url
from .const import DATA_MORE_INFO
from .coordinator import TVEntity

PARALLEL_UPDATES = 0
STATES = {
    "playing": S.PLAYING, "paused": S.PAUSED, "buffering": S.BUFFERING,
    "connecting": S.BUFFERING, "rewinding": S.PLAYING,
    "fast_forwarding": S.PLAYING, "stopped": S.IDLE, "none": S.IDLE,
}


async def async_setup_entry(hass, entry, async_add_entities):
    player = TVPlayer(entry.runtime_data, "player")
    player.more_info = hass.data.get(DATA_MORE_INFO)
    async_add_entities([player])


class TVPlayer(TVEntity, MediaPlayerEntity):
    """Expose native HA transport and audio controls."""

    more_info: str | None = None
    _unrecorded_attributes = getattr(MediaPlayerEntity, "_unrecorded_attributes", frozenset()) | frozenset(
        {"launchable_apps"}
    )
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = (
        F.TURN_ON | F.TURN_OFF | F.PAUSE | F.PLAY | F.STOP | F.NEXT_TRACK |
        F.PREVIOUS_TRACK | F.VOLUME_MUTE | F.VOLUME_STEP | F.VOLUME_SET |
        F.SELECT_SOURCE
    )

    @property
    def state(self):
        data = self.coordinator.data
        if not data["on"]:
            return S.OFF
        if data.get("hdmi_input"):
            return S.ON
        state = data["session"].get("state")
        return STATES.get(state, S.ON)

    @property
    def volume_level(self):
        return self.coordinator.audio.get("volume_level")

    @property
    def is_volume_muted(self):
        return self.coordinator.audio.get("is_volume_muted")

    @property
    def source(self):
        return self.coordinator.data.get("source")

    @property
    def source_list(self):
        return list(self.coordinator.data.get("inputs", ())) + list(self.coordinator.apps)

    @property
    def app_name(self):
        # HA's player row displays app_name. Show the selected hardware
        # input there, while app_id and the App sensor retain the TV app.
        data = self.coordinator.data
        return data.get("hdmi_input") or data.get("app")

    @property
    def app_id(self):
        return self.coordinator.data.get("app_id")

    @property
    def media_title(self):
        data = self.coordinator.data
        return (data.get("hdmi", {}).get("hdmi_device") or data.get("hdmi_input")
                or data["session"].get("title"))

    @property
    def media_image_hash(self):
        return self.coordinator.data.get("cover_digest")

    @property
    def media_image_local(self):
        """Use HA's standard media proxy for artwork and a local logo otherwise."""
        if self.media_image_hash:
            return super().media_image_local
        return icon_url(self.coordinator.data)

    async def async_get_media_image(self):
        if (logo := self.coordinator.hdmi_logo) is not None:
            return logo.content, logo.mime
        if (picture := self.coordinator.itv.primary) is not None:
            return picture.content, picture.mime
        if (content := self.coordinator.wallpaper_cover.content) is not None:
            return content, "image/jpeg"
        return None, None

    @property
    def media_artist(self):
        data = self.coordinator.data
        if data.get("hdmi_input"):
            return data["hdmi_input"] if data.get("hdmi", {}).get("hdmi_device") else None
        return data["session"].get("artist")

    @property
    def media_album_name(self):
        data = self.coordinator.data
        return None if data.get("hdmi_input") else data["session"].get("album")

    @property
    def media_duration(self):
        if self.coordinator.data.get("hdmi_input"):
            return None
        ms = self.coordinator.data["session"].get("duration_ms")
        return int(ms / 1000) if ms else None

    @property
    def media_position(self):
        return self.coordinator.data.get("position")

    @property
    def media_position_updated_at(self):
        return self.coordinator.data.get("timestamp")

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        fields = {"session_" + k: v for k, v in data["session"].items()
                  if k not in ("media_id", "updated_ms", "buffered_position_ms", "position_ms")}
        fields["session_status"] = data["status"]
        fields.update(data.get("hdmi", {}))
        if app_icon := icon_url(data):
            fields["app_icon"] = app_icon
            if not self.media_image_hash:
                fields["artwork_type"] = "app_icon"
        if data.get("artwork_type"):
            fields["artwork_type"] = data["artwork_type"]
        fields["connection_mode"] = "direct"
        fields["launchable_apps"] = data.get("diagnostics", {}).get("launchable_apps", [])
        if self.more_info:
            fields["custom_ui_more_info"] = self.more_info
        fields["volume_source"] = ("direct" if self.coordinator.direct_audio
                                   else self.coordinator.target("audio_player"))
        return fields

    async def async_turn_on(self):
        await self.coordinator.power(True)

    async def async_turn_off(self):
        await self.coordinator.power(False)

    async def async_select_source(self, source):
        await self.coordinator.source(source)

    async def async_set_volume_level(self, volume):
        await self.coordinator.service("audio_player", "volume_set", volume_level=volume)

    async def async_mute_volume(self, mute):
        await self.coordinator.service("audio_player", "volume_mute", is_volume_muted=mute)

    async def async_volume_up(self):
        await self.coordinator.key("VOLUME_UP")

    async def async_volume_down(self):
        await self.coordinator.key("VOLUME_DOWN")

    async def async_media_play(self):
        await self.coordinator.key("PLAY")

    async def async_media_pause(self):
        await self.coordinator.key("PAUSE")

    async def async_media_play_pause(self):
        await self.coordinator.key("PLAY_PAUSE")

    async def async_media_stop(self):
        await self.coordinator.key("STOP")

    async def async_media_previous_track(self):
        await self.coordinator.key("PREVIOUS")

    async def async_media_next_track(self):
        await self.coordinator.key("NEXT")
