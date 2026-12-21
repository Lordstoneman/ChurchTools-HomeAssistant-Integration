"""ChurchTools-Integration für Home Assistant."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import ChurchToolsApi, ChurchToolsError
from .const import CONF_TOKEN, CONF_URL, DOMAIN
from .coordinator import ChurchToolsCoordinator

PLATFORMS = ["calendar", "sensor", "binary_sensor"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_GET_AGENDA = "get_agenda"
GET_AGENDA_SCHEMA = vol.Schema(
    {
        vol.Optional("event_id"): vol.Coerce(int),
        vol.Optional("scope", default="next_service"): vol.In(
            ["next_service", "next_event"]
        ),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def handle_get_agenda(call: ServiceCall) -> ServiceResponse:
        coordinator: ChurchToolsCoordinator | None = next(
            iter(hass.data.get(DOMAIN, {}).values()), None
        )
        if coordinator is None:
            raise ServiceValidationError("ChurchTools ist nicht eingerichtet")

        event_id = call.data.get("event_id")
        ev = None
        if event_id is None:
            ev = coordinator.next_event(call.data["scope"] == "next_service")
            if ev is None:
                raise ServiceValidationError("Kein passendes Event gefunden")
            event_id = ev.id
        else:
            ev = next((e for e in coordinator.data or [] if e.id == event_id), None)

        try:
            agenda = await coordinator.async_get_agenda(event_id)
        except ChurchToolsError as err:
            raise HomeAssistantError(f"Ablaufplan nicht abrufbar: {err}") from err

        return {
            "event": {
                "id": event_id,
                "name": ev.name if ev else None,
                "start": ev.start.isoformat() if ev else None,
                "end": ev.end.isoformat() if ev else None,
            },
            "agenda": agenda.as_dict() if agenda else None,
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_AGENDA,
        handle_get_agenda,
        schema=GET_AGENDA_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    api = ChurchToolsApi(
        async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN]
    )
    coordinator = ChurchToolsCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return ok
