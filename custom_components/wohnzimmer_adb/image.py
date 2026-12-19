"""Expose iTV artwork, the active HDMI logo and Luma Dock previews."""

from homeassistant.components.image import ImageEntity

from .coordinator import TVEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        TVPicture(entry.runtime_data, "poster", "Senderlogo oder Cover"),
        TVPicture(entry.runtime_data, "background", "Sendungsbild oder Hintergrund"),
    ])


class TVPicture(TVEntity, ImageEntity):
    """Let HA serve the actual bitmap with its standard authenticated image proxy."""

    def __init__(self, coordinator, key, name):
        ImageEntity.__init__(self, coordinator.hass)
        TVEntity.__init__(self, coordinator, key)
        self._key = key
        self._attr_name = name

    @property
    def picture(self):
        if self._key == "poster" and self.coordinator.hdmi_logo is not None:
            return self.coordinator.hdmi_logo
        if self._key == "background" and self.coordinator.data.get("artwork_type") == "wallpaper":
            wallpaper = self.coordinator.wallpaper_cover
            return wallpaper if wallpaper.content is not None else None
        return getattr(self.coordinator.itv, self._key)

    @property
    def available(self):
        return super().available and self.picture is not None

    @property
    def image_last_updated(self):
        return self.picture.updated if self.picture else None

    @property
    def content_type(self):
        return self.picture.mime if self.picture else "image/jpeg"

    async def async_image(self):
        return self.picture.content if self.available else None
