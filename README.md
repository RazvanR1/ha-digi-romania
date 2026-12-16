# Digi România pentru Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/RazvanR1/ha-digi-romania/actions/workflows/validate.yml/badge.svg)](https://github.com/RazvanR1/ha-digi-romania/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/RazvanR1/ha-digi-romania)](https://github.com/RazvanR1/ha-digi-romania/releases)

[![Adaugă în HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=RazvanR1&repository=ha-digi-romania&category=integration)

Integrare open-source, gratuită, care citește datele din contul tău de client
de pe [digi.ro](https://www.digi.ro/my-account) („Contul meu”). Nu are licență, nu trimite
date nicăieri în afară de digi.ro.

## Ce primești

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

## Instalare

### Prin HACS (recomandat)
1. Apasă butonul „Adaugă în HACS” de mai sus, sau: HACS → meniul ⋮ → *Custom repositories* →
   `https://github.com/RazvanR1/ha-digi-romania`, categoria **Integration**.
2. Caută „Digi România” în HACS, instalează, apoi repornește Home Assistant.

### Manual
1. Descarcă `digi_romania.zip` din ultimul [release](https://github.com/RazvanR1/ha-digi-romania/releases)
   și dezarhivează-l în `/config/custom_components/digi_romania/`.
2. Repornește Home Assistant.

### Configurare
*Setări → Dispozitive și servicii → Adaugă integrare → Digi România*, apoi emailul
(sau ID-ul de client) și parola de pe digi.ro.

Dacă ai verificarea în doi pași activă pe contul Digi, după parolă îți apare un pas
nou unde introduci codul primit prin SMS. Sesiunea rămâne salvată; când expiră,
Home Assistant îți afișează o notificare de reautentificare și îți cere un cod nou.

Dacă ai avut instalată altă integrare Digi, șterge-o înainte, ca să nu se încurce
entitățile.

## CAPTCHA

Pagina de login Digi are un reCAPTCHA invizibil care apare doar uneori. Integrarea
**nu** îl ocolește. Dacă Digi îl cere, vei vedea eroarea „Digi cere verificare
anti-robot”: autentifică-te o dată pe digi.ro din browser, așteaptă câteva minute și
reîncearcă. De aceea intervalul implicit e de 6 ore: puține logări, puțin risc.

## Exemplu de automatizare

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

## Teste

```bash
pip install pytest-homeassistant-custom-component beautifulsoup4
pytest
```

## Probleme și contribuții

Deschide un [issue](https://github.com/RazvanR1/ha-digi-romania/issues). Nu pune în issue
parola, emailul, codul de client sau capturi cu facturile tale.

## Notă

Proiect independent, neafiliat cu DIGI Romania S.A. Logo-ul și numele DIGI aparțin DIGI Romania S.A.
și sunt folosite doar ca să identifice serviciul la care se conectează integrarea. Folosește portalul public „Contul meu”,
care se poate schimba oricând. Licență: [MIT](LICENSE).
