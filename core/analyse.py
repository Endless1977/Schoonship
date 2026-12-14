"""Analyse: bouwt uit mailheaders een overzicht van alle sites/bedrijven
waar je mailadressen bekend zijn, en bepaalt per site wat je kunt doen.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from urllib.parse import urlparse

try:  # beter domein-herkennen als tldextract er is (offline lijst, geen internet)
    import tldextract
    _TLD = tldextract.TLDExtract(suffix_list_urls=())
except Exception:  # pragma: no cover
    _TLD = None

_TWEEDELIG = {"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.nz", "co.za", "com.br",
              "co.jp", "com.tr", "com.mx", "co.in", "com.cn", "com.sg", "com.hk"}

TREFWOORDEN = {
    "registratie": [
        "welkom", "welcome", "bevestig je", "bevestig uw", "confirm your", "verify your",
        "verifieer", "activeer", "activate your", "account aangemaakt", "account created",
        "thanks for signing up", "thank you for signing up", "bedankt voor je aanmelding",
        "bedankt voor uw registratie", "registratie", "registration", "je account",
        "your account is ready", "willkommen", "konto erstellt", "aanmelding voltooid",
    ],
    "beveiliging": [
        "wachtwoord", "password", "inlogpoging", "nieuwe aanmelding", "new sign-in",
        "new login", "security alert", "beveiligings", "verificatiecode", "verification code",
        "tweestaps", "two-factor", "2fa", "inloggen op", "sign in attempt", "datalek", "data breach",
    ],
    "bestelling": [
        "bestelling", "order", "factuur", "invoice", "receipt", "betaling", "payment",
        "verzonden", "shipped", "track", "bezorg", "levering", "bon", "aankoop",
    ],
}

_BULK_DOMEINEN = {  # verzendplatforms: de echte afzender zit dan in de display-naam/List-Id
    "mailchimp.com", "mcsv.net", "sendgrid.net", "amazonses.com", "mailgun.org",
    "sparkpostmail.com", "rsgsv.net", "mcdlv.net", "exacttarget.com", "list-manage.com",
}


def hoofddomein(host: str) -> str:
    host = (host or "").lower().strip().strip(".").split(":")[0]
    if not host:
        return ""
    if _TLD:
        e = _TLD(host)
        if e.domain and e.suffix:
            return f"{e.domain}.{e.suffix}"
    delen = host.split(".")
    if len(delen) >= 3 and ".".join(delen[-2:]) in _TWEEDELIG:
        return ".".join(delen[-3:])
    return ".".join(delen[-2:])


def _eerste(h: dict, naam: str) -> str:
    w = h.get(naam)
    return w[0] if w else ""


def _datum(h: dict):
    try:
        d = parsedate_to_datetime(_eerste(h, "Date"))
        return d.isoformat()[:10] if d else None
    except Exception:
        return None


def _ontvangers(h: dict) -> set[str]:
    adressen = set()
    for naam in ("Delivered-To", "To"):
        for _, a in getaddresses(h.get(naam, [])):
            if "@" in a:
                adressen.add(a.lower())
    return adressen


def uitschrijf_opties(h: dict) -> dict:
    """RFC 2369 List-Unsubscribe + RFC 8058 one-click."""
    ruw = " ".join(h.get("List-Unsubscribe", []))
    links = re.findall(r"<([^>]+)>", ruw)
    https = [l.strip() for l in links if l.strip().lower().startswith("https://")]
    mailto = [l.strip() for l in links if l.strip().lower().startswith("mailto:")]
    one_click = bool(https) and "one-click" in " ".join(h.get("List-Unsubscribe-Post", [])).lower()
    return {"https": https[0] if https else None, "mailto": mailto[0] if mailto else None,
            "one_click": one_click}


def echtheid(h: dict, afzender_domein: str) -> str:
    """'betrouwbaar' als DMARC slaagt, of DKIM slaagt voor hetzelfde domein.
    Dit lezen we uit Authentication-Results die jouw mailserver toevoegde."""
    ar = " ".join(h.get("Authentication-Results", [])).lower()
    if not ar:
        return "onbekend"
    if "dmarc=pass" in ar:
        return "betrouwbaar"
    for d in re.findall(r"dkim=pass[^;]*?header\.(?:d|i)=@?([a-z0-9.\-]+)", ar):
        if hoofddomein(d) == afzender_domein:
            return "betrouwbaar"
    if "dmarc=fail" in ar or "spf=fail" in ar or "dkim=fail" in ar:
        return "verdacht"
    return "onzeker"


def classificeer(h: dict) -> set[str]:
    onderwerp = _eerste(h, "Subject").lower()
    soorten = {s for s, woorden in TREFWOORDEN.items() if any(w in onderwerp for w in woorden)}
    if h.get("List-Unsubscribe") or h.get("List-Id") or _eerste(h, "Precedence").lower() in ("bulk", "list"):
        soorten.add("nieuwsbrief")
    return soorten


def bouw_overzicht(berichten, eigen_adressen: set[str] | None = None) -> dict:
    """Groepeert alle berichten per hoofddomein van de afzender."""
    eigen_adressen = {a.lower() for a in (eigen_adressen or set())}
    sites: dict[str, dict] = {}
    namen: dict[str, Counter] = defaultdict(Counter)
    totaal = 0
    eigen_overgeslagen = 0
    ontvangers_gezien: Counter = Counter()

    for b in berichten:
        h = b["headers"]
        naam, adres = parseaddr(_eerste(h, "From"))
        adres = adres.lower()
        if "@" not in adres:
            continue
        dom = hoofddomein(adres.split("@", 1)[1])
        if dom in _BULK_DOMEINEN and h.get("List-Id"):
            lid = re.search(r"<([^>]+)>", _eerste(h, "List-Id"))
            if lid:
                dom = hoofddomein(lid.group(1)) or dom
        ontvangers = _ontvangers(h)
        if adres in eigen_adressen:
            eigen_overgeslagen += 1
            continue  # eigen verstuurde mail
        totaal += 1
        ontvangers_gezien.update(ontvangers)

        s = sites.setdefault(dom, {
            "domein": dom, "aantal": 0, "eerste": None, "laatste": None,
            "soorten": Counter(), "echtheid": Counter(), "spam": 0, "adressen": set(),
            "jouw_adressen": set(), "uitschrijven": None, "uitschrijf_datum": None,
            "voorbeelden": [],
        })
        s["aantal"] += 1
        namen[dom][naam or adres.split("@")[0]] += 1
        s["adressen"].add(adres)
        s["jouw_adressen"].update(ontvangers & eigen_adressen if eigen_adressen else ontvangers)
        d = _datum(h)
        if d:
            s["eerste"] = min(filter(None, [s["eerste"], d]))
            s["laatste"] = max(filter(None, [s["laatste"], d]))
        s["soorten"].update(classificeer(h))
        s["echtheid"][echtheid(h, dom)] += 1
        if b.get("spam"):
            s["spam"] += 1
        u = uitschrijf_opties(h)
        if (u["https"] or u["mailto"]) and (not s["uitschrijf_datum"] or (d and d >= s["uitschrijf_datum"])):
            s["uitschrijven"], s["uitschrijf_datum"] = u, d
        if len(s["voorbeelden"]) < 5:
            s["voorbeelden"].append({"onderwerp": _eerste(h, "Subject")[:140], "datum": d})

    lijst = []
    for dom, s in sites.items():
        e = s["echtheid"]
        if s["spam"] and s["spam"] >= s["aantal"] / 2:
            oordeel = "verdacht"
        elif e["verdacht"] > 0 and e["betrouwbaar"] == 0:
            oordeel = "verdacht"
        elif e["betrouwbaar"] >= max(1, s["aantal"] // 2):
            oordeel = "betrouwbaar"
        elif e["onbekend"] == s["aantal"]:
            oordeel = "onbekend"
        else:
            oordeel = "onzeker"
        soorten = dict(s["soorten"])
        lijst.append({
            "domein": dom,
            "naam": namen[dom].most_common(1)[0][0] if namen[dom] else dom,
            "aantal": s["aantal"], "eerste": s["eerste"], "laatste": s["laatste"],
            "soorten": soorten, "oordeel": oordeel, "spam": s["spam"],
            "afzenders": sorted(s["adressen"])[:10],
            "jouw_adressen": sorted(s["jouw_adressen"])[:10],
            "uitschrijven": s["uitschrijven"],
            "heeft_account": bool(soorten.get("registratie") or soorten.get("beveiliging")
                                  or soorten.get("bestelling")),
            "voorbeelden": s["voorbeelden"],
        })
    lijst.sort(key=lambda x: (-x["aantal"], x["domein"]))
    for item in lijst:
        item["advies"] = advies(item)
    return {"totaal_berichten": totaal, "eigen_overgeslagen": eigen_overgeslagen, "sites": lijst,
            "ontvangers": ontvangers_gezien.most_common(20)}


def advies(site: dict) -> list[str]:
    """Wat raadt Schoonschip aan? (codes, de UI maakt er tekst van)"""
    a = []
    if site["oordeel"] == "verdacht":
        return ["niet_klikken"]  # nooit uitschrijven bij spam: dat bevestigt je adres
    if site.get("uitschrijven") and site["oordeel"] == "betrouwbaar":
        a.append("uitschrijven_een_klik" if site["uitschrijven"]["one_click"] else "uitschrijven_link")
    elif site.get("uitschrijven"):
        a.append("uitschrijven_controleer")
    if site["heeft_account"]:
        a.append("avg_verwijderen")
        a.append("check_kluis")
    return a or ["geen_actie"]


def domein_uit_url(url: str) -> str:
    try:
        host = urlparse(url if "://" in url else "https://" + url).hostname or ""
    except ValueError:
        return ""
    return hoofddomein(host)
