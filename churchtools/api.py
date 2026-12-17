"""Minimaler async-Client für die ChurchTools REST-API."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import aiohttp


class ChurchToolsError(Exception):
    """Allgemeiner API-Fehler."""


class ChurchToolsAuthError(ChurchToolsError):
    """Token ungültig oder Berechtigung fehlt."""


class ChurchToolsNotFound(ChurchToolsError):
    """Ressource existiert nicht (z. B. Event ohne Ablaufplan)."""


class ChurchToolsApi:
    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._base = f"{url.rstrip('/')}/api"
        self._headers = {
            "Authorization": f"Login {token}",
            "Accept": "application/json",
        }

    async def _get(self, path: str, params: Any = None) -> Any:
        try:
            async with self._session.get(
                f"{self._base}{path}",
                headers=self._headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (401, 403):
                    raise ChurchToolsAuthError(f"HTTP {resp.status} bei {path}")
                if resp.status == 404:
                    raise ChurchToolsNotFound(f"HTTP 404 bei {path}")
                if resp.status >= 400:
                    raise ChurchToolsError(f"HTTP {resp.status} bei {path}")
                payload = await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise ChurchToolsError(str(err)) from err
        except TimeoutError as err:
            raise ChurchToolsError("Timeout") from err
        if isinstance(payload, dict) and "data" in payload:
            return payload["data"]
        return payload

    async def whoami(self) -> dict[str, Any]:
        return await self._get("/whoami")

    async def services(self) -> list[dict[str, Any]]:
        return await self._get("/services") or []

    async def events(self, start: date, end: date) -> list[dict[str, Any]]:
        return (
            await self._get(
                "/events",
                {
                    "from": start.isoformat(),
                    "to": end.isoformat(),
                    "include": "eventServices",
                },
            )
            or []
        )

    async def calendars(self) -> list[dict[str, Any]]:
        return await self._get("/calendars") or []

    async def appointments(
        self, calendar_ids: list[int], start: date, end: date
    ) -> list[dict[str, Any]]:
        params: list[tuple[str, str]] = [
            ("calendar_ids[]", str(cid)) for cid in calendar_ids
        ]
        params += [
            ("from", start.isoformat()),
            # +1 Tag Puffer, falls "to" exklusiv gewertet wird; gefiltert wird später
            ("to", (end + timedelta(days=1)).isoformat()),
        ]
        return await self._get("/calendars/appointments", params) or []

    async def agenda(self, event_id: int) -> dict[str, Any] | None:
        """Ablaufplan eines Events (None, wenn keiner angelegt ist)."""
        try:
            return await self._get(f"/events/{event_id}/agenda")
        except ChurchToolsNotFound:
            return None
