#!/usr/bin/env bash
# Schoonschip op de Raspberry Pi: dagelijkse IMAP-scan + webinterface in je thuisnetwerk.
# Gebruik:  bash deploy-pi.sh   (vanuit de Schoonschip-map)
set -e
MAP="$(cd "$(dirname "$0")" && pwd)"
cd "$MAP"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
[ -f config.json ] || cp config.voorbeeld.json config.json
[ -f geheimen.env ] || { printf 'SCHOONSCHIP_IMAP_1=\n' > geheimen.env; chmod 600 geheimen.env; }

sudo tee /etc/systemd/system/schoonschip.service >/dev/null <<UNIT
[Unit]
Description=Schoonschip privacy-opruimer (web)
After=network-online.target
[Service]
WorkingDirectory=$MAP
EnvironmentFile=$MAP/geheimen.env
ExecStart=$MAP/.venv/bin/python schoonschip.py --host 0.0.0.0 --geen-browser
User=$USER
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
User=$USER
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
sudo systemctl enable --now schoonschip-scan.timer
echo
echo "Klaar. Nog doen:"
echo " 1. Vul config.json in (eigen_adressen, imap, web.lan_token, web.toegestane_hosts)."
echo " 2. Zet IMAP-wachtwoorden in geheimen.env."
echo " 3. sudo systemctl enable --now schoonschip"
