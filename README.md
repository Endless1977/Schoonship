# ⚓ Schoonschip

<img src="web/static/wapen.png" align="right" height="120" alt="Wapen ENDLESS">

Een Endless-productie. Privacy-opruimer voor je mail, accounts en wachtwoorden. Draait volledig op je eigen computer of Raspberry Pi.

- **Mail scannen**: leest alleen de kopregels van je mail (afzender, onderwerp, datum, afmeldlink) uit Thunderbird of via IMAP. Daaruit bouwt het een lijst van alle sites en bedrijven die je adres hebben, met per site: account ja/nee, nieuwsbrief, bestellingen, en of de afzender echt is (DMARC/DKIM).
- **Opruimen per site**: officieel uitschrijven (1-klik waar de site dat ondersteunt), een kant-en-klaar **AVG-verzoek** (verwijderen of inzage, NL/EN), of de site markeren als "houden". Bij verdachte afzenders blokkeert Schoonschip het uitschrijven, want klikken bevestigt alleen dat je adres werkt.
- **Wachtwoorden (Bitwarden/Vaultwarden)**: één overzicht van al je logins met de problemen per login: *gelekt*, *site had een datalek nadat je je wachtwoord instelde*, *hergebruikt* (met groepsnummer), *zwak*, *dubbel item*, *ouder dan 3 jaar*, *geen mail meer van deze site*. Per login kun je:
  - een nieuw wachtwoord genereren of zelf een wachtwoord kiezen (dat wordt gecontroleerd op lekken en hergebruik),
  - het opslaan in Bitwarden (het oude blijft in de geschiedenis van het item),
  - de wijzigpagina van de site openen,
  - het item weggooien (gaat naar de prullenbak, 30 dagen terug te halen).
- **Word naar mail**: open een .docx, pas de tekst eventueel aan en download een opgemaakt mailconcept (.eml) met koppen, tabellen en plaatjes erin.
- Schoonschip **verstuurt zelf nooit mail en wist geen mail**.

## Privacy: wat gaat er naar internet?

| Wat | Waarheen | Wat precies |
|---|---|---|
| Wachtwoord-lekcheck | api.pwnedpasswords.com | Alleen de eerste 5 tekens van de SHA-1-hash, met padding. Gratis, geen account. |
| Lijst met gehackte sites | haveibeenpwned.com | Niets van jou: de openbare lijst wordt alleen gedownload. |
| E-mailadressen in lekken (optioneel) | haveibeenpwned.com | Je e-mailadressen, alleen als je zelf een betaalde API-sleutel instelt en op de knop drukt. |
| 1-klik-uitschrijven | de site zelf | Alleen als jij op de knop drukt. |

Alles wat de scan oplevert staat in de map `data/` en blijft daar. De webinterface krijgt nooit wachtwoorden te zien, alleen de uitkomst van de controles.

## Installeren op Windows

1. Installeer **Python 3.11 of nieuwer** (python.org; vink "Add to PATH" aan).
2. Installeer de **Bitwarden CLI**: `winget install Bitwarden.CLI`
   - Eenmalig, voor Vaultwarden: `bw config server https://jouw-vaultwarden-adres`
   - Daarna eenmalig inloggen: `bw login`
3. Dubbelklik **Start-Schoonschip.bat**. De eerste keer worden de onderdelen geïnstalleerd en wordt `config.json` aangemaakt.
4. Vul in `config.json` je naam en je eigen mailadressen in en start opnieuw. De browser opent op http://127.0.0.1:8765.

De interface heeft de bekende Endless-stijl: neon-blauw met oranje accenten. Het lettertype zit in de app zelf, dus er wordt niets van Google Fonts geladen. Onder de knop **Over** (rechtsboven, met het wapen) staan de credits.

## Thunderbird instellen (in plaats van Outlook)

1. Installeer Thunderbird (thunderbird.net).
2. **Outlook.com/Hotmail-adressen**: voeg ze toe met *Account toevoegen*. Thunderbird gebruikt automatisch de nieuwe Microsoft-login (OAuth2). Gewoon inloggen met een wachtwoord via IMAP kan sinds september 2024 niet meer bij Outlook.com; daarom leest Schoonschip de mail die Thunderbird al op je pc bewaart.
3. Zorg dat Thunderbird de mail lokaal bewaart: *Accountinstellingen > Synchronisatie & opslag > "Berichten voor dit account op deze computer bewaren"* (staat standaard aan).
4. Oude mail uit Outlook overzetten: *Extra > Importeren* in Thunderbird.
5. Word-documenten **bewerken** doe je in LibreOffice Writer (gratis) of Word. Een document als **opgemaakte mail** versturen gaat via het tabblad *Word → mail*: download het concept, open het in Thunderbird (*Bestand > Openen > Opgeslagen bericht*) en kies *Bewerken als nieuw bericht*.
6. Zet Thunderbird als standaard-mailprogramma, dan openen de knoppen "Openen in mailprogramma" daar.

Let op: zolang je mail op een @outlook.com-adres binnenkomt, staat die ook bij Microsoft. Het nieuwe adres op het domein van je broer voeg je later als IMAP-account toe (in Thunderbird en in `config.json`).

## config.json

| Instelling | Uitleg |
|---|---|
| `naam` | Komt onder AVG-verzoeken te staan. |
| `eigen_adressen` | Al je mailadressen. Eigen verstuurde mail wordt overgeslagen, en de adressen worden gebruikt in AVG-verzoeken en voor de HIBP-check. |
| `bronnen.thunderbird` | `true` = Thunderbird-profiel automatisch zoeken. |
| `bronnen.thunderbird_profiel` | Optioneel een vast pad naar je profielmap. |
| `bronnen.mbox_bestanden` | Optioneel losse .mbox-exports. |
| `bronnen.imap` | IMAP-accounts (read-only). Het wachtwoord staat nooit in de config, maar in een omgevingsvariabele (`wachtwoord_env`). |
| `hibp_api_sleutel` | Optioneel, betaald. Alleen nodig om je e-mailadressen automatisch in datalekken op te zoeken. |
| `bw_pad` | Optioneel pad naar `bw.exe` als die niet gevonden wordt. |
| `web.lan_token` / `web.toegestane_hosts` | Alleen nodig voor gebruik in je netwerk (Pi). |

## Raspberry Pi (Pi-Crunsher): nachtelijke scan + bereikbaar vanaf je telefoon

```bash
cd /mnt/ssd && git clone https://github.com/Endless1977/Schoonship.git Schoonschip && cd Schoonschip
bash deploy-pi.sh
```

- Zet in `config.json` je IMAP-accounts, een lang `web.lan_token` (bijv. de uitvoer van `openssl rand -hex 24`) en bij `web.toegestane_hosts` het IP-adres of de naam van de Pi.
- Zet de IMAP-wachtwoorden in `geheimen.env` (alleen leesbaar voor jou).
- `sudo systemctl enable --now schoonschip`
- Open op je telefoon of pc eenmalig `http://<pi-ip>:8765/login?token=<lan_token>`. Daarna onthoudt de browser dat je ingelogd bent.
- Elke nacht om 03:17 wordt nieuwe mail gescand (alleen nieuwe berichten).
- Op de Pi kan Schoonschip niet bij je Thunderbird op de pc. Daar werkt het alleen met IMAP-accounts, zoals het domein van je broer.

### Vaultwarden op de Pi (je eigen Bitwarden-server)

Vaultwarden draait prima naast Home Assistant in Docker. Bitwarden-apps eisen wel **HTTPS**. De makkelijkste route is Tailscale (`tailscale serve`) of Caddy met een eigen certificaat.

```yaml
# docker-compose.yml
services:
  vaultwarden:
    image: vaultwarden/server:latest
    restart: unless-stopped
    volumes: ["/mnt/ssd/vaultwarden:/data"]
    environment:
      SIGNUPS_ALLOWED: "false"   # na het aanmaken van je eigen account
    ports: ["127.0.0.1:8081:80"]
```

Bestaande wachtwoorden overzetten: exporteer ze uit je browser (Chrome/Edge: *Wachtwoorden > Exporteren*, als CSV) en importeer ze in de Bitwarden-webkluis. **Verwijder het CSV-bestand daarna meteen**, want daarin staan al je wachtwoorden leesbaar. Zet daarna het opslaan van wachtwoorden in je browser uit.

## Android

- **Mail**: Thunderbird voor Android (Play Store / F-Droid).
- **Wachtwoorden**: de Bitwarden-app, met bij het inloggen *Zelf gehost* en het adres van je Vaultwarden. Zet automatisch invullen aan via *Instellingen > Wachtwoorden*.
- **Schoonschip**: open de webinterface van de Pi in je browser (zie hierboven).

## Werkwijze voor "eens en voor altijd opgeruimd"

1. Thunderbird instellen en alle mailadressen toevoegen. Daarna in Schoonschip **Scan starten**.
2. Tab **Afzenders & accounts**: filter op *Nieuwsbrieven*, schrijf je uit waar je niets meer mee wilt. Filter daarna op *Met account* en stuur een AVG-verzoek naar sites die je niet meer gebruikt.
3. Tab **Wachtwoorden**: ontgrendel de kluis en werk de lijst van boven naar beneden af. Eerst *gelekt* en *site had lek*, dan *hergebruikt*, dan *zwak*.
4. Kijk bij *Accounts uit je mail die niet in je kluis staan*: ofwel toevoegen aan Bitwarden, ofwel het account laten verwijderen.
5. Zet tweestapsverificatie aan bij je mail, Bitwarden en de belangrijkste accounts (bank, Microsoft, Google, webshops met opgeslagen betaalgegevens).

## Grenzen (eerlijk)

- Wachtwoorden **op de sites zelf** wijzigen kan Schoonschip niet automatisch: elke site heeft een eigen pagina, met 2FA en captcha's. Schoonschip opent de wijzigpagina (`/.well-known/change-password`; sites die dat niet kennen, sturen je meestal naar de inlogpagina) en Bitwarden vult in.
- Testen of wachtwoorden nog werken door overal in te loggen gebeurt bewust niet. Sites zien dat als een aanval en blokkeren je account.
- Het herkennen van accounts gebeurt op trefwoorden in onderwerpregels (NL/EN/DE). Zeldzame afzenders kun je via *Info* zelf beoordelen.
- Een AVG-verzoek moet naar het privacy-adres van de site. Dat staat in hun privacyverklaring (via *Info > Privacyverklaring zoeken*).
