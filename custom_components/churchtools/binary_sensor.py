"""Binary-Sensor: Habe ich heute Dienst?"""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import ChurchToolsCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ServiceTodaySensor(hass.data[DOMAIN][entry.entry_id], entry)])


class ServiceTodaySensor(CoordinatorEntity[ChurchToolsCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Service Today"

    def __init__(self, coordinator: ChurchToolsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_service_today"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="ChurchTools"
        )

    def _today(self):
        today = dt_util.now().date()
        return [
            e
            for e in self.coordinator.data or []
            if e.my_services and dt_util.as_local(e.start).date() == today
        ]

    @property
    def is_on(self) -> bool:
        return bool(self._today())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "events": [
                {
                    "event_name": e.name,
                    "start": e.start.isoformat(),
                    "my_services": [s.service_name for s in e.my_services],
                }
                for e in self._today()
            ]
        }
