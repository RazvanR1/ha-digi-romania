"""Config flow for Digi România."""
from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import (
    DigiAuthError,
    DigiCaptchaRequired,
    DigiClient,
    DigiConnectionError,
    DigiError,
    DigiLoginRejected,
    DigiTwoFactorRequired,
)
from .const import (
    CONF_COOKIES,
    CONF_SCAN_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
)

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD, autocomplete="current-password")
)
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)
CODE_SCHEMA = vol.Schema(
    {
        vol.Required("code"): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT, autocomplete="one-time-code")
        )
    }
)


def _error_key(err: Exception) -> str:
    if isinstance(err, DigiAuthError):
        return "invalid_auth"
    if isinstance(err, DigiLoginRejected):
        return "login_rejected"
    if isinstance(err, DigiCaptchaRequired):
        return "captcha_required"
    if isinstance(err, DigiConnectionError):
        return "cannot_connect"
    return "unknown"


class DigiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Digi România."""

    VERSION = 1

    def __init__(self) -> None:
        self._client: DigiClient | None = None
        self._email = ""
        self._password = ""
        self._options: list[tuple[str, str]] = []
        self._message = ""

    async def _close_client(self) -> None:
        if self._client is not None:
            await self._client.async_close()
            self._client = None

    async def _start_login(self) -> ConfigFlowResult | str:
        """Log in. Return a flow result for the next step, or an error key."""
        await self._close_client()
        self._client = DigiClient(self._email, self._password)
        try:
            await self._client.async_login()
        except DigiTwoFactorRequired as err:
            self._options = err.options
            if len(self._options) > 1:
                return await self.async_step_twofa_method()
            return await self._send_code(self._options[0][0] if self._options else None)
        except DigiError as err:
            self._message = str(err)
            await self._close_client()
            return _error_key(err)
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Eroare neașteptată la logarea în Digi")
            self._message = str(err)
            await self._close_client()
            return "unknown"
        return await self._finish()

    async def _send_code(self, option: str | None) -> ConfigFlowResult:
        assert self._client is not None
        try:
            self._message = await self._client.async_twofa_send(option) or ""
        except DigiError as err:
            self._message = str(err)
            return self.async_show_form(
                step_id="twofa_code", data_schema=CODE_SCHEMA,
                errors={"base": _error_key(err)},
                description_placeholders={"digi_message": self._message},
            )
        return await self.async_step_twofa_code()

    async def _finish(self) -> ConfigFlowResult:
        assert self._client is not None
        cookies = self._client.export_cookies()
        await self._close_client()
        data = {CONF_EMAIL: self._email, CONF_PASSWORD: self._password, CONF_COOKIES: cookies}
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)
        return self.async_create_entry(title=f"Digi ({self._email})", data=data)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._email = user_input[CONF_EMAIL].strip()
            self._password = user_input[CONF_PASSWORD]
            await self.async_set_unique_id(self._email.lower())
            self._abort_if_unique_id_configured()
            result = await self._start_login()
            if not isinstance(result, str):
                return result
            errors["base"] = result
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
            description_placeholders={"digi_message": self._message},
        )

    async def async_step_twofa_method(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self._send_code(user_input["method"])
        return self.async_show_form(
            step_id="twofa_method",
            data_schema=vol.Schema(
                {
                    vol.Required("method", default=self._options[0][0]): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[selector.SelectOptionDict(value=v, label=l) for v, l in self._options]
                        )
                    )
                }
            ),
        )

    async def async_step_twofa_code(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None and self._client is not None:
            try:
                await self._client.async_twofa_verify(user_input["code"])
            except DigiAuthError as err:
                self._message = str(err)
                errors["base"] = "invalid_code"
            except DigiError as err:
                self._message = str(err)
                errors["base"] = _error_key(err)
            else:
                return await self._finish()
        return self.async_show_form(
            step_id="twofa_code",
            data_schema=CODE_SCHEMA,
            errors=errors,
            description_placeholders={"digi_message": self._message},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._email = entry_data[CONF_EMAIL]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            self._password = user_input[CONF_PASSWORD]
            result = await self._start_login()
            if not isinstance(result, str):
                return result
            errors["base"] = result
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR}),
                {CONF_PASSWORD: entry.data.get(CONF_PASSWORD, "")},
            ),
            description_placeholders={"email": entry.data[CONF_EMAIL], "digi_message": self._message},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DigiOptionsFlow()


class DigiOptionsFlow(OptionsFlow):
    """Options: polling interval."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL_HOURS, default=current): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL_HOURS,
                            max=MAX_SCAN_INTERVAL_HOURS,
                            step=1,
                            unit_of_measurement="h",
                            mode=selector.NumberSelectorMode.BOX,
                        )
                    )
                }
            ),
        )
