"""DataUpdateCoordinator + Datenmodell."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ChurchToolsApi, ChurchToolsAuthError, ChurchToolsError
from .const import (
    CONF_DAYS_AHEAD,
    CONF_SCAN_INTERVAL,
    DEFAULT_DAYS_AHEAD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class ChurchService:
    service_name: str
    person_name: str
    person_id: int | None
    agreed: bool | None
    is_me: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "service": self.service_name,
            "person": self.person_name,
            "agreed": self.agreed,
            "is_me": self.is_me,
        }


@dataclass
class ChurchEvent:
    id: int
    name: str
    start: datetime
    end: datetime
    description: str
    calendar: str
    link: str | None
    services: list[ChurchService] = field(default_factory=list)

    @property
    def my_services(self) -> list[ChurchService]:
        return [s for s in self.services if s.is_me]

    def services_text(self) -> str:
        lines = []
        for s in self.services:
            mark = " (ich)" if s.is_me else ""
            lines.append(f"{s.service_name}: {s.person_name}{mark}")
        return "\n".join(lines)


class ChurchToolsCoordinator(DataUpdateCoordinator[list[ChurchEvent]]):
    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, api: ChurchToolsApi
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(
                minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.api = api
        self.days_ahead: int = entry.options.get(CONF_DAYS_AHEAD, DEFAULT_DAYS_AHEAD)
        self.me_id: int | None = None
        self.service_names: dict[int, str] = {}

    async def _ensure_meta(self) -> None:
        if self.me_id is None:
            me = await self.api.whoami()
            self.me_id = me.get("id")
        if not self.service_names:
            self.service_names = {
                s["id"]: s.get("name", str(s["id"]))
                for s in await self.api.services()
                if "id" in s
            }

    async def _async_update_data(self) -> list[ChurchEvent]:
        try:
            today = dt_util.now().date()
            return await self.async_fetch_events(
                today, today + timedelta(days=self.days_ahead)
            )
        except ChurchToolsAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ChurchToolsError as err:
            raise UpdateFailed(str(err)) from err

    async def async_fetch_events(self, start: date, end: date) -> list[ChurchEvent]:
        """Events im Zeitraum holen (wird auch vom Kalender für beliebige Bereiche genutzt)."""
        await self._ensure_meta()
        raw_events = await self.api.events(start, end)
        events = [e for raw in raw_events if (e := self._parse_event(raw))]
        events.sort(key=lambda e: e.start)
        return events

    def _parse_event(self, raw: dict[str, Any]) -> ChurchEvent | None:
        start = dt_util.parse_datetime(raw.get("startDate") or "")
        if start is None:
            return None
        end = dt_util.parse_datetime(raw.get("endDate") or "") or (
            start + timedelta(hours=1)
        )

        services: list[ChurchService] = []
        for es in raw.get("eventServices") or []:
            person = es.get("person") or {}
            person_name = es.get("name") or person.get("title") or ""
            person_id = es.get("personId") or person.get("domainIdentifier")
            if not person_name and not person_id:
                continue  # unbesetzter Dienst
            try:
                person_id = int(person_id) if person_id is not None else None
            except (TypeError, ValueError):
                person_id = None
            service_id = es.get("serviceId")
            services.append(
                ChurchService(
                    service_name=self.service_names.get(
                        service_id, str(service_id or "Dienst")
                    ),
                    person_name=person_name or "?",
                    person_id=person_id,
                    agreed=es.get("agreed"),
                    is_me=person_id is not None and person_id == self.me_id,
                )
            )

        calendar = (raw.get("calendar") or {}).get("name", "")
        return ChurchEvent(
            id=raw.get("id", 0),
            name=raw.get("name") or "Event",
            start=start,
            end=end,
            description=raw.get("description") or "",
            calendar=calendar,
            link=raw.get("link"),
            services=services,
        )
