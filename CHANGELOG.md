## v0.2.3

- Iconița și logo-ul Digi apar în Home Assistant (Setări → Dispozitive și servicii); necesită Home Assistant 2026.3 sau mai nou

## v0.2.2

- Codul SMS este trimis în câmpul așteptat de Digi (repară „Codul nu a fost acceptat: Array”)
- Cererile de verificare conțin exact parametrii portalului, ca în browser

## v0.2.1

- Trimiterea codului SMS folosește exact câmpurile cerute de portal (repară eroarea HTTP 500)
- Jurnal de depanare mai detaliat pentru verificarea în doi pași

## v0.2.0

- Suport pentru verificarea în doi pași Digi: după email și parolă, configurarea îți cere codul primit prin SMS
- Sesiunea se păstrează între reporniri, ca să nu fie nevoie de cod nou de fiecare dată
- Când sesiunea expiră, Home Assistant îți propune reautentificarea (cu cod nou)

## v0.1.1

- Login mai apropiat de formularul din browser (Origin/Referer corecte, fără câmpuri în plus)
- Mesajul de eroare primit de la Digi apare acum direct în fereastra de configurare
- „Eroare generală” de la Digi nu mai e raportată greșit ca parolă greșită
- Detectarea CAPTCHA se uită doar la formularul de login (înainte putea da alarme false)
- Jurnal de depanare detaliat (fără parolă) pentru diagnosticarea logării

## v0.1.0

Prima versiune.

- Configurare din interfață cu email/ID client și parolă, cu reautentificare
- Senzori: sold de plată, facturi neplătite, scadență, zile până la scadență, ultima factură, istoric, servicii active, IP public
- Senzori binari: factură neplătită, factură restantă
- Interval de actualizare configurabil (implicit 6 ore)
- Traduceri în română și engleză
