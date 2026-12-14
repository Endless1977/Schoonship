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

## Installeren

Download de bestanden bij de nieuwste [Release](https://github.com/Endless1977/Schoonship/releases/latest).

**Windows:** download `Schoonschip-Setup-x.x.exe` en dubbelklik erop. Beheerdersrechten zijn niet nodig.
- De Bitwarden CLI zit er al in. Vink tijdens de installatie *Thunderbird installeren* aan als je Thunderbird nog niet hebt.
- Start Schoonschip via de snelkoppeling met het wapen. Er opent een venster (laat dat open zolang je de app gebruikt) en de app zelf opent in je browser.
- De eerste keer vul je bij **Instellingen** je naam en al je mailadressen in.
- Voor Vaultwarden: open eenmalig een opdrachtprompt en typ
  `"%LOCALAPPDATA%\Programs\Schoonschip\bw\bw.exe" config server https://jouw-vaultwarden`
  en daarna `... bw.exe login`.
- Windows SmartScreen kan waarschuwen omdat de installer niet commercieel ondertekend is. Klik dan op *Meer info → Toch uitvoeren*.

**Android:** download `Schoonschip-x.x.apk` op je telefoon en open het bestand. Sta één keer *installeren uit onbekende bron* toe.
- De app werkt samen met Schoonschip op je Raspberry Pi: plak bij de eerste keer het koppel-adres dat de Pi-installatie liet zien.
- Via het menu rechtsboven kun je de pagina vernieuwen of de koppeling wijzigen.

**Raspberry Pi:** zie [INSTALLATIE-PI.md](INSTALLATIE-PI.md). Die stappen voert Claude terminal voor je uit. Alleen je mailwachtwoord typ je zelf.

**Zelf draaien vanaf de broncode** (ontwikkelaars): `pip install -r requirements.txt`, daarna `python schoonschip.py`.

## Thunderbird instellen (in plaats van Outlook)

1. Installeer Thunderbird (thunderbird.net).
2. **Outlook.com/Hotmail-adressen**: voeg ze toe met *Account toevoegen*. Thunderbird gebruikt automatisch de nieuwe Microsoft-login (OAuth2). Gewoon inloggen met een wachtwoord via IMAP kan sinds september 2024 niet meer bij Outlook.com; daarom leest Schoonschip de mail die Thunderbird al op je pc bewaart.
3. Zorg dat Thunderbird de mail lokaal bewaart: *Accountinstellingen > Synchronisatie & opslag > "Berichten voor dit account op deze computer bewaren"* (staat standaard aan).
4. Oude mail uit Outlook overzetten: *Extra > Importeren* in Thunderbird.
5. Word-documenten **bewerken** doe je in LibreOffice Writer (gratis) of Word. Een document als **opgemaakte mail** versturen gaat via het tabblad *Word → mail*: download het concept, open het in Thunderbird (*Bestand > Openen > Opgeslagen bericht*) en kies *Bewerken als nieuw bericht*.
6. Zet Thunderbird als standaard-mailprogramma, dan openen de knoppen "Openen in mailprogramma" daar.

Let op: zolang je mail op een @outlook.com-adres binnenkomt, staat die ook bij Microsoft. Het nieuwe adres op het domein van je broer voeg je later als IMAP-account toe (in Thunderbird en in `config.json`).

## Instellingen

De meeste instellingen pas je aan in de app zelf (tabblad **Instellingen**). Ze staan in `config.json`: op Windows in `%APPDATA%\Schoonschip`, op de Pi in de programmamap. Alleen voor IMAP-accounts en netwerktoegang gebruik je het bestand of de Pi-scripts. Het wachtwoord van een IMAP-account staat nooit in `config.json`, maar in een omgevingsvariabele (`wachtwoord_env`). Op de Pi regelt `pi-mailaccount.sh` dat voor je.

## Raspberry Pi

Zie [INSTALLATIE-PI.md](INSTALLATIE-PI.md).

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

## Android: overige apps

- **Mail**: Thunderbird voor Android (Play Store / F-Droid).
- **Wachtwoorden**: de Bitwarden-app, met bij het inloggen *Zelf gehost* en het adres van je Vaultwarden. Zet automatisch invullen aan via *Instellingen > Wachtwoorden*.
- **Schoonschip**: de APK uit de Release (zie Installeren).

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
