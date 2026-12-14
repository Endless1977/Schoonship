#!/usr/bin/env python3
"""Schoonschip - privacy-opruimer voor je mail, accounts en wachtwoorden.

Gebruik:
  python schoonschip.py              start de webinterface op http://127.0.0.1:8765
  python schoonschip.py --scan       alleen mail scannen (voor de Pi / taakplanner)
  python schoonschip.py --host 0.0.0.0 --poort 8765   bereikbaar in je thuisnetwerk
                                     (dan is 'lan_token' in config.json verplicht)
"""
from __future__ import annotations

import argparse
import hmac
import io
import json
import secrets
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path

import requests
from flask import Flask, Response, abort, jsonify, make_response, request, send_file

from core import analyse, brieven, mailbronnen
from core.wachtwoorden import Bitwarden, BitwardenFout, Hibp, audit, genereer, sterkte, wijzig_url

MAP = Path(__file__).resolve().parent
DATA = MAP / "data"
CONFIG_PAD = MAP / "config.json"
VERSIE = "1.0"

STANDAARD_CONFIG = {
    "naam": "",
    "eigen_adressen": [],
    "bronnen": {
        "thunderbird": True,
        "thunderbird_profiel": "",
        "mbox_bestanden": [],
        "imap": [],
    },
    "hibp_api_sleutel": "",
    "bw_pad": "",
    "web": {"host": "127.0.0.1", "poort": 8765, "lan_token": "", "toegestane_hosts": []},
}


def laad_json(pad: Path, standaard):
    try:
        return json.loads(pad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return standaard


def bewaar_json(pad: Path, data) -> None:
    pad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pad.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(pad)


def laad_config() -> dict:
    cfg = json.loads(json.dumps(STANDAARD_CONFIG))
    eigen = laad_json(CONFIG_PAD, {})
    for k, v in eigen.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


# ---------------------------------------------------------------- scan

class Scanner:
    def __init__(self):
        self.bezig = False
        self.teller = 0
        self.melding = ""
        self.fouten: list[str] = []
        self.slot = threading.Lock()

    def berichten(self, cfg):
        bronnen = cfg["bronnen"]
        if bronnen.get("thunderbird"):
            profielen = ([Path(bronnen["thunderbird_profiel"])] if bronnen.get("thunderbird_profiel")
                         else mailbronnen.thunderbird_profielen())
            if not profielen:
                self.fouten.append("Geen Thunderbird-profiel gevonden.")
            for p in profielen:
                self.melding = f"Thunderbird: {p.name}"
                yield from mailbronnen.lees_thunderbird(p)
        for pad in bronnen.get("mbox_bestanden", []):
            self.melding = f"mbox: {pad}"
            yield from mailbronnen.lees_mbox_bestand(Path(pad))
        staat = laad_json(DATA / "imap_staat.json", {})
        cache = laad_json(DATA / "imap_headers.json", [])
        nieuw = []
        for acc in bronnen.get("imap", []):
            self.melding = f"IMAP: {acc.get('gebruiker')}"
            try:
                for b in mailbronnen.lees_imap(acc, staat):
                    nieuw.append(b)
                    yield b
            except Exception as e:
                self.fouten.append(f"IMAP {acc.get('gebruiker')}: {e}")
        if bronnen.get("imap"):
            # eerder gescande IMAP-headers ook meetellen (incrementele scan)
            yield from cache
            bewaar_json(DATA / "imap_headers.json", cache + nieuw)
            bewaar_json(DATA / "imap_staat.json", staat)

    def scan(self, cfg) -> dict:
        with self.slot:
            if self.bezig:
                raise RuntimeError("Er loopt al een scan.")
            self.bezig, self.teller, self.fouten = True, 0, []
        try:
            def tel(gen):
                for b in gen:
                    self.teller += 1
                    yield b
            overzicht = analyse.bouw_overzicht(tel(self.berichten(cfg)), set(cfg.get("eigen_adressen", [])))
            overzicht["gescand_op"] = datetime.now().isoformat(timespec="seconds")
            overzicht["fouten"] = self.fouten
            bewaar_json(DATA / "overzicht.json", overzicht)
            self.melding = f"Klaar: {overzicht['totaal_berichten']} berichten, {len(overzicht['sites'])} afzenders"
            return overzicht
        finally:
            self.bezig = False


# ---------------------------------------------------------------- web

def maak_app(cfg: dict, host: str) -> Flask:
    app = Flask(__name__, static_folder=str(MAP / "web" / "static"), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
    token = secrets.token_urlsafe(24)
    scanner = Scanner()
    bw = Bitwarden(cfg.get("bw_pad") or None)
    hibp = Hibp(cfg.get("hibp_api_sleutel"))
    downloads: dict[str, tuple[str, bytes, str]] = {}
    laatste_audit: dict = {}
    lan = host not in ("127.0.0.1", "localhost", "::1")
    lan_token = cfg["web"].get("lan_token") or ""
    toegestaan = {"127.0.0.1", "localhost", "[::1]", "::1"} | set(cfg["web"].get("toegestane_hosts", []))

    @app.before_request
    def beveiliging():
        # DNS-rebinding tegengaan: alleen bekende hostnamen
        hostnaam = request.host.rsplit(":", 1)[0] if not request.host.startswith("[") else request.host.split("]")[0] + "]"
        if hostnaam not in toegestaan:
            abort(403, "Onbekende host. Voeg hem toe aan web.toegestane_hosts in config.json.")
        if lan and request.path != "/login":
            if not hmac.compare_digest(request.cookies.get("ss_toegang", ""), lan_token):
                return Response("Niet ingelogd. Open /login?token=...", 401)
        if request.path.startswith("/api/"):
            if not hmac.compare_digest(request.headers.get("X-Schoonschip-Token", ""), token):
                abort(403, "Ongeldig token.")

    @app.after_request
    def koppen(resp):
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/login")
    def login():
        if not lan:
            return "Niet nodig op deze computer.", 200
        if hmac.compare_digest(request.args.get("token", ""), lan_token):
            r = make_response("<meta http-equiv='refresh' content='0;url=/'>Ingelogd.")
            r.set_cookie("ss_toegang", lan_token, httponly=True, samesite="Strict", max_age=30 * 86400)
            return r
        abort(401)

    @app.get("/")
    def index():
        html = (MAP / "web" / "index.html").read_text(encoding="utf-8")
        html = html.replace("{{TOKEN}}", token).replace("{{VERSIE}}", VERSIE)
        return Response(html, mimetype="text/html")

    def _json() -> dict:
        return request.get_json(silent=True) or {}

    def fout(msg, code=400):
        return jsonify({"fout": str(msg)}), code

    # ---- status & scan
    @app.get("/api/status")
    def status():
        ov = laad_json(DATA / "overzicht.json", {})
        return jsonify({
            "naam": cfg.get("naam"), "eigen_adressen": cfg.get("eigen_adressen"),
            "thunderbird_profielen": [str(p) for p in mailbronnen.thunderbird_profielen()],
            "imap": [a.get("gebruiker") for a in cfg["bronnen"].get("imap", [])],
            "laatste_scan": ov.get("gescand_op"), "hibp_sleutel": bool(cfg.get("hibp_api_sleutel")),
            "bitwarden": bw.status() | {"ontgrendeld": bool(bw.sessie)},
        })

    @app.post("/api/scan")
    def start_scan():
        if scanner.bezig:
            return fout("Er loopt al een scan.")
        threading.Thread(target=lambda: _veilig(scanner.scan, cfg), daemon=True).start()
        return jsonify({"ok": True})

    def _veilig(f, *a):
        try:
            f(*a)
        except Exception as e:
            scanner.fouten.append(str(e))
            scanner.melding = f"Fout: {e}"

    @app.get("/api/scan/voortgang")
    def voortgang():
        return jsonify({"bezig": scanner.bezig, "teller": scanner.teller, "melding": scanner.melding,
                        "fouten": scanner.fouten})

    @app.get("/api/overzicht")
    def overzicht():
        ov = laad_json(DATA / "overzicht.json", {"sites": [], "totaal_berichten": 0})
        acties = laad_json(DATA / "acties.json", {})
        kluis = set(laatste_audit.get("kluis_domeinen", []))
        for s in ov.get("sites", []):
            s["actie"] = acties.get(s["domein"])
            s["in_kluis"] = (s["domein"] in kluis) if kluis else None
        return jsonify(ov)

    @app.post("/api/actie")
    def actie():
        d = _json()
        acties = laad_json(DATA / "acties.json", {})
        if d.get("status"):
            acties[d["domein"]] = {"status": d["status"], "datum": datetime.now().strftime("%Y-%m-%d"),
                                   "notitie": d.get("notitie", "")}
        else:
            acties.pop(d["domein"], None)
        bewaar_json(DATA / "acties.json", acties)
        return jsonify({"ok": True})

    def _site(domein):
        for s in laad_json(DATA / "overzicht.json", {}).get("sites", []):
            if s["domein"] == domein:
                return s
        return None

    @app.post("/api/uitschrijven")
    def uitschrijven():
        d = _json()
        s = _site(d.get("domein"))
        if not s or not s.get("uitschrijven"):
            return fout("Geen uitschrijflink bekend voor deze afzender.")
        if s["oordeel"] == "verdacht":
            return fout("Verdachte afzender: niet uitschrijven (dat bevestigt alleen dat je adres bestaat). "
                        "Markeer als spam in Thunderbird.")
        u = s["uitschrijven"]
        if u["one_click"] and s["oordeel"] == "betrouwbaar" and d.get("een_klik"):
            try:
                r = requests.post(u["https"], data={"List-Unsubscribe": "One-Click"}, timeout=20,
                                  headers={"User-Agent": "Schoonschip-privacy-opruimer"}, allow_redirects=False)
                gelukt = r.status_code < 400
            except requests.RequestException as e:
                return fout(f"Uitschrijven mislukt: {e}")
            if gelukt:
                acties = laad_json(DATA / "acties.json", {})
                acties[s["domein"]] = {"status": "uitgeschreven", "datum": datetime.now().strftime("%Y-%m-%d")}
                bewaar_json(DATA / "acties.json", acties)
            return jsonify({"ok": gelukt, "code": r.status_code})
        return jsonify({"ok": False, "link": u["https"], "mailto": u["mailto"]})

    @app.post("/api/avg")
    def avg():
        d = _json()
        van = d.get("van") or (cfg.get("eigen_adressen") or [""])[0]
        b = brieven.avg_brief(d.get("soort", "verwijderen"), van, cfg.get("naam", ""), d.get("taal", "nl"),
                              d.get("extra", ""))
        aan = d.get("aan", "")
        if d.get("tekst"):  # door jou aangepaste tekst
            b["tekst"] = d["tekst"]
        eml = brieven.eml_concept(aan, van, b["onderwerp"], tekst=b["tekst"])
        did = uuid.uuid4().hex
        downloads[did] = (f"AVG-verzoek {d.get('domein', '')}.eml", eml, "message/rfc822")
        return jsonify({**b, "mailto": brieven.mailto_link(aan, b["onderwerp"], b["tekst"]),
                        "download": f"/api/download/{did}"})

    @app.get("/api/download/<did>")
    def download(did):
        if did not in downloads:
            abort(404)
        naam, data, mime = downloads.pop(did)
        return send_file(io.BytesIO(data), mimetype=mime, as_attachment=True, download_name=naam)

    # ---- Bitwarden
    @app.post("/api/bw/ontgrendel")
    def bw_ontgrendel():
        try:
            bw.ontgrendel(_json().get("wachtwoord", ""))
        except BitwardenFout as e:
            return fout(e)
        return jsonify({"ok": True})

    @app.post("/api/bw/vergrendel")
    def bw_vergrendel():
        try:
            bw.vergrendel()
        except BitwardenFout:
            pass
        laatste_audit.clear()
        return jsonify({"ok": True})

    @app.post("/api/bw/audit")
    def bw_audit():
        try:
            items = bw.items(vernieuw=True)
        except BitwardenFout as e:
            return fout(e)
        ov = laad_json(DATA / "overzicht.json", {})
        mail_dom = {s["domein"] for s in ov.get("sites", [])}
        res = audit(items, hibp, mail_dom, controleer_online=_json().get("online", True))
        kluis = set(res["kluis_domeinen"])
        res["niet_in_kluis"] = [
            {"domein": s["domein"], "naam": s["naam"], "laatste": s["laatste"]}
            for s in ov.get("sites", []) if s.get("heeft_account") and s["oordeel"] != "verdacht"
            and s["domein"] not in kluis]
        laatste_audit.clear()
        laatste_audit.update(res)
        return jsonify(res)

    @app.post("/api/bw/controleer")
    def bw_controleer():
        """Controleer een zelfgekozen wachtwoord: lek, sterkte, al in gebruik bij een ander item."""
        d = _json()
        w = d.get("wachtwoord", "")
        waarschuwingen = []
        try:
            n = hibp.wachtwoord_gelekt(w)
            if n:
                waarschuwingen.append(f"Dit wachtwoord komt {n:,}x voor in datalekken.".replace(",", "."))
        except Exception as e:
            waarschuwingen.append(f"Lekcheck niet gelukt: {e}")
        st = sterkte(w)
        if st["score"] <= 2:
            waarschuwingen.append(f"Sterkte: {st['label']}.")
        try:
            andere = [i.get("name") for i in bw.items() if i["id"] != d.get("id")
                      and (i.get("login") or {}).get("password") == w]
        except BitwardenFout:
            andere = []
        if andere:
            waarschuwingen.append("Al in gebruik bij: " + ", ".join(andere[:8])
                                  + ". Lekt één site, dan zijn ze allemaal open.")
        return jsonify({"waarschuwingen": waarschuwingen, "sterkte": st["label"]})

    @app.post("/api/bw/genereer")
    def bw_genereer():
        d = _json()
        return jsonify({"wachtwoord": genereer(d.get("lengte", 20), d.get("symbolen", True))})

    @app.post("/api/bw/opslaan")
    def bw_opslaan():
        d = _json()
        if not d.get("id") or not d.get("wachtwoord"):
            return fout("id en wachtwoord nodig")
        try:
            bw.zet_wachtwoord(d["id"], d["wachtwoord"])
        except BitwardenFout as e:
            return fout(e)
        return jsonify({"ok": True})

    @app.post("/api/bw/verwijder")
    def bw_verwijder():
        d = _json()
        try:
            bw.verwijder(d["id"])
        except BitwardenFout as e:
            return fout(e)
        return jsonify({"ok": True})

    @app.get("/api/wijzigurl")
    def wijzigurl():
        return jsonify({"url": wijzig_url(request.args.get("d", ""))})

    @app.post("/api/hibp/adressen")
    def hibp_adressen():
        if not cfg.get("hibp_api_sleutel"):
            return fout("Geen HIBP API-sleutel in config.json (betaald abonnement). "
                        "Gratis alternatief: vul je adres zelf in op haveibeenpwned.com.")
        uit = {}
        for a in cfg.get("eigen_adressen", []):
            try:
                uit[a] = hibp.adres_in_lekken(a)
            except Exception as e:
                uit[a] = {"fout": str(e)}
            time.sleep(6.5)  # binnen de laagste rate-limit blijven
        return jsonify(uit)

    # ---- Word -> mail
    @app.post("/api/word")
    def word():
        f = request.files.get("bestand")
        if not f or not f.filename.lower().endswith(".docx"):
            return fout("Kies een .docx-bestand (oude .doc eerst in Word/LibreOffice opslaan als .docx).")
        try:
            return jsonify(brieven.word_naar_html(f.read()))
        except Exception as e:
            return fout(f"Kon Word-bestand niet lezen: {e}")

    @app.post("/api/word/eml")
    def word_eml():
        d = _json()
        van = d.get("van") or (cfg.get("eigen_adressen") or [""])[0]
        eml = brieven.eml_concept(d.get("aan", ""), van, d.get("onderwerp", ""), html=d.get("html", ""))
        did = uuid.uuid4().hex
        downloads[did] = ((d.get("onderwerp") or "concept").strip()[:60] + ".eml", eml, "message/rfc822")
        return jsonify({"download": f"/api/download/{did}"})

    return app


def main():
    ap = argparse.ArgumentParser(description="Schoonschip privacy-opruimer")
    ap.add_argument("--scan", action="store_true", help="alleen scannen, geen webinterface")
    ap.add_argument("--host")
    ap.add_argument("--poort", type=int)
    ap.add_argument("--geen-browser", action="store_true")
    args = ap.parse_args()
    cfg = laad_config()
    if not CONFIG_PAD.exists():
        print("Let op: geen config.json gevonden, ik gebruik standaardinstellingen "
              "(kopieer config.voorbeeld.json naar config.json).")

    if args.scan:
        ov = Scanner().scan(cfg)
        print(f"{ov['totaal_berichten']} berichten, {len(ov['sites'])} afzenders.")
        for f in ov.get("fouten", []):
            print("  !", f)
        return

    host = args.host or cfg["web"]["host"]
    poort = args.poort or int(cfg["web"]["poort"])
    if host not in ("127.0.0.1", "localhost", "::1"):
        if len(cfg["web"].get("lan_token") or "") < 16:
            sys.exit("Voor gebruik in het netwerk moet web.lan_token (min. 16 tekens) in config.json staan.")
        if not cfg["web"].get("toegestane_hosts"):
            sys.exit("Zet het IP-adres/de naam van dit apparaat in web.toegestane_hosts in config.json.")
    app = maak_app(cfg, host)
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{poort}/"
    print(f"Schoonschip {VERSIE} draait op {url}  (Ctrl+C om te stoppen)")
    if not args.geen_browser and host in ("127.0.0.1", "localhost"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host=host, port=poort, debug=False, threaded=True)


if __name__ == "__main__":
    main()
