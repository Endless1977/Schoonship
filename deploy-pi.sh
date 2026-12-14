#!/usr/bin/env bash
# Schoonschip op de Raspberry Pi installeren of bijwerken.
#   bash deploy-pi.sh          (vanuit de Schoonschip-map; opnieuw draaien = bijwerken)
# Doet: Python-omgeving, config.json met toegangssleutel, systemd-dienst (web) en nachtelijke scan.
# Mailwachtwoorden worden hier NIET gevraagd; dat doe je zelf met: bash pi-mailaccount.sh
set -euo pipefail
MAP="$(cd "$(dirname "$0")" && pwd)"
cd "$MAP"
POORT="${SCHOONSCHIP_POORT:-}"   # leeg = poort uit config.json houden (standaard 8765)
GEBRUIKER="$(id -un)"

echo "==> Benodigde pakketten controleren"
if ! python3 -c "import venv, ensurepip" 2>/dev/null; then
  sudo apt-get update -qq && sudo apt-get install -y -qq python3-venv python3-pip
fi

if [ -d .git ]; then
  echo "==> Nieuwste versie ophalen"
  git pull --ff-only || echo "   (git pull overgeslagen)"
fi

echo "==> Python-omgeving"
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "==> Instellingen (config.json)"
.venv/bin/python - "$POORT" <<'PY'
import json, secrets, socket, subprocess, sys
from pathlib import Path
pad = Path("config.json")
cfg = json.loads(pad.read_text(encoding="utf-8")) if pad.exists() else {"naam": "", "eigen_adressen": [], "bronnen": {"thunderbird": False, "imap": []}}
web = cfg.setdefault("web", {})
web["host"] = "0.0.0.0"
if sys.argv[1]:
    web["poort"] = int(sys.argv[1])
web.setdefault("poort", 8765)

def bezet(p):
    try:
        socket.create_connection(("127.0.0.1", p), timeout=0.5).close()
        return True
    except OSError:
        return False

def is_schoonschip(p):
    import urllib.request
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(f"http://127.0.0.1:{p}/ping", timeout=2).read().startswith(b"Schoonschip")
    except Exception:
        return False

p = int(web["poort"])
while bezet(p) and not is_schoonschip(p):
    print(f"   Poort {p} is bezet door een ander programma, ik probeer {p + 1}")
    p += 1
web["poort"] = p
if len(web.get("lan_token") or "") < 16:
    web["lan_token"] = secrets.token_urlsafe(24)
hosts = set(web.get("toegestane_hosts") or [])
try:
    hosts.update(subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split())
except Exception:
    pass
naam = socket.gethostname()
hosts.update({naam, naam + ".local", naam.lower(), naam.lower() + ".local"})
web["toegestane_hosts"] = sorted(h for h in hosts if ":" not in h)  # alleen IPv4/namen
cfg.setdefault("bronnen", {}).setdefault("thunderbird", False)
pad.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
pad.chmod(0o600)
PY
[ -f geheimen.env ] || { : > geheimen.env; }
chmod 600 geheimen.env

echo "==> Diensten (systemd)"
sudo tee /etc/systemd/system/schoonschip.service >/dev/null <<UNIT
[Unit]
Description=Schoonschip privacy-opruimer (web)
After=network-online.target
Wants=network-online.target
[Service]
WorkingDirectory=$MAP
EnvironmentFile=$MAP/geheimen.env
ExecStart=$MAP/.venv/bin/python schoonschip.py --geen-browser
User=$GEBRUIKER
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT

sudo tee /etc/systemd/system/schoonschip-scan.service >/dev/null <<UNIT
[Unit]
Description=Schoonschip mailscan
[Service]
Type=oneshot
WorkingDirectory=$MAP
EnvironmentFile=$MAP/geheimen.env
ExecStart=$MAP/.venv/bin/python schoonschip.py --scan
User=$GEBRUIKER
UNIT

sudo tee /etc/systemd/system/schoonschip-scan.timer >/dev/null <<UNIT
[Unit]
Description=Schoonschip mailscan elke nacht
[Timer]
OnCalendar=*-*-* 03:17
Persistent=true
[Install]
WantedBy=timers.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable -q --now schoonschip-scan.timer
sudo systemctl enable -q schoonschip.service
sudo systemctl restart schoonschip.service
sleep 3

if systemctl is-active -q schoonschip.service; then STATUS="draait"; else STATUS="NIET gestart (zie: journalctl -u schoonschip -n 50)"; fi
TOKEN="$(.venv/bin/python -c 'import json;print(json.load(open("config.json"))["web"]["lan_token"])')"
POORT="$(.venv/bin/python -c 'import json;print(json.load(open("config.json"))["web"]["poort"])')"
IP="$(hostname -I | awk '{print $1}')"
echo
echo "================================================================"
echo " Schoonschip $STATUS"
echo
echo " KOPPEL-ADRES (voor de Android-app en je browser):"
echo "   http://$IP:$POORT/login?token=$TOKEN"
echo
echo " Daarna nog zelf doen (in een eigen terminal):"
echo "   bash $MAP/pi-mailaccount.sh     mailaccount + wachtwoord toevoegen"
echo "================================================================"
