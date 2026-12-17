"""Sensoren: nächstes Event / nächster eigener Dienst (für Automationen)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import ChurchEvent, ChurchToolsCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: ChurchToolsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            NextSensor(coordinator, entry, only_mine=False),
            NextSensor(coordinator, entry, only_mine=True),
            AgendaSensor(coordinator, entry, only_mine=True),
            AgendaSensor(coordinator, entry, only_mine=False),
        ]
    )


class NextSensor(CoordinatorEntity[ChurchToolsCoordinator], SensorEntity):
    """State = Startzeit (Timestamp) -> direkt als Zeit-Trigger mit Offset nutzbar."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(
        self, coordinator: ChurchToolsCoordinator, entry: ConfigEntry, only_mine: bool
    ) -> None:
        super().__init__(coordinator)
        self._only_mine = only_mine
        self._attr_name = "Nächster Dienst" if only_mine else "Nächstes Event"
        self._attr_unique_id = f"{entry.entry_id}_next_{'mine' if only_mine else 'all'}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="ChurchTools"
        )

    @property
    def _next(self) -> ChurchEvent | None:
        now = dt_util.now()
        for ev in self.coordinator.data or []:
            if ev.end > now and (not self._only_mine or ev.my_services):
                return ev
        return None

    @property
    def native_value(self) -> datetime | None:
        return self._next.start if self._next else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ev = self._next
        if ev is None:
            return {}
        return {
            "event_name": ev.name,
            "end": ev.end.isoformat(),
            "calendar": ev.calendar,
            "description": ev.description,
            "link": ev.link,
            "my_services": [s.service_name for s in ev.my_services],
            "team": [s.as_dict() for s in ev.services],
        }


class AgendaSensor(CoordinatorEntity[ChurchToolsCoordinator], SensorEntity):
    """Ablaufplan des nächsten Dienstes / Events. State = Anzahl Elemente."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:format-list-numbered"

    def __init__(
        self, coordinator: ChurchToolsCoordinator, entry: ConfigEntry, only_mine: bool
    ) -> None:
        super().__init__(coordinator)
        self._only_mine = only_mine
        self._attr_name = (
            "Ablaufplan nächster Dienst" if only_mine else "Ablaufplan nächstes Event"
        )
        self._attr_unique_id = f"{entry.entry_id}_agenda_{'mine' if only_mine else 'all'}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="ChurchTools"
        )

    @property
    def _event(self) -> ChurchEvent | None:
        return self.coordinator.next_event(self._only_mine)

    @property
    def _agenda(self):
        ev = self._event
        return self.coordinator.agendas.get(ev.id) if ev else None

    @property
    def native_value(self) -> int | None:
        if self._event is None:
            return None
        agenda = self._agenda
        return len(agenda.items) if agenda else 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ev = self._event
        if ev is None:
            return {}
        attrs: dict[str, Any] = {
            "event_id": ev.id,
            "event_name": ev.name,
            "event_start": ev.start.isoformat(),
            "has_agenda": False,
        }
        agenda = self._agenda
        if agenda:
            attrs.update(
                has_agenda=True,
                final=agenda.is_final,
                plan_text=agenda.plan_text(),
                items=[i.as_dict() for i in agenda.items],
            )
        return attrs
