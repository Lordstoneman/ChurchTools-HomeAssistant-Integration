"""Kalender-Entities: alle Events + nur meine Dienste."""
from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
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
            ChurchToolsCalendar(coordinator, entry, only_mine=False),
            ChurchToolsCalendar(coordinator, entry, only_mine=True),
        ]
    )


class ChurchToolsCalendar(CoordinatorEntity[ChurchToolsCoordinator], CalendarEntity):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ChurchToolsCoordinator, entry: ConfigEntry, only_mine: bool
    ) -> None:
        super().__init__(coordinator)
        self._only_mine = only_mine
        self._attr_name = "Meine Dienste" if only_mine else "Veranstaltungen"
        self._attr_unique_id = f"{entry.entry_id}_{'mine' if only_mine else 'all'}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="ChurchTools",
            manufacturer="ChurchTools",
        )

    def _filter(self, events: list[ChurchEvent]) -> list[ChurchEvent]:
        return [e for e in events if e.my_services] if self._only_mine else events

    def _to_calendar_event(self, ev: ChurchEvent) -> CalendarEvent:
        if self._only_mine:
            mine = ", ".join(s.service_name for s in ev.my_services)
            summary = f"{ev.name} – {mine}"
        else:
            summary = ev.name
        parts = [p for p in (ev.description, ev.services_text(), ev.link) if p]
        if ev.all_day:
            start = dt_util.as_local(ev.start).date()
            end = dt_util.as_local(ev.end).date()
            if end <= start:
                end = start + timedelta(days=1)
        else:
            start, end = ev.start, ev.end
        return CalendarEvent(
            start=start,
            end=end,
            summary=summary,
            description="\n\n".join(parts) or None,
            uid=ev.uid or str(ev.id),
        )

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        for ev in self._filter(self.coordinator.data or []):
            if ev.end > now:
                return self._to_calendar_event(ev)
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        events = await self.coordinator.async_fetch_events(
            start_date.date() - timedelta(days=1),
            end_date.date() + timedelta(days=1),
        )
        return [
            self._to_calendar_event(e)
            for e in self._filter(events)
            if e.end > start_date and e.start < end_date
        ]
