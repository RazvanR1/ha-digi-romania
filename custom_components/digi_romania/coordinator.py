"""Data update coordinator for Digi România."""
from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    DigiAccountData,
    DigiAuthError,
    DigiCaptchaRequired,
    DigiClient,
    DigiConnectionError,
    DigiLoginRejected,
    DigiParseError,
    DigiTwoFactorRequired,
)
from .const import CONF_COOKIES, CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS, DOMAIN

_LOGGER = logging.getLogger(__name__)


class DigiDataUpdateCoordinator(DataUpdateCoordinator[DigiAccountData]):
    """Fetch account data from the Digi customer portal."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        hours = entry.options.get(CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(hours=hours),
        )
        self.options_snapshot = dict(entry.options)
        self.client = DigiClient(
            entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD], entry.data.get(CONF_COOKIES)
        )

    async def _async_update_data(self) -> DigiAccountData:
        try:
            data = await self.client.async_get_data()
        except DigiTwoFactorRequired as err:
            raise ConfigEntryAuthFailed(
                "Sesiunea Digi a expirat și Digi cere un cod nou de verificare"
            ) from err
        except DigiAuthError as err:
            raise ConfigEntryAuthFailed("Email sau parolă greșită") from err
        except DigiCaptchaRequired as err:
            raise UpdateFailed(
                "Digi cere verificare CAPTCHA. Autentifică-te o dată pe digi.ro din "
                "browser, apoi integrarea va reîncerca automat."
            ) from err
        except DigiLoginRejected as err:
            raise UpdateFailed(f"Digi a refuzat autentificarea: {err}") from err
        except (DigiConnectionError, DigiParseError) as err:
            raise UpdateFailed(str(err)) from err
        self._save_cookies()
        return data

    def _save_cookies(self) -> None:
        """Keep the session cookies so a restart does not need a new code."""
        cookies = self.client.export_cookies()
        if cookies and cookies != self.config_entry.data.get(CONF_COOKIES):
            self.hass.config_entries.async_update_entry(
                self.config_entry, data={**self.config_entry.data, CONF_COOKIES: cookies}
            )
