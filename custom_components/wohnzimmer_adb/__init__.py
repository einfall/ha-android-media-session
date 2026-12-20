"""Connect directly to each Android TV using the local ADB client."""

from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .coordinator import TVCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.MEDIA_PLAYER, Platform.REMOTE, Platform.SENSOR, Platform.IMAGE]


async def async_setup_entry(hass, entry):
    if not entry.data.get("host") or not entry.data.get("port"):
        # A previous bridge entry has no TV address. Preserve its identity and
        # let the owner supply the address via Reconfigure, never guess a TV.
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="direct_setup_required"
        )
    tv = TVCoordinator(hass, entry)
    entry.runtime_data = tv
    await tv.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    tv.listen()
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
