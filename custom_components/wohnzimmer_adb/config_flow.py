"""Pick existing Home Assistant entities. No second pairing or stored password."""

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import entity_registry as er, selector

from .const import DOMAIN


def _entity(domain="media_player", integration=None):
    schema = {"domain": domain}
    if integration:
        schema["integration"] = integration
    return selector.EntitySelector(selector.EntitySelectorConfig(**schema))


class TVFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """One TV per ADB entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            registry = er.async_get(self.hass)
            adb = registry.async_get(data["adb_player"])
            if not adb or adb.platform != "androidtv" or not adb.config_entry_id:
                errors["adb_player"] = "invalid"
            elif not data["name"].strip():
                errors["name"] = "invalid"
            else:
                data["adb_entry"] = adb.config_entry_id
                await self.async_set_unique_id(adb.config_entry_id)
                self._abort_if_unique_id_configured()
                for field in ("adb_player", "tv_player", "tv_remote", "audio_player"):
                    if not data.get(field):
                        continue
                    item = registry.async_get(data[field])
                    if not item or item.platform == DOMAIN or item.disabled_by:
                        errors[field] = "invalid"
                    else:
                        data[field + "_registry_id"] = item.id
                if not errors:
                    return self.async_create_entry(title=data["name"].strip(), data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("name", default="Android TV Plus"): str,
                vol.Required("adb_player"): _entity(integration="androidtv"),
                vol.Optional("tv_remote"): _entity("remote", "androidtv_remote"),
                vol.Optional("tv_player"): _entity(),
                vol.Optional("audio_player"): _entity(),
            }),
            errors=errors,
        )
