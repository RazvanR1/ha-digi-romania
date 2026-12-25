## v0.2.5

**English**

- Ready for the HACS default list: every HACS check now runs. The integration itself is unchanged

**Română**

- Pregătită pentru lista implicită HACS: rulează toate verificările HACS. Integrarea în sine e neschimbată

## v0.2.4

**English**

- README, release notes and repository texts are now in English and Romanian

**Română**

- README-ul, notele de release și textele repo-ului sunt acum în engleză și română

## v0.2.3

**English**

- Digi icon and logo show in Home Assistant (Settings → Devices & services); needs Home Assistant 2026.3 or newer

**Română**

- Iconița și logo-ul Digi apar în Home Assistant (Setări → Dispozitive și servicii); necesită Home Assistant 2026.3 sau mai nou

## v0.2.2

**English**

- The SMS code is sent in the field Digi expects (fixes "The code was not accepted: Array")
- Verification requests carry exactly the portal's parameters, like the browser

**Română**

- Codul SMS este trimis în câmpul așteptat de Digi (repară „Codul nu a fost acceptat: Array”)
- Cererile de verificare conțin exact parametrii portalului, ca în browser

## v0.2.1

**English**

- Sending the SMS code uses exactly the fields the portal requires (fixes HTTP 500)
- More detailed debug logging for two-step verification

**Română**

- Trimiterea codului SMS folosește exact câmpurile cerute de portal (repară eroarea HTTP 500)
- Jurnal de depanare mai detaliat pentru verificarea în doi pași

## v0.2.0

**English**

- Support for Digi two-step verification: after email and password, setup asks for the SMS code
- The session is kept across restarts, so no new code is needed every time
- When the session expires, Home Assistant offers re-authentication (with a new code)

**Română**

- Suport pentru verificarea în doi pași Digi: după email și parolă, configurarea îți cere codul primit prin SMS
- Sesiunea se păstrează între reporniri, ca să nu fie nevoie de cod nou de fiecare dată
- Când sesiunea expiră, Home Assistant îți propune reautentificarea (cu cod nou)

## v0.1.1

**English**

- Login closer to the browser form (correct Origin/Referer, no extra fields)
- The error message from Digi is shown directly in the setup dialog
- Digi's "general error" is no longer reported as a wrong password
- CAPTCHA detection only looks at the login form (fewer false alarms)
- Detailed debug logging (without the password) to diagnose logins

**Română**

- Login mai apropiat de formularul din browser (Origin/Referer corecte, fără câmpuri în plus)
- Mesajul de eroare primit de la Digi apare acum direct în fereastra de configurare
- „Eroare generală” de la Digi nu mai e raportată greșit ca parolă greșită
- Detectarea CAPTCHA se uită doar la formularul de login (înainte putea da alarme false)
- Jurnal de depanare detaliat (fără parolă) pentru diagnosticarea logării

## v0.1.0

**English**

First release.
- Setup from the UI with email/client ID and password, with re-authentication
- Sensors: amount due, unpaid invoices, due date, days until due, last invoice, history, active services, public IP
- Binary sensors: unpaid invoice, overdue invoice
- Configurable update interval (6 hours by default)
- Romanian and English translations

**Română**

Prima versiune.

- Configurare din interfață cu email/ID client și parolă, cu reautentificare
- Senzori: sold de plată, facturi neplătite, scadență, zile până la scadență, ultima factură, istoric, servicii active, IP public
- Senzori binari: factură neplătită, factură restantă
- Interval de actualizare configurabil (implicit 6 ore)
- Traduceri în română și engleză
