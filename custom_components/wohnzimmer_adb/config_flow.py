"""Connect directly to a TV or reuse a Home Assistant ADB entry."""

from ipaddress import ip_address
import re
from uuid import uuid4

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import config_validation as cv, entity_registry as er, selector

from .const import DOMAIN
from .transport import ADBError, DirectADB, normalize_mac

_PORT = 5555
_BRIDGE_FIELDS = (
    "adb_entry", "adb_player", "adb_player_registry_id", "tv_remote", "tv_remote_registry_id"
)
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _host(value):
    """Canonicalize IP literals and DNS names without network I/O."""
    host = value.strip().lower()
    try:
        address = ip_address(host)
    except ValueError:
        host = host.removesuffix(".")
        if (len(host) > 253 or re.fullmatch(r"[0-9.]+", host)
                or not all(_LABEL.fullmatch(label) for label in host.split("."))):
            return None
        return host
    if address.is_unspecified or address.is_multicast or "%" in host:
        return None
    return str(address)


def _endpoint(data):
    return _host(data.get("host") or ""), int(data.get("port") or _PORT)


def _entity(domain="media_player", integration=None):
    schema = {"domain": domain}
    if integration:
        schema["integration"] = integration
    return selector.EntitySelector(selector.EntitySelectorConfig(**schema))


class TVFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Keep the original config entry and entity identities on mode changes."""

    VERSION = 1
    _entry = None

    async def async_step_user(self, user_input=None):
        return await self._choose("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        self._entry = self._get_reconfigure_entry()
        return await self._choose("reconfigure", user_input)

    async def _choose(self, step, user_input):
        if user_input is not None:
            if user_input["mode"] == "direct":
                return await self.async_step_direct()
            return await self.async_step_legacy()
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema({
                vol.Required("mode", default="direct"): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["direct", "legacy"], translation_key="mode"
                    )
                ),
            }),
        )

    def _defaults(self):
        """Resolve the current entity IDs even if entities have been renamed."""
        if self._entry is None:
            return {}
        data = self._entry.data
        defaults = {**data.get("legacy", {}), **data, "name": self._entry.title}
        registry = er.async_get(self.hass)
        for field in ("adb_player", "tv_remote", "tv_player", "audio_player"):
            if uid := defaults.get(field + "_registry_id"):
                item = registry.async_get(uid)
                if item:
                    defaults[field] = item.entity_id
                else:
                    defaults.pop(field, None)
        if data.get("mode") != "direct" and data.get("adb_entry"):
            if source := self.hass.config_entries.async_get_entry(data["adb_entry"]):
                defaults["host"], defaults["port"] = _endpoint(source.data)
            defaults["use_ha_key"] = True
        return defaults

    def _validate_common(self, data):
        errors = {}
        data["name"] = data["name"].strip()
        if not data["name"]:
            errors["name"] = "invalid"
        registry = er.async_get(self.hass)
        for field in ("adb_player", "tv_remote", "tv_player", "audio_player"):
            if not data.get(field):
                continue
            item = registry.async_get(data[field])
            restoring = (
                field == "adb_player" and self._entry is not None and item
                and item.disabled_by == "config_entry"
                and item.id == self._entry.data.get("legacy", {}).get("adb_player_registry_id")
            )
            if not item or item.platform == DOMAIN or (item.disabled_by and not restoring):
                errors[field] = "invalid"
            elif field == "adb_player" and (
                item.platform != "androidtv" or not item.config_entry_id
            ):
                errors[field] = "invalid"
            elif field == "tv_remote" and item.platform != "androidtv_remote":
                errors[field] = "invalid"
            elif data["mode"] == "direct" and item.platform in ("androidtv", "androidtv_remote"):
                errors[field] = "invalid_target"
            else:
                data[field + "_registry_id"] = item.id
                if field == "adb_player":
                    data["adb_entry"] = item.config_entry_id
        return errors

    def _form(self, mode, user_input, errors):
        suggested = user_input if user_input is not None else self._defaults()
        fields = {vol.Required("name", default=suggested.get("name", "Android TV Plus")): str}
        if mode == "direct":
            fields.update({
                vol.Required("host"): str,
                vol.Required("port", default=suggested.get("port", _PORT)): cv.port,
                vol.Required("use_ha_key", default=suggested.get("use_ha_key", False)): bool,
                vol.Optional("wake_mac"): str,
            })
        else:
            fields.update({
                vol.Required("adb_player"): _entity(integration="androidtv"),
                vol.Optional("tv_remote"): _entity("remote", "androidtv_remote"),
            })
        fields.update({
            vol.Optional("tv_player"): _entity(),
            vol.Optional("audio_player"): _entity(),
        })
        return self.async_show_form(
            step_id=mode,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), suggested),
            errors=errors,
        )

    def _others(self):
        return (entry for entry in self._async_current_entries(include_ignore=False)
                if entry is not self._entry)

    async def _finish(self, data):
        if self._entry is not None:
            return self.async_update_reload_and_abort(
                self._entry, title=data["name"], data=data
            )
        # A configurable network address must not become an entity identifier.
        await self.async_set_unique_id(data.get("adb_entry") or uuid4().hex)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=data["name"], data=data)

    async def async_step_legacy(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = {**user_input, "mode": "legacy"}
            errors = self._validate_common(data)
            if not errors:
                source = self.hass.config_entries.async_get_entry(data["adb_entry"])
                if any(
                    e.data.get("adb_entry") == data["adb_entry"]
                    or (source and e.data.get("mode") == "direct"
                        and _endpoint(e.data) == _endpoint(source.data))
                    for e in self._others()
                ):
                    return self.async_abort(reason="already_configured")
                return await self._finish(data)
        return self._form("legacy", user_input, errors)

    async def async_step_direct(self, user_input=None):
        if user_input is None:
            return self._form("direct", None, {})
        data = {**user_input, "mode": "direct"}
        errors = self._validate_common(data)
        host, port = _endpoint(data)
        if not host:
            errors["host"] = "invalid_host"
        if mac := data.pop("wake_mac", "").strip():
            try:
                data["wake_mac"] = normalize_mac(mac)
            except ValueError:
                errors["wake_mac"] = "invalid_mac"
        if errors:
            return self._form("direct", user_input, errors)
        data.update(host=host, port=port)
        endpoint = host, port
        if any(e.data.get("mode") == "direct" and _endpoint(e.data) == endpoint
               for e in self._others()):
            return self.async_abort(reason="already_configured")
        stock = self.hass.config_entries.async_entries(
            "androidtv", include_ignore=False, include_disabled=False
        )
        if any(_endpoint(e.data) == endpoint for e in stock):
            return self._form("direct", user_input, {"base": "adb_in_use"})

        old = self._entry.data if self._entry else {}
        # Keep the inactive bridge choices for a user-initiated switch back.
        legacy = old.get("legacy", old)
        if legacy.get("adb_entry"):
            data["legacy"] = {k: legacy[k] for k in _BRIDGE_FIELDS if k in legacy}
        if old.get("mode") != "direct" or _endpoint(old) != endpoint:
            probe = DirectADB(self.hass, host, port, use_ha_key=data["use_ha_key"])
            try:
                await probe.connect()
            except ADBError as exc:
                return self._form("direct", user_input, {"base": exc.reason})
            finally:
                await probe.close()
        return await self._finish(data)
