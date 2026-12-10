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
from yarl import URL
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


class DigiTwoFactorRequired(DigiError):
    """Digi asks for a one-time code (two-step verification)."""

    def __init__(self, message: str, options: list[tuple[str, str]] | None = None) -> None:
        super().__init__(message)
        # (value, label) of the phone numbers / channels the code can go to
        self.options = options or []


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


def _message_text(message: Any) -> str | None:
    if isinstance(message, list):
        return "; ".join(str(m) for m in message) or None
    if message is None:
        return None
    return str(message)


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


# ------------------------------------------------------------ two-step


TWOFA_PATH = "/auth/2fa"
_SEND_FORMS = ("form-my-account-2fa-send",)
_VERIFY_FORMS = ("form-my-account-2fa-verify", "form-my-account-2fa-confirm")


def describe_page(html: str) -> str:
    """Structure of a page's forms for debug logs, without any values."""
    soup = BeautifulSoup(html, "html.parser")
    parts = []
    for form in soup.find_all("form"):
        fields = []
        for el in form.find_all(["input", "select", "textarea", "button"]):
            name = el.get("name") or el.get("id") or ""
            kind = el.get("type") or el.name
            extra = ""
            if el.name == "select":
                extra = f"[{len(el.find_all('option'))} opțiuni]"
            if el.get("data-action"):
                extra += f"[action={el.get('data-action')}]"
            fields.append(f"{name}:{kind}{extra}")
        parts.append(f"form#{form.get('id')} action={form.get('action')} -> {', '.join(fields)}")
    for script in soup.find_all("script", id=True):
        if script.get("id", "").endswith("-cfg"):
            try:
                cfg = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(cfg, dict):
                routes = {k: (v.get("relUrl"), sorted((v.get("params") or {}).keys()))
                          for k, v in cfg.items() if isinstance(v, dict)}
                parts.append(f"cfg#{script['id']}: {routes}")
    return " | ".join(parts) or "(fără formulare)"


def _field_value(form: Tag, name: str) -> str | None:
    els = form.find_all(attrs={"name": name})
    for el in els:
        if el.name == "select":
            opt = el.find("option", selected=True) or el.find("option")
            return opt.get("value") if opt else None
        if el.get("type") in ("radio", "checkbox"):
            if el.has_attr("checked"):
                return el.get("value")
            continue
        return el.get("value", "")
    radios = [el for el in els if el.get("type") == "radio"]
    return radios[0].get("value") if radios else None


def _selector_value(soup: BeautifulSoup, selector: str) -> str | None:
    """Value for a jQuery selector from the portal's config (e.g. '#id', 'input[name="x"]:checked')."""
    css = selector.replace(":checked", "").replace(":selected", "").strip()
    try:
        el = soup.select_one(css)
    except Exception:  # noqa: BLE001 - selector syntax we do not know
        return None
    if el is None:
        return None
    if el.name == "select":
        opt = el.find("option", selected=True) or el.find("option")
        return opt.get("value") if opt else None
    if el.name in ("input", "textarea"):
        if el.get("type") in ("radio", "checkbox") and ":checked" in selector:
            group = soup.select(css)
            checked = next((g for g in group if g.has_attr("checked")), group[0] if group else None)
            return checked.get("value") if checked else None
        return el.get("value", "")
    return el.get("data-value") or _text(el) or None


def _selector_targets(selector: str, el: Tag) -> bool:
    """True if a jQuery selector from the portal points at this element."""
    if not selector:
        return False
    el_id, el_name = el.get("id"), el.get("name")
    return bool(
        (el_id and f"#{el_id}" in selector)
        or (el_name and (f'name="{el_name}"' in selector or f"name='{el_name}'" in selector))
    )


def parse_twofa_options(html: str) -> list[tuple[str, str]]:
    """Phone numbers / channels offered for sending the code."""
    soup = BeautifulSoup(html, "html.parser")
    options: list[tuple[str, str]] = []
    for form_id in _SEND_FORMS:
        form = soup.find("form", id=form_id)
        if form is None:
            continue
        for sel in form.find_all("select"):
            for opt in sel.find_all("option"):
                if opt.get("value"):
                    options.append((opt["value"], _text(opt) or opt["value"]))
        for radio in form.find_all("input", attrs={"type": "radio"}):
            label = form.find("label", attrs={"for": radio.get("id")}) if radio.get("id") else None
            options.append((radio.get("value", ""), _text(label) or radio.get("value", "")))
    return options


def build_ajax_request(
    html: str, form_ids: tuple[str, ...], overrides: dict[str, str]
) -> tuple[str, dict[str, str]] | None:
    """Work out (url, form data) for one of the given AJAX forms on a page.

    The portal describes each AJAX form in a JSON template next to it
    (<script id="...-cfg">) with its URL and parameter names. Values come from
    `overrides` first, then from the form's own fields.
    """
    soup = BeautifulSoup(html, "html.parser")
    for form_id in form_ids:
        form = soup.find("form", id=form_id)
        if form is None:
            continue
        base = form_id[len("form-"):] if form_id.startswith("form-") else form_id
        script = soup.find("script", id=f"{base}-cfg")
        route: dict[str, Any] | None = None
        if script is not None:
            try:
                cfg = json.loads(script.get_text())
            except ValueError:
                cfg = {}
            actions = [b.get("data-action") for b in form.find_all(attrs={"data-action": True})]
            for name in actions:
                if isinstance(cfg.get(name), dict):
                    route = cfg[name]
                    break
            if route is None:
                route = next((v for v in cfg.values() if isinstance(v, dict) and "relUrl" in v), None)
        if route is not None:
            url = route["relUrl"]
            params = route.get("params") or {}
            if isinstance(params, list):
                params = {}
        else:
            url = form.get("action") or ""
            params = {}
        selectors: dict[str, str] = {}
        if route is not None:
            for key, spec in (route.get("paramsCfg") or {}).items():
                try:
                    selectors[key] = spec["jQuery"]["selector"]
                except (TypeError, KeyError):
                    continue
        data: dict[str, str] = {}
        # With a portal config, send exactly its parameters, as the site's JS does.
        if route is not None and params:
            names = set(params)
        else:
            names = {
                el.get("name") for el in form.find_all(["input", "select", "textarea"]) if el.get("name")
            }
        code_input = None
        if "__code__" in overrides:
            code_input = next(
                (el for el in form.find_all("input")
                 if el.get("type") in ("text", "tel", "number", "password") and el.get("name")),
                None,
            )
        for name in names:
            if name in overrides:
                data[name] = overrides[name]
                continue
            if code_input is not None and (
                name == code_input.get("name")
                or _selector_targets(selectors.get(name, ""), code_input)
                or (name == "code" and name not in selectors)
            ):
                data[name] = overrides["__code__"]
                continue
            if params.get(name) is not None:
                data[name] = str(params[name])
                continue
            value = None
            if name in selectors:
                value = _selector_value(soup, selectors[name])
            if value is None:
                value = _field_value(form, name)
            if value is not None:
                data[name] = value
        data.pop("__code__", None)
        if url:
            return url, data
    return None


# ----------------------------------------------------------------- client


class DigiClient:
    """Logs in to digi.ro and reads the account pages."""

    def __init__(
        self, email: str, password: str, cookies: dict[str, str] | None = None
    ) -> None:
        self._email = email
        self._password = password
        self._session: aiohttp.ClientSession | None = None
        self._lock = asyncio.Lock()
        self._initial_cookies = cookies or {}
        self._twofa_html: str | None = None
        self.account_id: str | None = None

    def export_cookies(self) -> dict[str, str]:
        """Cookies of the logged-in session, to survive restarts."""
        if self._session is None:
            return dict(self._initial_cookies)
        return {c.key: c.value for c in self._session.cookie_jar}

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
            if self._initial_cookies:
                self._session.cookie_jar.update_cookies(
                    self._initial_cookies, URL(BASE_URL + "/")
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
                    _LOGGER.debug("Corp răspuns HTTP %s: %s", resp.status, body[:300])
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
            "signin-input-remember": "1",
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
        if TWOFA_PATH in url:
            self._twofa_html = body
            _LOGGER.debug("Pagina de verificare în doi pași: %s", describe_page(body))
            raise DigiTwoFactorRequired(
                "Digi cere codul de verificare", parse_twofa_options(body)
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

    async def _post_json(self, url: str, data: dict[str, str], referer: str) -> dict[str, Any]:
        _, body = await self._request("POST", url, data=data, xhr=True, referer=referer)
        try:
            result = json.loads(body)
        except ValueError:
            _LOGGER.debug("Răspuns non-JSON de la %s: %s", url, describe_page(body))
            return {"success": None, "html": body}
        return result if isinstance(result, dict) else {"success": None}

    async def async_twofa_send(self, option: str | None = None) -> str | None:
        """Ask Digi to send the code. Returns Digi's message, if any.

        Some accounts get the code automatically; then there is no send form
        and nothing is done here.
        """
        if self._twofa_html is None:
            raise DigiError("Nu există o verificare în doi pași în curs")
        overrides = {}
        if option is not None:
            soup = BeautifulSoup(self._twofa_html, "html.parser")
            for form_id in _SEND_FORMS:
                form = soup.find("form", id=form_id)
                if form is None:
                    continue
                for el in form.find_all(["select", "input"]):
                    if el.name == "select" or el.get("type") == "radio":
                        overrides[el.get("name")] = option
        request = build_ajax_request(self._twofa_html, _SEND_FORMS, overrides)
        if request is None:
            _LOGGER.debug("Nu există formular de trimitere cod; presupun trimitere automată")
            return None
        url, data = request
        _LOGGER.debug("Trimit cererea de cod la %s cu câmpurile %s", url, sorted(data))
        result = await self._post_json(url, data, BASE_URL + TWOFA_PATH)
        _LOGGER.debug("Trimitere cod 2FA: success=%s", result.get("success"))
        if result.get("success") is False:
            raise DigiLoginRejected(_message_text(result.get("message")) or "Codul nu a putut fi trimis")
        if "html" in result:
            # the portal may answer with the next form (code entry) as HTML
            self._twofa_html = result["html"] + self._twofa_html
        return _message_text(result.get("message"))

    async def async_twofa_verify(self, code: str) -> None:
        """Send the one-time code and finish the login."""
        if self._twofa_html is None:
            raise DigiError("Nu există o verificare în doi pași în curs")
        request = build_ajax_request(self._twofa_html, _VERIFY_FORMS, {"__code__": code.strip()})
        if request is None:
            raise DigiParseError(
                "Nu am găsit formularul pentru cod pe pagina Digi. "
                f"Structura paginii: {describe_page(self._twofa_html)}"
            )
        url, data = request
        _LOGGER.debug("Trimit codul la %s cu câmpurile %s", url, sorted(data))
        result = await self._post_json(url, data, BASE_URL + TWOFA_PATH)
        _LOGGER.debug("Verificare cod 2FA: success=%s", result.get("success"))
        if result.get("success") is False:
            raise DigiAuthError(_message_text(result.get("message")) or "Cod greșit")
        target = _message_text(result.get("message")) or ""
        if target.startswith(BASE_URL):
            target = target[len(BASE_URL):]
        if target.startswith("/"):
            await self._request("GET", target)
        code_id, _ = await self._account_details()
        self.account_id = code_id
        self._twofa_html = None

    async def _account_details(self) -> tuple[str | None, str | None]:
        _, body = await self._request("GET", ACCOUNT_DETAILS)
        if is_login_page(body):
            raise DigiAuthError("Sesiunea nu este autentificată")
        return parse_account_details(body)

    async def _get_authenticated(self, path: str) -> str:
        """GET a page, logging in again once if the session expired."""
        url, body = await self._request("GET", path)
        if TWOFA_PATH in url:
            raise DigiTwoFactorRequired("Digi cere din nou codul de verificare")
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
