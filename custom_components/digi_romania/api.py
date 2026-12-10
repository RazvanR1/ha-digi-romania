"""Small async client for the Digi România customer portal (www.digi.ro).

The portal has no public API. This client logs in with the same form a person
uses in the browser and reads the HTML pages of "Contul meu". It never solves,
skips or works around a CAPTCHA: if Digi asks for one, DigiCaptchaRequired is
raised and the person has to log in from a browser first.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime
import json
import logging
import re
from typing import Any

import aiohttp
from bs4 import BeautifulSoup, Tag

from .const import BASE_URL, LOGIN_PATH, USER_AGENT

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=30)

MY_ACCOUNT = "/my-account"
INVOICES = "/my-account/invoices"
ACCOUNT_DETAILS = "/my-account/account-details"
SERVICES_OVERVIEW = "/my-account/my-services/overview"
SERVICES_FIBERLINK = "/my-account/my-services/fiberlink"

_CAPTCHA_MARKERS = ("invisible-captcha", 'name="dpxTk"', "g-recaptcha-response")


class DigiError(Exception):
    """Base error."""


class DigiAuthError(DigiError):
    """Wrong email or password."""


class DigiLoginRejected(DigiError):
    """Digi refused the login with a message other than wrong credentials."""


class DigiCaptchaRequired(DigiError):
    """Digi asked for a CAPTCHA or blocked the automated login."""


class DigiConnectionError(DigiError):
    """Network problem or unexpected HTTP status."""


class DigiParseError(DigiError):
    """A page did not look as expected."""


@dataclass
class DigiInvoice:
    """One invoice row."""

    invoice_id: str | None
    issue_date: date | None
    due_date: date | None
    amount: float | None
    category: str
    paid: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.invoice_id,
            "issue_date": self.issue_date.isoformat() if self.issue_date else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "amount": self.amount,
            "category": self.category,
            "paid": self.paid,
        }


@dataclass
class DigiService:
    """One tile in "Servicii overview"."""

    kind: str
    name: str
    active: bool
    status: str | None = None


@dataclass
class DigiInternet:
    """Details of a fixed internet subscription."""

    plan: str | None = None
    account: str | None = None
    ipv4: str | None = None
    ipv6: list[str] = field(default_factory=list)


@dataclass
class DigiAccountData:
    """Everything the integration exposes."""

    client_code: str | None = None
    name: str | None = None
    unpaid_count: int = 0
    unpaid_total: float = 0.0
    invoices: list[DigiInvoice] = field(default_factory=list)
    services: list[DigiService] = field(default_factory=list)
    internet: DigiInternet | None = None
    fetched_at: datetime | None = None

    @property
    def unpaid_invoices(self) -> list[DigiInvoice]:
        return [inv for inv in self.invoices if not inv.paid]

    @property
    def latest_invoice(self) -> DigiInvoice | None:
        dated = [inv for inv in self.invoices if inv.issue_date]
        return max(dated, key=lambda inv: inv.issue_date) if dated else None

    @property
    def next_due_date(self) -> date | None:
        dues = [inv.due_date for inv in self.unpaid_invoices if inv.due_date]
        return min(dues) if dues else None

    @property
    def overdue(self) -> bool:
        due = self.next_due_date
        return due is not None and due < date.today()


# ---------------------------------------------------------------- parsing


def _text(node: Tag | None) -> str:
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def parse_amount(value: str) -> float | None:
    """'55.50 lei' / '1.234,56 LEI' / '55.5' -> float."""
    match = re.search(r"\d[\d.,]*", value or "")
    if not match:
        return None
    raw = match.group(0).rstrip(".,")
    if "," in raw and "." in raw:
        # whichever comes last is the decimal separator
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def parse_date(value: str) -> date | None:
    """'07-12-2026' or '07.12.2026' -> date."""
    match = re.search(r"(\d{2})[-./](\d{2})[-./](\d{4})", value or "")
    if not match:
        return None
    day, month, year = (int(x) for x in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def is_login_page(html: str) -> bool:
    return 'id="form-signin"' in html or "name=\"signin-input-password\"" in html


def has_captcha(html: str) -> bool:
    """True if the sign-in form itself carries a CAPTCHA challenge.

    Other forms on every page (newsletter etc.) carry reCAPTCHA markup too,
    so only the sign-in form is looked at.
    """
    form = BeautifulSoup(html, "html.parser").find("form", id="form-signin")
    if form is None:
        return False
    markup = str(form)
    return any(marker in markup for marker in _CAPTCHA_MARKERS)


def login_error_message(html: str) -> str | None:
    """Return the error text Digi shows above the sign-in form, if any."""
    soup = BeautifulSoup(html, "html.parser")
    items = [_text(i) for i in soup.select(".form-error-list-item")]
    items = [i for i in items if i]
    if not items:
        items = [_text(i) for i in soup.select("#form-signin .field-error, .msg-error")]
        items = [i for i in items if i]
    return "; ".join(items) or None


_WRONG_CREDENTIALS_HINTS = ("parol", "incorect", "greșit", "gresit", "invalid", "nu există", "nu exista")


def _parse_invoice_row(row: Tag, paid: bool) -> DigiInvoice:
    desc = row.select_one(".description")
    due = None
    category = ""
    if desc is not None:
        span = desc.find("span")
        due = parse_date(_text(span)) if span else None
        category = "".join(
            str(c).strip() for c in desc.contents if isinstance(c, str)
        ).strip()
    invoice_id = None
    for el in row.select("[data-invoices-id]"):
        candidate = (el.get("data-invoices-id") or "").strip()
        if candidate.isdigit():
            invoice_id = candidate
            break
    return DigiInvoice(
        invoice_id=invoice_id,
        issue_date=parse_date(_text(row.select_one(".date"))),
        due_date=due,
        amount=parse_amount(_text(row.select_one(".amount"))),
        category=category.title() if category else "",
        paid=paid,
    )


def _find_section(soup: BeautifulSoup, title: str) -> Tag | None:
    for heading in soup.select(".my-account-item-title"):
        if _text(heading).lower().startswith(title.lower()):
            return heading.find_parent(class_="my-account-item")
    return None


def parse_invoices(html: str) -> tuple[list[DigiInvoice], int, float]:
    """Return (invoices, unpaid_count, unpaid_total) from /my-account/invoices."""
    soup = BeautifulSoup(html, "html.parser")
    current = _find_section(soup, "Facturi curente")
    archive = _find_section(soup, "Facturi achitate")
    if current is None and archive is None:
        raise DigiParseError("Pagina de facturi nu are structura așteptată")

    invoices: list[DigiInvoice] = []
    if current is not None:
        invoices += [_parse_invoice_row(r, False) for r in current.select(".my-account-tbl-row")]
    if archive is not None:
        invoices += [_parse_invoice_row(r, True) for r in archive.select(".my-account-tbl-row")]

    # Paid rows carry no id in their markup; the page lists all ids, in the
    # same order as the rows, in a JSON template.
    cfg = soup.find("script", id="client-invoices-cfg")
    if cfg is not None:
        try:
            ids = [str(item.get("id")) for item in json.loads(cfg.get_text())]
        except (ValueError, AttributeError):
            ids = []
        if len(ids) == len(invoices):
            for inv, inv_id in zip(invoices, ids):
                inv.invoice_id = inv.invoice_id or inv_id

    unpaid = [inv for inv in invoices if not inv.paid]
    unpaid_count = len(unpaid)
    unpaid_total = round(sum(inv.amount or 0 for inv in unpaid), 2)
    if current is not None:
        summary = current.select_one(".my-account-item-row")
        strongs = summary.find_all("strong") if summary else []
        if len(strongs) >= 2:
            count = re.search(r"\d+", _text(strongs[0]))
            total = parse_amount(_text(strongs[1]))
            if count:
                unpaid_count = int(count.group(0))
            if total is not None:
                unpaid_total = total
    return invoices, unpaid_count, unpaid_total


def parse_account_details(html: str) -> tuple[str | None, str | None]:
    """Return (client_code, name)."""
    soup = BeautifulSoup(html, "html.parser")
    code = name = None
    for p in soup.select(".my-account-item p"):
        label = _text(p.find("strong")).rstrip(":").strip().lower()
        if not label:
            continue
        value = _text(p).split(":", 1)[-1].strip()
        if label == "cod client":
            code = value
        elif label == "nume":
            name = value.title()
    return code, name


def parse_address_ids(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    select = soup.find("select", id="my-services-address-select")
    if select is None:
        return []
    return [o.get("value") for o in select.find_all("option") if o.get("value")]


def parse_services(html: str) -> list[DigiService]:
    soup = BeautifulSoup(html, "html.parser")
    services: list[DigiService] = []
    for item in soup.select(".overview-item"):
        types = [_text(t) for t in item.select(".overview-item-type")]
        if not types:
            continue
        name_el = item.select_one(".overview-item-name")
        name = _text(name_el) or (types[1] if len(types) > 1 else "")
        status = _text(item.select_one(".overview-item-status")) or None
        active = "inactive" not in (item.get("class") or [])
        services.append(DigiService(kind=types[0], name=name, active=active, status=status))
    return services


def parse_fiberlink(html: str) -> DigiInternet:
    soup = BeautifulSoup(html, "html.parser")
    info = DigiInternet()
    title = soup.select_one(".my-services-title")
    if title is not None:
        info.plan = _text(title) or None
    cols = soup.select(".flex > [class*=col-]")
    pairs: list[tuple[str, str]] = []
    for i, col in enumerate(cols):
        label = col.select_one(":scope > p > strong")
        if label is None or i + 1 >= len(cols):
            continue
        pairs.append((_text(label).rstrip(":").lower(), _text(cols[i + 1])))
    for label, value in pairs:
        if label == "cont":
            info.account = value or None
        elif label == "adresa ipv4":
            info.ipv4 = value or None
        elif label == "adresa ipv6" and value:
            info.ipv6.append(value)
    return info


# ----------------------------------------------------------------- client


class DigiClient:
    """Logs in to digi.ro and reads the account pages."""

    def __init__(self, email: str, password: str) -> None:
        self._email = email
        self._password = password
        self._session: aiohttp.ClientSession | None = None
        self._lock = asyncio.Lock()
        self.account_id: str | None = None

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=TIMEOUT,
                cookie_jar=aiohttp.CookieJar(),
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept-Language": "ro-RO,ro;q=0.9,en;q=0.8",
                },
            )
        return self._session

    async def async_close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def _request(
        self,
        method: str,
        path: str,
        *,
        data: dict[str, str] | None = None,
        xhr: bool = False,
        referer: str | None = None,
        origin: bool = False,
    ) -> tuple[str, str]:
        """Return (final_url, body)."""
        headers = {
            "Referer": referer or BASE_URL + MY_ACCOUNT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        if origin or method == "POST":
            headers["Origin"] = BASE_URL
        if xhr:
            headers["X-Requested-With"] = "XMLHttpRequest"
            headers["Accept"] = "text/html, */*; q=0.01"
        try:
            async with self._get_session().request(
                method, BASE_URL + path, data=data, headers=headers, allow_redirects=True
            ) as resp:
                body = await resp.text()
                _LOGGER.debug("%s %s -> HTTP %s (%s)", method, path, resp.status, resp.url)
                if resp.status == 403:
                    raise DigiCaptchaRequired(
                        "Digi a refuzat cererea (403). Probabil cere verificare anti-robot."
                    )
                if resp.status >= 400:
                    raise DigiConnectionError(f"HTTP {resp.status} la {path}")
                return str(resp.url), body
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise DigiConnectionError(f"Nu pot contacta digi.ro: {err}") from err

    async def async_login(self) -> None:
        """Log in with email and password, the same way the web form does."""
        login_url = f"{LOGIN_PATH}?redirectTo=%2Fmy-account"
        url, body = await self._request("GET", login_url, referer=BASE_URL + "/")
        if not is_login_page(body) and LOGIN_PATH not in url:
            _LOGGER.debug("Sesiunea Digi este încă validă (%s)", url)
            return
        if has_captcha(body):
            raise DigiCaptchaRequired("Formularul de login cere CAPTCHA")
        form = {
            "signin-input-app": "0",
            "signin-input-email": self._email,
            "signin-input-password": self._password,
            "signin-submit-button": "",
        }
        url, body = await self._request(
            "POST", login_url, data=form, referer=BASE_URL + login_url, origin=True
        )
        _LOGGER.debug(
            "Răspuns login Digi: url=%s, formular login prezent=%s, cookie-uri=%s",
            url,
            is_login_page(body),
            sorted(c.key for c in self._get_session().cookie_jar),
        )
        if is_login_page(body) or LOGIN_PATH in url:
            if has_captcha(body):
                raise DigiCaptchaRequired("Digi cere CAPTCHA după încercarea de login")
            message = login_error_message(body) or "fără mesaj"
            _LOGGER.warning("Digi a refuzat autentificarea: %s", message)
            if any(h in message.lower() for h in _WRONG_CREDENTIALS_HINTS):
                raise DigiAuthError(message)
            raise DigiLoginRejected(message)
        code, _ = await self._account_details()
        self.account_id = code

    async def _account_details(self) -> tuple[str | None, str | None]:
        _, body = await self._request("GET", ACCOUNT_DETAILS)
        if is_login_page(body):
            raise DigiAuthError("Sesiunea nu este autentificată")
        return parse_account_details(body)

    async def _get_authenticated(self, path: str) -> str:
        """GET a page, logging in again once if the session expired."""
        url, body = await self._request("GET", path)
        if is_login_page(body) or LOGIN_PATH in url:
            await self.async_login()
            url, body = await self._request("GET", path)
            if is_login_page(body):
                raise DigiAuthError("Autentificarea nu a reușit")
        return body

    async def async_get_data(self) -> DigiAccountData:
        async with self._lock:
            data = DigiAccountData()

            invoices_html = await self._get_authenticated(INVOICES)
            data.invoices, data.unpaid_count, data.unpaid_total = parse_invoices(invoices_html)

            try:
                data.client_code, data.name = await self._account_details()
                self.account_id = data.client_code
            except DigiParseError:
                _LOGGER.debug("Nu am putut citi detaliile contului")

            # Services are optional: a change there must not break invoices.
            try:
                account_html = await self._get_authenticated(MY_ACCOUNT)
                for address_id in parse_address_ids(account_html) or [""]:
                    payload = {"address-id": address_id}
                    _, html = await self._request("POST", SERVICES_OVERVIEW, data=payload, xhr=True)
                    services = parse_services(html)
                    data.services += services
                    if data.internet is None and any(
                        s.active and s.kind.lower() == "internet" for s in services
                    ):
                        _, fhtml = await self._request(
                            "POST", SERVICES_FIBERLINK, data=payload, xhr=True
                        )
                        data.internet = parse_fiberlink(fhtml)
            except (DigiConnectionError, DigiParseError) as err:
                _LOGGER.debug("Nu am putut citi serviciile: %s", err)

            data.fetched_at = datetime.now().astimezone()
            return data
