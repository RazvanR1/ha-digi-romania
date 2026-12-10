"""Config flow and setup tests (need pytest-homeassistant-custom-component)."""
from datetime import date
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402

from custom_components.digi_romania import api  # noqa: E402

FAKE = api.DigiAccountData(
    client_code="123",
    name="Test",
    unpaid_count=1,
    unpaid_total=55.5,
    invoices=[
        api.DigiInvoice("111", date(2025, 3, 4), date(2025, 3, 28), 55.5, "Telecomunicații", False),
        api.DigiInvoice("222", date(2025, 2, 4), date(2025, 2, 28), 54.2, "Telecomunicații", True),
    ],
    services=[api.DigiService("Internet", "FiberLink 1000", True)],
    internet=api.DigiInternet("FiberLink 1000", "X", "192.0.2.1", []),
)


async def _ok_login(self):
    self.account_id = "123"


async def _ok_data(self):
    return FAKE


async def test_flow_and_setup(hass):
    with patch.object(api.DigiClient, "async_login", _ok_login), patch.object(
        api.DigiClient, "async_get_data", _ok_data
    ):
        result = await hass.config_entries.flow.async_init("digi_romania", context={"source": "user"})
        assert result["type"] == "form"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": "a@b.ro", "password": "x"}
        )
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()

        entry = hass.config_entries.async_entries("digi_romania")[0]
        assert entry.state is ConfigEntryState.LOADED
        states = {s.entity_id: s.state for s in hass.states.async_all()}
        print(states)
        assert "55.5" in states.values()
        assert "2025-03-28" in states.values()
        assert any(k.startswith("binary_sensor.") and v == "on" for k, v in states.items())

        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"scan_interval_hours": 3}
        )
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()
        assert entry.runtime_data.update_interval.total_seconds() == 3 * 3600

        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    ("exc", "key"),
    [
        (api.DigiAuthError, "invalid_auth"),
        (api.DigiCaptchaRequired, "captcha_required"),
        (api.DigiConnectionError, "cannot_connect"),
        (api.DigiLoginRejected, "login_rejected"),
    ],
)
async def test_flow_errors(hass, exc, key):
    async def boom(self):
        raise exc("x")

    with patch.object(api.DigiClient, "async_login", boom):
        result = await hass.config_entries.flow.async_init("digi_romania", context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": "a@b.ro", "password": "x"}
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": key}


async def test_auth_failure_starts_reauth(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="digi_romania", unique_id="a@b.ro", data={"email": "a@b.ro", "password": "x"})
    entry.add_to_hass(hass)

    async def bad(self):
        raise api.DigiAuthError("x")

    with patch.object(api.DigiClient, "async_get_data", bad):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_flow_with_two_step_code(hass):
    calls = {}

    async def need_code(self):
        raise api.DigiTwoFactorRequired("cod", [("p1", "07xx 123")])

    async def send(self, option=None):
        calls["send"] = option
        return "trimis"

    async def verify(self, code):
        if code != "123456":
            raise api.DigiAuthError("Cod invalid")
        self.account_id = "123"

    with patch.object(api.DigiClient, "async_login", need_code), patch.object(
        api.DigiClient, "async_twofa_send", send
    ), patch.object(api.DigiClient, "async_twofa_verify", verify), patch.object(
        api.DigiClient, "export_cookies", lambda self: {"sess": "1"}
    ), patch.object(api.DigiClient, "async_get_data", _ok_data):
        result = await hass.config_entries.flow.async_init("digi_romania", context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": "a@b.ro", "password": "x"}
        )
        assert result["type"] == "form" and result["step_id"] == "twofa_code"
        assert calls["send"] == "p1"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "000000"})
        assert result["errors"] == {"base": "invalid_code"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "123456"})
        assert result["type"] == "create_entry"
        assert result["data"]["cookies"] == {"sess": "1"}
        await hass.async_block_till_done()


async def test_expired_session_needing_code_starts_reauth(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="digi_romania", unique_id="a@b.ro",
                            data={"email": "a@b.ro", "password": "x", "cookies": {"s": "1"}})
    entry.add_to_hass(hass)

    async def need_code(self):
        raise api.DigiTwoFactorRequired("cod")

    with patch.object(api.DigiClient, "async_get_data", need_code):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())
