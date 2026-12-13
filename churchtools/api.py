"""Minimaler async-Client für die ChurchTools REST-API."""
from __future__ import annotations

from datetime import date
from typing import Any

import aiohttp


class ChurchToolsError(Exception):
    """Allgemeiner API-Fehler."""


class ChurchToolsAuthError(ChurchToolsError):
    """Token ungültig oder Berechtigung fehlt."""


class ChurchToolsApi:
    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._base = f"{url.rstrip('/')}/api"
        self._headers = {
            "Authorization": f"Login {token}",
            "Accept": "application/json",
        }

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            async with self._session.get(
                f"{self._base}{path}",
                headers=self._headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (401, 403):
                    raise ChurchToolsAuthError(f"HTTP {resp.status}")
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
