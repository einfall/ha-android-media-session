"""Set up a standalone, authenticated ADB connection to an Android TV."""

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
_PLAYERS = ("tv_player", "audio_player")
_EXCLUDED = {DOMAIN, "androidtv", "androidtv_remote"}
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


def _valid_player(item):
    return (item is not None and not item.disabled_by and item.platform not in _EXCLUDED
            and item.entity_id.startswith("media_player."))


class TVFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one TV per endpoint and preserve its identity on reconfiguration."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._configure("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._configure("reconfigure", user_input, self._get_reconfigure_entry())

    def _defaults(self, entry):
        """Keep valid optional players, including ones renamed since initial setup."""
        if entry is None:
            return {}
        data = entry.data
        suggested = {"name": entry.title}
        if data.get("mode") == "direct":
            suggested.update({key: data[key] for key in ("host", "port", "wake_mac") if key in data})
        registry = er.async_get(self.hass)
        for field in _PLAYERS:
            if key := data.get(field + "_registry_id") or data.get(field):
                item = registry.async_get(key)
                if _valid_player(item):
                    suggested[field] = item.entity_id
        return suggested

    def _form(self, step, suggested, errors):
        exclude = [
            item.entity_id for item in er.async_get(self.hass).entities.values()
            if item.platform in _EXCLUDED and item.entity_id.startswith("media_player.")
        ]
        fields = {
            vol.Required("name", default=suggested.get("name", "Android TV Plus")): str,
            vol.Required("host"): str,
            vol.Required("port", default=suggested.get("port", _PORT)): cv.port,
            vol.Optional("wake_mac"): str,
        }
        for field in _PLAYERS:
            fields[vol.Optional(field)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="media_player", exclude_entities=exclude)
            )
        return self.async_show_form(
            step_id=step,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), suggested),
            errors=errors,
        )

    async def _configure(self, step, user_input, entry=None):
        if user_input is None:
            return self._form(step, self._defaults(entry), {})

        errors = {}
        host, port = _endpoint(user_input)
        name = user_input["name"].strip()
        data = {"name": name, "host": host, "port": port, "mode": "direct"}
        if not name:
            errors["name"] = "invalid"
        if not host:
            errors["host"] = "invalid_host"
        if mac := user_input.get("wake_mac", "").strip():
            try:
                data["wake_mac"] = normalize_mac(mac)
            except ValueError:
                errors["wake_mac"] = "invalid_mac"
        registry = er.async_get(self.hass)
        for field in _PLAYERS:
            if entity_id := user_input.get(field):
                item = registry.async_get(entity_id)
                if not _valid_player(item):
                    errors[field] = "invalid_target"
                else:
                    data[field] = item.entity_id
                    data[field + "_registry_id"] = item.id
        if errors:
            return self._form(step, user_input, errors)

        endpoint = host, port
        if any(e is not entry and _endpoint(e.data) == endpoint
               for e in self._async_current_entries(include_ignore=False)):
            return self.async_abort(reason="already_configured")
        # Never contend with another ADB client for this TV's socket.
        stock = self.hass.config_entries.async_entries(
            "androidtv", include_ignore=False, include_disabled=False
        )
        if any(_endpoint(e.data) == endpoint for e in stock):
            return self._form(step, user_input, {"base": "adb_in_use"})

        old = entry.data if entry else {}
        if old.get("mode") == "direct" and _endpoint(old) == endpoint:
            # Do not open a second socket or rotate the approved key on a live TV.
            if old.get("use_ha_key"):
                data["use_ha_key"] = True
        else:
            guard = {"adb_endpoint": f"[{host}]:{port}"}
            if self._async_in_progress(include_uninitialized=True, match_context=guard):
                return self.async_abort(reason="already_in_progress")
            self.context.update(guard)
            probe = DirectADB(self.hass, host, port)
            try:
                await probe.connect()
            except ADBError as exc:
                self.context.pop("adb_endpoint", None)
                return self._form(step, user_input, {"base": exc.reason})
            finally:
                await probe.close()

        if entry:
            return self.async_update_reload_and_abort(entry, title=name, data=data)
        # A configurable network address must not become an entity identifier.
        await self.async_set_unique_id(uuid4().hex)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=name, data=data)
