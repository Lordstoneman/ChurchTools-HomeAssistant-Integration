"""Config- und Options-Flow."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import ChurchToolsApi, ChurchToolsAuthError, ChurchToolsError
from .const import (
    CONF_DAYS_AHEAD,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    CONF_URL,
    DEFAULT_DAYS_AHEAD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _normalize(url: str) -> str:
    url = url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


class ChurchToolsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _normalize(user_input[CONF_URL])
            api = ChurchToolsApi(
                async_get_clientsession(self.hass), url, user_input[CONF_TOKEN]
            )
            try:
                me = await api.whoami()
            except ChurchToolsAuthError:
                errors["base"] = "invalid_auth"
            except ChurchToolsError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{url}-{me.get('id')}")
                self._abort_if_unique_id_configured()
                name = f"{me.get('firstName', '')} {me.get('lastName', '')}".strip()
                return self.async_create_entry(
                    title=f"ChurchTools ({name or url})",
                    data={CONF_URL: url, CONF_TOKEN: user_input[CONF_TOKEN]},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_URL): str, vol.Required(CONF_TOKEN): TOKEN_SELECTOR}
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]):
        """Token abgelaufen/widerrufen -> Re-Authentifizierung starten."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            api = ChurchToolsApi(
                async_get_clientsession(self.hass),
                entry.data[CONF_URL],
                user_input[CONF_TOKEN],
            )
            try:
                me = await api.whoami()
            except ChurchToolsAuthError:
                errors["base"] = "invalid_auth"
            except ChurchToolsError:
                errors["base"] = "cannot_connect"
            else:
                # Nur ein Token desselben Accounts akzeptieren
                await self.async_set_unique_id(f"{entry.data[CONF_URL]}-{me.get('id')}")
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKEN: user_input[CONF_TOKEN]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): TOKEN_SELECTOR}),
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return ChurchToolsOptionsFlow()


class ChurchToolsOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DAYS_AHEAD,
                        default=opts.get(CONF_DAYS_AHEAD, DEFAULT_DAYS_AHEAD),
                    ): vol.All(int, vol.Range(min=7, max=365)),
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(int, vol.Range(min=5, max=1440)),
                }
            ),
        )
