"""Parser tests on anonymised copies of the digi.ro markup (Dec 2026)."""
import importlib.util
import pathlib
import sys
import types
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "digi_romania"

# Load api.py without Home Assistant installed.
pkg = types.ModuleType("digi_romania")
pkg.__path__ = [str(ROOT)]
sys.modules["digi_romania"] = pkg
for name in ("const", "api"):
    spec = importlib.util.spec_from_file_location(f"digi_romania.{name}", ROOT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"digi_romania.{name}"] = mod
    spec.loader.exec_module(mod)
api = sys.modules["digi_romania.api"]

ROW = """<div class="my-account-tbl-row" data-invoice-address="address-X">{sel}
<div class="my-account-tbl-col date">{issue}</div>
<div class="my-account-tbl-col description">TELECOMUNICAȚII<span>{due}</span></div>
<div class="my-account-tbl-col amount">{amt} lei</div>
<div class="my-account-tbl-col view"><button type="button" class="invoice-details">Vezi factura</button></div>{pay}
</div>"""

INVOICES = f"""<html><body><div class="my-account-content">
<div class="my-account-item"><div class="my-account-item-title my-account-item-title-cta flex-wrap-xs">
 Facturi curente <a href="/plata">Plătește factura pentru alt client</a></div>
<div class="my-account-item-row xs-fullwidth"><div class="my-account-item-col">Ai <strong>1</strong> factură neplătite în valoare de <strong class="nowrap">55.5 LEI</strong></div>
<div class="my-account-item-col"><button class="btn-primary yellow last-bill-pay" data-invoices-id="&lbrack;&quot;111&quot;&rsqb;" data-action="invoicePayment">Plătește suma totală</button></div></div>
<div class="my-account-tbl">{ROW.format(sel='<div class="my-account-tbl-col select check"><button type="button" data-invoices-id="111" data-select-invoice-amount="55&period;50">Selectează</button></div>', issue="04-03-2025", due="28-03-2025", amt="55&period;50", pay='<div class="my-account-tbl-col pay"><button type="button" data-invoices-id="111" data-action="invoicePayment">Plătește</button></div>')}</div></div>
<div class="my-account-item"><div class="my-account-item-title"> Facturi achitate </div>
<div class="my-account-tbl my-invoices-pagination">
{ROW.format(sel="", issue="04-02-2025", due="28-02-2025", amt="54&period;20", pay="")}
{ROW.format(sel="", issue="06-01-2025", due="31-01-2025", amt="53&period;75", pay="")}
</div></div></div>
<script type="text/template" id="client-invoices-cfg">
[{{"url":"\\/my-account\\/invoices\\/details?invoice_id=111","id":"111"}},{{"url":"x","id":"222"}},{{"url":"x","id":"333"}}]
</script></body></html>"""

OVERVIEW = """<div class="container"><div class="my-services-title">Servicii overview</div><div class="flex">
<div class="overview-item bkg-color-cyan-shade"><div class="overview-item-type">Internet</div><div class="overview-item-name">FiberLink 1000</div></div>
<div class="overview-item bkg-color-blue-sea"><div class="overview-item-type">Televiziune</div><div class="overview-item-name">Digital</div><div class="overview-item-status"> 2 echipamente<br> 0 extraopțiuni </div></div>
<div class="overview-item inactive color-mint-shade"><div class="overview-item-type">Mobil</div><div class="overview-item-type">Nelimitat</div><div class="overview-item-status">neinstalat</div></div>
</div></div>"""

FIBER = """<div class="container"><div class="flex"><div class="col-6 col-md-12">
<div class="my-services-title"><div class="flex flex-middle"><div class="col-6 mb-20"> FiberLink 1000 </div><div class="col-12"> </div></div></div>
<div class="flex"><div class="col-6"><p><strong>Cont:</strong></p></div><div class="col-6 col-end"><p>XX000000000</p></div>
<div class="col-6"><p><strong>Adresa IPV4</strong></p></div><div class="col-6 col-end"><p>192&period;0&period;2&period;10</p></div>
<div class="col-4"><p><strong>Adresa IPV6</strong></p></div><div class="col-8 col-end"><p>2001&colon;db8&colon;&colon;1&sol;128</p></div>
<div class="col-4"><p><strong>Adresa IPV6</strong></p></div><div class="col-8 col-end"><p>2001&colon;db8&colon;1&colon;&colon;&sol;56</p></div>
</div></div><div class="col-6 col-md-12"><nav class="my-services-config-nav"><a href="#">Comandă mesh</a></nav></div></div></div>"""

ACCOUNT = """<div class="my-account-content"><div class="my-account-item"><div class="my-account-item-title">Informații cont</div>
<p><strong>Nume: </strong>ION POPESCU</p><p><strong>Cod client: </strong>12345678</p></div></div>"""


def test_invoices():
    invoices, count, total = api.parse_invoices(INVOICES)
    assert count == 1 and total == 55.5
    assert [i.invoice_id for i in invoices] == ["111", "222", "333"]
    first = invoices[0]
    assert first.paid is False and first.amount == 55.5
    assert first.issue_date == date(2025, 3, 4) and first.due_date == date(2025, 3, 28)
    assert first.category == "Telecomunicații"
    assert invoices[1].paid and invoices[1].amount == 54.2
    data = api.DigiAccountData(invoices=invoices, unpaid_count=count, unpaid_total=total)
    assert data.next_due_date == date(2025, 3, 28)
    assert data.latest_invoice is first


def test_no_unpaid():
    html = INVOICES.split('<div class="my-account-item"><div class="my-account-item-title"> Facturi achitate')[1]
    html = '<div class="my-account-item"><div class="my-account-item-title"> Facturi achitate' + html
    invoices, count, total = api.parse_invoices(html)
    assert count == 0 and total == 0 and len(invoices) == 2


def test_services_and_fiber():
    services = api.parse_services(OVERVIEW)
    assert [(s.kind, s.name, s.active) for s in services] == [
        ("Internet", "FiberLink 1000", True),
        ("Televiziune", "Digital", True),
        ("Mobil", "Nelimitat", False),
    ]
    net = api.parse_fiberlink(FIBER)
    assert net.plan == "FiberLink 1000"
    assert net.account == "XX000000000"
    assert net.ipv4 == "192.0.2.10"
    assert net.ipv6 == ["2001:db8::1/128", "2001:db8:1::/56"]


def test_account_and_helpers():
    assert api.parse_account_details(ACCOUNT) == ("12345678", "Ion Popescu")
    assert api.parse_amount("1.234,56 LEI") == 1234.56
    assert api.parse_amount("55.5") == 55.5
    assert api.is_login_page('<form id="form-signin">')
    assert api.has_captcha('<form id="form-signin"><div class="invisible-captcha"></div></form>')
    # reCAPTCHA markup in other forms on the page must not count
    assert not api.has_captcha('<form id="form-signin"></form><div class="invisible-captcha"></div>')
    err = '<div class="form-error-list"><p class="form-error-list-title">Au apărut următoarele erori:</p><ul><li class="form-error-list-item">Eroare generală autentificare</li></ul></div>'
    assert api.login_error_message(err) == "Eroare generală autentificare"
    assert api.login_error_message("<p>nimic</p>") is None
