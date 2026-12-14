#!/usr/bin/env bash
# Een IMAP-mailaccount toevoegen aan Schoonschip op de Pi.
# Dit script draai je ZELF in een terminal, want het vraagt je wachtwoord
# (het wachtwoord komt alleen in geheimen.env, alleen leesbaar voor jou).
#   bash pi-mailaccount.sh [server] [gebruikersnaam]
set -euo pipefail
MAP="$(cd "$(dirname "$0")" && pwd)"
cd "$MAP"
[ -x .venv/bin/python ] || { echo "Draai eerst: bash deploy-pi.sh"; exit 1; }

SERVER="${1:-}"; GEBR="${2:-}"
[ -n "$SERVER" ] || read -rp "IMAP-server (bijv. mail.pcextreme.nl): " SERVER
[ -n "$GEBR" ] || read -rp "Gebruikersnaam (meestal je volledige mailadres): " GEBR
read -rp "Poort [993]: " POORT; POORT="${POORT:-993}"
read -rsp "Wachtwoord (je ziet niets tijdens het typen): " WW; echo
[ -n "$WW" ] || { echo "Geen wachtwoord ingevuld, gestopt."; exit 1; }

echo "Inloggen testen..."
if ! SCHOONSCHIP_TEST_WW="$WW" .venv/bin/python - "$SERVER" "$POORT" "$GEBR" <<'PY'
import imaplib, os, sys
s, p, u = sys.argv[1], int(sys.argv[2]), sys.argv[3]
try:
    c = imaplib.IMAP4_SSL(s, p, timeout=20); c.login(u, os.environ["SCHOONSCHIP_TEST_WW"]); c.logout()
    print("Inloggen gelukt.")
except Exception as e:
    print("Inloggen mislukt:", e); sys.exit(1)
PY
then
  echo "Er is niets opgeslagen. Controleer server, gebruikersnaam en wachtwoord."; exit 1
fi

VAR=$(.venv/bin/python - "$SERVER" "$POORT" "$GEBR" <<'PY'
import json, re, sys
from pathlib import Path
s, p, u = sys.argv[1], int(sys.argv[2]), sys.argv[3]
pad = Path("config.json"); cfg = json.loads(pad.read_text(encoding="utf-8"))
imap = cfg.setdefault("bronnen", {}).setdefault("imap", [])
bestaand = next((a for a in imap if a.get("gebruiker", "").lower() == u.lower()), None)
var = (bestaand or {}).get("wachtwoord_env") or "SCHOONSCHIP_IMAP_" + re.sub(r"[^A-Z0-9]", "_", u.upper())
item = {"server": s, "poort": p, "gebruiker": u, "wachtwoord_env": var}
if bestaand: bestaand.update(item)
else: imap.append(item)
adressen = set(a.lower() for a in cfg.get("eigen_adressen", []))
if "@" in u: adressen.add(u.lower())
cfg["eigen_adressen"] = sorted(adressen)
pad.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
print(var)
PY
)
touch geheimen.env; chmod 600 geheimen.env
grep -v "^${VAR}=" geheimen.env > geheimen.env.tmp || true
ESC="${WW//\\/\\\\}"; ESC="${ESC//\"/\\\"}"
printf '%s="%s"\n' "$VAR" "$ESC" >> geheimen.env.tmp
unset ESC
mv geheimen.env.tmp geheimen.env; chmod 600 geheimen.env
unset WW

sudo systemctl restart schoonschip.service
echo "Account $GEBR toegevoegd. Eerste scan starten..."
sudo systemctl start schoonschip-scan.service && echo "Scan klaar. Open Schoonschip om het resultaat te zien."
echo "Aliassen (andere adressen op dezelfde mailbox) vul je in bij Instellingen in de app."
