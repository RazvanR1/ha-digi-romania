# Digi România for Home Assistant


[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/RazvanR1/ha-digi-romania/actions/workflows/validate.yml/badge.svg)](https://github.com/RazvanR1/ha-digi-romania/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/RazvanR1/ha-digi-romania)](https://github.com/RazvanR1/ha-digi-romania/releases)

[![Add to HACS / Adaugă în HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=RazvanR1&repository=ha-digi-romania&category=integration)

**[English](#-english) · [Română](#-română)**

## 🇬🇧 English

Free, open-source integration that reads the data from your customer account on
[digi.ro](https://www.digi.ro/my-account) ("Contul meu"). No license, and it sends data
nowhere except digi.ro.

### What you get

| Entity | What it shows |
|---|---|
| `sensor.digi_romania_amount_due` | Total unpaid amount (RON); attribute `facturi` with the unpaid invoices |
| `sensor.digi_romania_unpaid_invoices` | Number of unpaid invoices |
| `sensor.digi_romania_due_date` | Nearest due date of an unpaid invoice |
| `sensor.digi_romania_days_until_due` | Days left until the due date (negative = overdue) |
| `sensor.digi_romania_last_invoice` | Amount of the latest invoice (attributes: id, issue date, due date, paid) |
| `sensor.digi_romania_last_invoice_date` | Issue date of the latest invoice; attribute with the last 12 invoices |
| `sensor.digi_romania_active_services` | Number of active services; attribute with the list |
| `sensor.digi_romania_public_ip` | Public IPv4 of the internet subscription (disabled by default) |
| `sensor.digi_romania_client_code`, `..._last_update` | Diagnostics |
| `binary_sensor.digi_romania_unpaid_invoice` | On while there is an unpaid invoice |
| `binary_sensor.digi_romania_overdue_invoice` | On when an unpaid invoice is past its due date |

Entity IDs follow your Home Assistant language; with Romanian they look like `sensor.digi_romania_sold_de_plata`.

Data refreshes every 6 hours by default (1–48 hours, in Options).

### Installation

#### HACS (recommended)
1. Click "Add to HACS" above, or: HACS → ⋮ menu → *Custom repositories* →
   `https://github.com/RazvanR1/ha-digi-romania`, category **Integration**.
2. Search for "Digi România" in HACS, install it, then restart Home Assistant.

#### Manual
1. Download `digi_romania.zip` from the latest [release](https://github.com/RazvanR1/ha-digi-romania/releases)
   and unzip it into `/config/custom_components/digi_romania/`.
2. Restart Home Assistant.

#### Setup
*Settings → Devices & services → Add integration → Digi România*, then the email
(or client ID) and password you use on digi.ro.

If two-step verification is on for your Digi account, the next step asks for the code
you get by SMS. The session is saved; when it expires, Home Assistant shows a
re-authentication notice and asks for a new code.

If you had another Digi integration installed, remove it first so entities don't clash.

### CAPTCHA

The Digi login page has an invisible reCAPTCHA that only appears sometimes. This
integration does **not** bypass it. If Digi asks for it you'll see "Digi is asking for a
CAPTCHA": log in once on digi.ro in a browser, wait a few minutes and try again. That's
why the default interval is 6 hours: few logins, little risk.

### Example automation

```yaml
alias: Digi - invoice reminder
triggers:
  - trigger: numeric_state
    entity_id: sensor.digi_romania_days_until_due
    below: 4
actions:
  - action: notify.notify
    data:
      message: >
        Digi invoice of {{ states('sensor.digi_romania_amount_due') }} RON
        is due on {{ states('sensor.digi_romania_due_date') }}.
```

### Tests

```bash
pip install pytest-homeassistant-custom-component beautifulsoup4
pytest
```

### Issues and contributions

Open an [issue](https://github.com/RazvanR1/ha-digi-romania/issues). Don't put your password,
email, client code or screenshots of your invoices in it.

### Note

Independent project, not affiliated with DIGI Romania S.A. The DIGI name and logo belong to
DIGI Romania S.A. and are used only to identify the service this integration connects to.
It uses the public "Contul meu" portal, which may change at any time. License: [MIT](LICENSE).

## 🇷🇴 Română

Integrare open-source, gratuită, care citește datele din contul tău de client
de pe [digi.ro](https://www.digi.ro/my-account) („Contul meu”). Nu are licență, nu trimite
date nicăieri în afară de digi.ro.

### Ce primești

| Entitate | Ce arată |
|---|---|
| `sensor.digi_romania_sold_de_plata` | Suma totală neplătită (RON); atribut `facturi` cu facturile neplătite |
| `sensor.digi_romania_facturi_neplatite` | Numărul de facturi neplătite |
| `sensor.digi_romania_scadenta` | Cea mai apropiată dată scadentă a unei facturi neplătite |
| `sensor.digi_romania_zile_pana_la_scadenta` | Câte zile mai sunt până la scadență (negativ = depășită) |
| `sensor.digi_romania_ultima_factura` | Valoarea ultimei facturi emise (atribute: id, dată emitere, scadență, plătită) |
| `sensor.digi_romania_data_ultimei_facturi` | Data emiterii ultimei facturi; atribut cu ultimele 12 facturi |
| `sensor.digi_romania_servicii_active` | Numărul de servicii active; atribut cu lista lor |
| `sensor.digi_romania_ip_public` | IPv4 public al abonamentului de internet (dezactivat implicit) |
| `sensor.digi_romania_cod_client`, `..._ultima_actualizare` | Diagnostic |
| `binary_sensor.digi_romania_factura_neplatita` | Pornit cât timp ai o factură neplătită |
| `binary_sensor.digi_romania_factura_restanta` | Pornit dacă o factură neplătită a depășit scadența |

Numele entităților de mai sus apar așa dacă Home Assistant e setat în română; în engleză vor fi de forma `sensor.digi_romania_amount_due`.

Datele se actualizează implicit la 6 ore (configurabil 1–48 ore din Opțiuni).

### Instalare

#### Prin HACS (recomandat)
1. Apasă butonul „Adaugă în HACS” de mai sus, sau: HACS → meniul ⋮ → *Custom repositories* →
   `https://github.com/RazvanR1/ha-digi-romania`, categoria **Integration**.
2. Caută „Digi România” în HACS, instalează, apoi repornește Home Assistant.

#### Manual
1. Descarcă `digi_romania.zip` din ultimul [release](https://github.com/RazvanR1/ha-digi-romania/releases)
   și dezarhivează-l în `/config/custom_components/digi_romania/`.
2. Repornește Home Assistant.

#### Configurare
*Setări → Dispozitive și servicii → Adaugă integrare → Digi România*, apoi emailul
(sau ID-ul de client) și parola de pe digi.ro.

Dacă ai verificarea în doi pași activă pe contul Digi, după parolă îți apare un pas
nou unde introduci codul primit prin SMS. Sesiunea rămâne salvată; când expiră,
Home Assistant îți afișează o notificare de reautentificare și îți cere un cod nou.

Dacă ai avut instalată altă integrare Digi, șterge-o înainte, ca să nu se încurce
entitățile.

### CAPTCHA

Pagina de login Digi are un reCAPTCHA invizibil care apare doar uneori. Integrarea
**nu** îl ocolește. Dacă Digi îl cere, vei vedea eroarea „Digi cere verificare
anti-robot”: autentifică-te o dată pe digi.ro din browser, așteaptă câteva minute și
reîncearcă. De aceea intervalul implicit e de 6 ore: puține logări, puțin risc.

### Exemplu de automatizare

```yaml
alias: Digi - amintire factură
triggers:
  - trigger: numeric_state
    entity_id: sensor.digi_romania_zile_pana_la_scadenta
    below: 4
actions:
  - action: notify.notify
    data:
      message: >
        Factura Digi de {{ states('sensor.digi_romania_sold_de_plata') }} lei
        e scadentă pe {{ states('sensor.digi_romania_scadenta') }}.
```

### Teste

```bash
pip install pytest-homeassistant-custom-component beautifulsoup4
pytest
```

### Probleme și contribuții

Deschide un [issue](https://github.com/RazvanR1/ha-digi-romania/issues). Nu pune în issue
parola, emailul, codul de client sau capturi cu facturile tale.

### Notă

Proiect independent, neafiliat cu DIGI Romania S.A. Logo-ul și numele DIGI aparțin DIGI Romania S.A.
și sunt folosite doar ca să identifice serviciul la care se conectează integrarea. Folosește portalul public „Contul meu”,
care se poate schimba oricând. Licență: [MIT](LICENSE).
