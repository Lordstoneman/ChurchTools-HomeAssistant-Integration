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
    end: datetime  # bei ganztägigen Terminen: exklusiv (Mitternacht des Folgetags)
    description: str
    calendar: str
    link: str | None
    services: list[ChurchService] = field(default_factory=list)
    all_day: bool = False
    uid: str = ""
    is_appointment: bool = False

    @property
    def my_services(self) -> list[ChurchService]:
        return [s for s in self.services if s.is_me]

    def services_text(self) -> str:
        lines = []
        for s in self.services:
            mark = " (ich)" if s.is_me else ""
            lines.append(f"{s.service_name}: {s.person_name}{mark}")
        return "\n".join(lines)


def _to_dt(raw: str | None, all_day: bool, is_end: bool) -> datetime | None:
    if not raw:
        return None
    if all_day:
        d = dt_util.parse_date(raw[:10])
        if d is None:
            return None
        if is_end:
            d += timedelta(days=1)
        return dt_util.start_of_local_day(d)
    return dt_util.parse_datetime(raw)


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
        self.calendar_names: dict[int, str] | None = None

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
        if self.calendar_names is None:
            try:
                self.calendar_names = {
                    c["id"]: c.get("name") or c.get("title") or str(c["id"])
                    for c in await self.api.calendars()
                    if "id" in c
                }
            except ChurchToolsError as err:
                _LOGGER.warning("Kalenderliste nicht abrufbar: %s", err)
                self.calendar_names = {}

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
        """Events + Kalendertermine im Zeitraum holen."""
        await self._ensure_meta()
        raw_events = await self.api.events(start, end)
        events = [e for raw in raw_events if (e := self._parse_event(raw))]

        # Termine aus dem Kalender-Modul ("Sonstige Veranstaltung" etc.)
        if self.calendar_names:
            try:
                raw_appts = await self.api.appointments(
                    list(self.calendar_names), start, end
                )
            except ChurchToolsError as err:
                _LOGGER.warning("Kalendertermine nicht abrufbar: %s", err)
                raw_appts = []
            seen = {(e.name.strip().lower(), e.start) for e in events}
            seen_appt: set[tuple[str, datetime]] = set()
            for raw in raw_appts:
                appt = self._parse_appointment(raw)
                if appt is None:
                    continue
                key = (appt.name.strip().lower(), appt.start)
                if key in seen or key in seen_appt:
                    continue  # schon als Event vorhanden bzw. doppelt geliefert
                seen_appt.add(key)
                events.append(appt)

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
            uid=f"event-{raw.get('id', 0)}-{start.isoformat()}",
        )

    def _parse_appointment(self, raw: dict[str, Any]) -> ChurchEvent | None:
        base = raw.get("base") or raw
        calc = raw.get("calculated") or {}
        all_day = bool(base.get("allDay"))
        start_raw = calc.get("startDate") or base.get("startDate")
        end_raw = calc.get("endDate") or base.get("endDate") or start_raw
        start = _to_dt(start_raw, all_day, is_end=False)
        if start is None:
            return None
        end = _to_dt(end_raw, all_day, is_end=True)
        if end is None or end <= start:
            end = start + (timedelta(days=1) if all_day else timedelta(hours=1))

        cal = base.get("calendar") or {}
        cal_name = (
            cal.get("name")
            or cal.get("title")
            or (self.calendar_names or {}).get(cal.get("id"), "")
        )
        appt_id = base.get("id", 0)
        return ChurchEvent(
            id=appt_id,
            name=base.get("title") or base.get("caption") or "Termin",
            start=start,
            end=end,
            description=base.get("information") or "",
            calendar=cal_name,
            link=base.get("link"),
            all_day=all_day,
            uid=f"appt-{appt_id}-{start.isoformat()}",
            is_appointment=True,
        )
