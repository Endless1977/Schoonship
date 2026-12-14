"""Wachtwoorden: koppeling met Bitwarden/Vaultwarden via de officiële `bw` CLI,
plus controles tegen Have I Been Pwned.

Privacy-ontwerp:
  * Wachtwoorden verlaten je computer NOOIT. Voor de lekcheck gaan alleen de
    eerste 5 tekens van de SHA-1-hash naar api.pwnedpasswords.com (k-anonimiteit,
    met padding). Gratis, geen account nodig.
  * De webinterface krijgt nooit wachtwoorden te zien, alleen vlaggen
    (gelekt / zwak / dubbel / te oud). Alleen een NIEUW gegenereerd wachtwoord
    wordt één keer getoond zodat je het op de site kunt invullen.
  * De Bitwarden-sessie staat alleen in het geheugen en verdwijnt bij afsluiten.
  * Wijzigen in Bitwarden bewaart het oude wachtwoord automatisch in de
    wachtwoordgeschiedenis van het item. Verwijderen = naar de prullenbak (30 dagen).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import string
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

import requests

from .analyse import domein_uit_url

UA = {"User-Agent": "Schoonschip-privacy-opruimer"}


class BitwardenFout(RuntimeError):
    pass


class Bitwarden:
    def __init__(self, bw_pad: str | None = None):
        self.bw = bw_pad or shutil.which("bw") or shutil.which("bw.cmd") or "bw"
        self.sessie: str | None = None
        self._items_cache: list[dict] | None = None

    # -- laag niveau
    def _run(self, *args, invoer: str | None = None, extra_env: dict | None = None, timeout=120) -> str:
        env = dict(os.environ)
        if self.sessie:
            env["BW_SESSION"] = self.sessie
        env["BW_NOINTERACTION"] = "true"
        if extra_env:
            env.update(extra_env)
        try:
            p = subprocess.run([self.bw, *args], input=invoer, capture_output=True, text=True,
                               env=env, timeout=timeout, encoding="utf-8")
        except FileNotFoundError:
            raise BitwardenFout("Bitwarden CLI (bw) niet gevonden. Installeer: winget install Bitwarden.CLI "
                                "of npm i -g @bitwarden/cli")
        if p.returncode != 0:
            raise BitwardenFout((p.stderr or p.stdout or "onbekende fout").strip()[:400])
        return p.stdout

    # -- status / ontgrendelen
    def status(self) -> dict:
        try:
            st = json.loads(self._run("status"))
        except BitwardenFout as e:
            return {"status": "geen_cli", "fout": str(e)}
        except json.JSONDecodeError:
            return {"status": "onbekend"}
        return {"status": st.get("status"), "server": st.get("serverUrl"), "gebruiker": st.get("userEmail")}

    def ontgrendel(self, hoofdwachtwoord: str) -> None:
        # via een omgevingsvariabele, zodat het wachtwoord niet in de proceslijst staat
        sleutel = "SCHOONSCHIP_BW_" + secrets.token_hex(4).upper()
        uit = self._run("unlock", "--passwordenv", sleutel, "--raw", extra_env={sleutel: hoofdwachtwoord})
        self.sessie = uit.strip() or None
        if not self.sessie:
            raise BitwardenFout("Ontgrendelen mislukt.")
        try:
            self._run("sync")
        except BitwardenFout:
            pass  # offline is ook goed
        self._items_cache = None

    def vergrendel(self) -> None:
        try:
            self._run("lock")
        finally:
            self.sessie = None
            self._items_cache = None

    def vereis_sessie(self):
        if not self.sessie:
            raise BitwardenFout("Kluis is vergrendeld. Ontgrendel eerst.")

    # -- items
    def items(self, vernieuw: bool = False) -> list[dict]:
        self.vereis_sessie()
        if self._items_cache is None or vernieuw:
            self._items_cache = [i for i in json.loads(self._run("list", "items")) if i.get("type") == 1]
        return self._items_cache

    def item(self, item_id: str) -> dict:
        self.vereis_sessie()
        return json.loads(self._run("get", "item", item_id))

    def zet_wachtwoord(self, item_id: str, nieuw: str) -> None:
        it = self.item(item_id)
        it.setdefault("login", {})["password"] = nieuw
        gecodeerd = base64.b64encode(json.dumps(it).encode("utf-8")).decode()
        self._run("edit", "item", item_id, gecodeerd)
        self._items_cache = None

    def verwijder(self, item_id: str) -> None:
        self.vereis_sessie()
        self._run("delete", "item", item_id)  # zonder --permanent: prullenbak
        self._items_cache = None


# ---------------------------------------------------------------- generator

def genereer(lengte: int = 20, symbolen: bool = True) -> str:
    lengte = max(12, min(int(lengte), 128))
    tekens = string.ascii_letters + string.digits + ("!@#$%^&*-_=+?" if symbolen else "")
    while True:
        w = "".join(secrets.choice(tekens) for _ in range(lengte))
        if (any(c.islower() for c in w) and any(c.isupper() for c in w) and any(c.isdigit() for c in w)
                and (not symbolen or any(not c.isalnum() for c in w))):
            return w


def sterkte(w: str) -> dict:
    if not w:
        return {"score": 0, "label": "leeg"}
    klassen = sum([any(c.islower() for c in w), any(c.isupper() for c in w),
                   any(c.isdigit() for c in w), any(not c.isalnum() for c in w)])
    score = 0
    score += 2 if len(w) >= 16 else 1 if len(w) >= 12 else 0
    score += 1 if klassen >= 3 else 0
    score += 1 if len(set(w)) >= len(w) * 0.6 else 0
    if re.search(r"(.)\1\1|1234|abcd|qwert|azert|wachtwoord|password|welkom|welcome", w.lower()):
        score = min(score, 1)
    labels = ["zeer zwak", "zwak", "matig", "goed", "sterk"]
    return {"score": score, "label": labels[score]}


# ---------------------------------------------------------------- HIBP

class Hibp:
    def __init__(self, api_sleutel: str | None = None):
        self.api_sleutel = api_sleutel or None
        self._range_cache: dict[str, dict[str, int]] = {}
        self._lekken: list[dict] | None = None

    def wachtwoord_gelekt(self, wachtwoord: str) -> int:
        """Aantal keer gezien in lekken (0 = niet gevonden). Alleen hash-prefix gaat het net op."""
        h = hashlib.sha1(wachtwoord.encode("utf-8")).hexdigest().upper()
        prefix, rest = h[:5], h[5:]
        if prefix not in self._range_cache:
            r = requests.get(f"https://api.pwnedpasswords.com/range/{prefix}",
                             headers={**UA, "Add-Padding": "true"}, timeout=20)
            r.raise_for_status()
            tabel = {}
            for regel in r.text.splitlines():
                suf, _, n = regel.partition(":")
                if n.strip().isdigit() and int(n) > 0:
                    tabel[suf.strip()] = int(n)
            self._range_cache[prefix] = tabel
        return self._range_cache[prefix].get(rest, 0)

    def alle_lekken(self) -> list[dict]:
        """Openbare lijst van alle bekende datalekken (gratis, geen sleutel)."""
        if self._lekken is None:
            r = requests.get("https://haveibeenpwned.com/api/v3/breaches", headers=UA, timeout=30)
            r.raise_for_status()
            self._lekken = r.json()
        return self._lekken

    def lekken_per_domein(self) -> dict[str, list[dict]]:
        uit = defaultdict(list)
        for l in self.alle_lekken():
            d = domein_uit_url(l.get("Domain") or "")
            if d:
                uit[d].append({"naam": l.get("Title") or l.get("Name"), "datum": l.get("BreachDate"),
                               "gegevens": l.get("DataClasses", [])[:8]})
        return uit

    def adres_in_lekken(self, email: str) -> list[dict]:
        """Vereist een (betaalde) HIBP API-sleutel."""
        if not self.api_sleutel:
            raise RuntimeError("Geen HIBP API-sleutel ingesteld.")
        r = requests.get(f"https://haveibeenpwned.com/api/v3/breachedaccount/{requests.utils.quote(email)}",
                         params={"truncateResponse": "false"},
                         headers={**UA, "hibp-api-key": self.api_sleutel}, timeout=20)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return [{"naam": l.get("Title"), "domein": l.get("Domain"), "datum": l.get("BreachDate"),
                 "gegevens": l.get("DataClasses", [])[:8]} for l in r.json()]


# ---------------------------------------------------------------- audit

def _datum(s: str | None):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def audit(items: list[dict], hibp: Hibp | None, mail_domeinen: set[str] | None = None,
          controleer_online: bool = True) -> dict:
    """Maakt een veilig overzicht (zonder wachtwoorden) van alle logins."""
    mail_domeinen = mail_domeinen or set()
    per_hash = defaultdict(list)
    per_login = defaultdict(list)
    for it in items:
        w = (it.get("login") or {}).get("password") or ""
        if w:
            per_hash[hashlib.sha256(w.encode()).hexdigest()].append(it["id"])

    lekken_dom = {}
    fouten = []
    if hibp and controleer_online:
        try:
            lekken_dom = hibp.lekken_per_domein()
        except Exception as e:
            fouten.append(f"Lijst met gehackte sites niet opgehaald ({type(e).__name__}).")

    rijen = []
    nu = datetime.now(timezone.utc)
    for it in items:
        login = it.get("login") or {}
        w = login.get("password") or ""
        uris = [u.get("uri") for u in (login.get("uris") or []) if u.get("uri")]
        domeinen = sorted({domein_uit_url(u) for u in uris if domein_uit_url(u)})
        hoofd = domeinen[0] if domeinen else ""
        per_login[(hoofd, (login.get("username") or "").lower())].append(it["id"])
        gewijzigd = _datum(login.get("passwordRevisionDate")) or _datum(it.get("creationDate"))
        leeftijd = (nu - gewijzigd).days if gewijzigd else None
        vlaggen = []
        keer_gelekt = 0
        if not w:
            vlaggen.append("geen_wachtwoord")
        else:
            if hibp and controleer_online:
                try:
                    keer_gelekt = hibp.wachtwoord_gelekt(w)
                except Exception as e:
                    fouten.append(f"Pwned Passwords niet bereikbaar ({type(e).__name__}); lekcheck overgeslagen.")
                    controleer_online = False  # niet voor elk wachtwoord opnieuw proberen
            if keer_gelekt:
                vlaggen.append("gelekt")
            if len(per_hash[hashlib.sha256(w.encode()).hexdigest()]) > 1:
                vlaggen.append("hergebruikt")
            if sterkte(w)["score"] <= 1:
                vlaggen.append("zwak")
        site_lekken = []
        for d in domeinen:
            for l in lekken_dom.get(d, []):
                lekdatum = _datum((l.get("datum") or "") + "T00:00:00+00:00")
                na_wijziging = not gewijzigd or (lekdatum and lekdatum >= gewijzigd)
                site_lekken.append({**l, "wachtwoord_van_voor_lek": bool(na_wijziging)})
        if any(l["wachtwoord_van_voor_lek"] for l in site_lekken):
            vlaggen.append("site_gelekt")
        if leeftijd and leeftijd > 3 * 365:
            vlaggen.append("oud")
        if domeinen and mail_domeinen and not (set(domeinen) & mail_domeinen):
            vlaggen.append("geen_mail_activiteit")
        rijen.append({
            "id": it["id"], "naam": it.get("name"), "gebruiker": login.get("username") or "",
            "domeinen": domeinen, "uri": uris[0] if uris else "", "vlaggen": vlaggen,
            "keer_gelekt": keer_gelekt, "sterkte": sterkte(w)["label"] if w else "leeg",
            "leeftijd_dagen": leeftijd, "totp": bool(login.get("totp")),
            "site_lekken": site_lekken, "hergebruik_groep": None,
        })

    # hergebruik-groepen nummeren (zonder hash naar de browser)
    groep_nr = {}
    for i, (h, ids) in enumerate(sorted((h, ids) for h, ids in per_hash.items() if len(ids) > 1)):
        for _id in ids:
            groep_nr[_id] = i + 1
    dubbel = {i for ids in per_login.values() if len(ids) > 1 for i in ids}
    for r in rijen:
        r["hergebruik_groep"] = groep_nr.get(r["id"])
        if r["id"] in dubbel:
            r["vlaggen"].append("dubbel_item")

    gewicht = {"gelekt": 100, "site_gelekt": 60, "hergebruikt": 40, "zwak": 30, "geen_wachtwoord": 20,
               "dubbel_item": 10, "oud": 5, "geen_mail_activiteit": 1}
    for r in rijen:
        r["prioriteit"] = sum(gewicht.get(v, 0) for v in r["vlaggen"])
    rijen.sort(key=lambda r: (-r["prioriteit"], (r["naam"] or "").lower()))

    tel = defaultdict(int)
    for r in rijen:
        for v in r["vlaggen"]:
            tel[v] += 1
    return {"items": rijen, "tellingen": dict(tel), "totaal": len(rijen), "fouten": fouten,
            "kluis_domeinen": sorted({d for r in rijen for d in r["domeinen"]})}


def wijzig_url(domein_of_uri: str) -> str:
    """Standaard-wijzigpagina (RFC 8615 well-known). Browsers/sites sturen door als ze het ondersteunen."""
    d = domein_uit_url(domein_of_uri) or domein_of_uri
    return f"https://{d}/.well-known/change-password"
