# Schoonschip op de Raspberry Pi (met Claude terminal)

Op de Pi doet Schoonschip twee dingen: elke nacht je IMAP-mail scannen, en de app aanbieden in je thuisnetwerk (voor je telefoon en andere pc's).

## Voor jou: wat moet je doen?

1. Open **Claude terminal** op de Pi en plak deze opdracht:

   > Installeer Schoonschip volgens https://github.com/Endless1977/Schoonship/blob/main/INSTALLATIE-PI.md (de sectie "Voor Claude"). Laat me aan het eind het koppel-adres zien.

2. Claude laat je een **koppel-adres** zien, zoiets als `http://192.168.1.50:8765/login?token=...`.
   - **Android:** installeer de APK en plak dat adres in de app.
   - **Browser:** open het adres één keer. Daarna kun je gewoon `http://<pi-ip>:8765` gebruiken.

3. Mailaccount toevoegen. **Dit doe je zelf**, want je typt je wachtwoord in. Open een gewone SSH-terminal naar de Pi (niet in Claude) en typ:

   ```bash
   bash /mnt/ssd/Schoonschip/pi-mailaccount.sh mail.pcextreme.nl jouw@adres.nl
   ```

   Typ je wachtwoord als het script erom vraagt. Het script test eerst of inloggen lukt en slaat het wachtwoord pas daarna op, in een bestand dat alleen jij kunt lezen. Aliassen (andere adressen die op dezelfde mailbox binnenkomen) vul je in de app in bij **Instellingen**.

Bijwerken naar een nieuwe versie: vraag Claude om *"Schoonschip op de Pi bijwerken"*, of typ zelf `bash /mnt/ssd/Schoonschip/deploy-pi.sh`.

---

## Voor Claude

Je installeert Schoonschip op deze Raspberry Pi. Werk deze stappen in volgorde af en meld na elke stap kort het resultaat.

**Regels**
- Vraag nooit om mailwachtwoorden, typ ze niet in en zet ze niet in bestanden. Mailaccounts voegt de gebruiker zelf toe met `pi-mailaccount.sh` (zie stap 5).
- Zet geen poorten open naar internet (router, port forwarding) en wijzig niets aan Home Assistant of andere Docker-containers.
- Laat `config.json` en `geheimen.env` staan als ze al bestaan; `deploy-pi.sh` werkt ze zelf veilig bij.

**Stap 1 – Map kiezen.** Gebruik `/mnt/ssd/Schoonschip` als `/mnt/ssd` bestaat, anders `~/Schoonschip`. Hieronder heet die map `$MAP`.

**Stap 2 – Code ophalen.**
- Bestaat `$MAP/.git` al, dan: `git -C "$MAP" pull --ff-only`.
- Zo niet: `git clone https://github.com/Endless1977/Schoonship.git "$MAP"`. Is de bovenliggende map van root (zoals `/mnt/ssd`), maak `$MAP` dan eerst aan met `sudo mkdir -p "$MAP" && sudo chown "$USER": "$MAP"`.

**Stap 3 – Installeren.** Voer uit: `cd "$MAP" && bash deploy-pi.sh`. Het script vraagt om `sudo` voor de systemd-diensten. Lukt `sudo` niet zonder wachtwoord, vraag de gebruiker dan om de opdracht zelf in een terminal uit te voeren.

**Stap 4 – Controleren.**
- `systemctl is-active schoonschip` moet `active` geven.
- `systemctl list-timers schoonschip-scan.timer` moet de nachtelijke scan tonen.
- `curl -s http://127.0.0.1:<poort>/ping` moet `Schoonschip` geven. De poort staat in `config.json` bij `web.poort` (standaard 8765). Als die bezet was door een ander programma, kiest het script zelf de volgende vrije poort.
- Gaat er iets mis: bekijk `journalctl -u schoonschip -n 50 --no-pager`, los het op en draai `deploy-pi.sh` opnieuw.

**Stap 5 – Afronden.** Laat de gebruiker het **koppel-adres** zien dat het script aan het eind toont. Leg in twee zinnen uit:
- dat hij het adres in de Android-app plakt of één keer in een browser opent;
- dat hij zijn mailaccount zelf toevoegt in een eigen SSH-terminal met `bash $MAP/pi-mailaccount.sh <imap-server> <mailadres>`, omdat daar zijn wachtwoord bij komt.

**Optioneel – Vaultwarden.** Alleen als de gebruiker erom vraagt. Vaultwarden (`vaultwarden/server`) kan in Docker met data op `/mnt/ssd/vaultwarden`, `SIGNUPS_ALLOWED=false` nadat zijn account is aangemaakt, en alleen gebonden aan `127.0.0.1`. Bitwarden-apps eisen HTTPS: stel dat in via `tailscale serve` (als Tailscale aanwezig is) of overleg eerst met de gebruiker. Leg altijd uit wat je gaat doen voordat je containers start.
