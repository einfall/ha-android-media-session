"""Connect directly to each Android TV using the local ADB client."""

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from .app_logo import ICON_PATH
from .const import DATA_MORE_INFO, DOMAIN
from .coordinator import TVCoordinator
from .diagnostic_cache import store_key

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.MEDIA_PLAYER, Platform.REMOTE, Platform.SENSOR, Platform.IMAGE]


async def async_setup(hass, config):
    """Serve the TV dialog once per HA instance, including outside dashboards."""
    if "frontend" not in hass.config.components:
        return True

    version = (await async_get_integration(hass, DOMAIN)).version
    url = f"/{DOMAIN}/remote-{version}.js"
    path = Path(__file__).with_name("remote.js")
    try:
        await hass.http.async_register_static_paths([
            StaticPathConfig(url, str(path), True),
            StaticPathConfig(ICON_PATH, str(path.with_name("app_icons")), True),
        ])
        add_extra_js_url(hass, url)
    except (OSError, RuntimeError, ValueError):
        _LOGGER.exception("Cannot load the TV remote UI, keeping the default player dialog")
    else:
        hass.data[DATA_MORE_INFO] = "wohnzimmer-adb-more-info"
    return True


async def async_setup_entry(hass, entry):
    if not entry.data.get("host") or not entry.data.get("port"):
        # A previous bridge entry has no TV address. Preserve its identity and
        # let the owner supply the address via Reconfigure, never guess a TV.
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="direct_setup_required"
        )
    tv = TVCoordinator(hass, entry)
    entry.runtime_data = tv
    await tv.diagnostic_cache.async_load(
        Store(hass, 1, store_key(entry)), tv.direct.host, tv.direct.port
    )
    await tv.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    tv.listen()
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    """Drop the stored device facts when the user removes this TV."""
    await Store(hass, 1, store_key(entry)).async_remove()
