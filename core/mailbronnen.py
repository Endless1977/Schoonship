"""Mailbronnen: leest alleen de HEADERS van je mail, lokaal.

Twee bronnen:
  1. Thunderbird-profiel (aanbevolen op Windows). Thunderbird bewaart je mail
     lokaal (mbox of maildir). Werkt dus ook voor Outlook.com, want Thunderbird
     regelt daar zelf de OAuth2-login. Schoonschip heeft dan geen wachtwoord nodig.
  2. IMAP (voor de Pi / andere aanbieders die nog met wachtwoord inloggen,
     zoals je eigen domein). Altijd read-only (EXAMINE + BODY.PEEK).

Er wordt nooit iets gewist, verplaatst of als gelezen gemarkeerd.
"""
from __future__ import annotations

import imaplib
import json
import os
import re
import sys
from email.parser import BytesHeaderParser
from email.policy import default as default_policy
from pathlib import Path
from typing import Iterator

HEADER_PARSER = BytesHeaderParser(policy=default_policy)
GEWENSTE_HEADERS = (
    "From", "To", "Delivered-To", "Subject", "Date", "List-Unsubscribe",
    "List-Unsubscribe-Post", "List-Id", "Precedence", "Authentication-Results",
    "Message-ID",
)
OVERSLAAN_MAPPEN = {"trash", "prullenbak", "deleted", "verwijderd", "drafts",
                    "concepten", "templates", "sjablonen", "outbox", "postvak uit"}
SPAM_MAPPEN = {"junk", "spam", "ongewenste e-mail", "ongewenst", "bulk"}


def _klein(headers) -> dict:
    """Maak een klein, json-baar dict van de headers die we nodig hebben."""
    uit = {}
    for naam in GEWENSTE_HEADERS:
        try:
            waarden = headers.get_all(naam)
        except Exception:  # kapotte header: overslaan
            waarden = None
        if waarden:
            try:
                uit[naam] = [str(w) for w in waarden]
            except Exception:
                continue
    return uit


# ---------------------------------------------------------------- Thunderbird

def _profielen_uit_ini(basis: Path) -> list[Path]:
    """Lees profiles.ini (ook profielen op een andere schijf/map)."""
    import configparser
    ini = basis / "profiles.ini"
    if not ini.is_file():
        return []
    cp = configparser.ConfigParser()
    try:
        cp.read(ini, encoding="utf-8")
    except Exception:
        return []
    uit = []
    for sectie in cp.sections():
        pad = cp.get(sectie, "Path", fallback="")
        if pad:
            uit.append(basis / pad if cp.get(sectie, "IsRelative", fallback="1") == "1" else Path(pad))
    return uit


def thunderbird_profielen() -> list[Path]:
    """Zoek Thunderbird-profielen op Windows (ook Microsoft Store-versie), Linux en macOS."""
    kandidaten = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        kandidaten.append(Path(appdata) / "Thunderbird" / "Profiles")
        kandidaten += _profielen_uit_ini(Path(appdata) / "Thunderbird")
    lokaal = os.environ.get("LOCALAPPDATA")
    if lokaal and (Path(lokaal) / "Packages").is_dir():
        for pkg in (Path(lokaal) / "Packages").glob("Mozilla.Thunderbird*"):
            store = pkg / "LocalCache" / "Roaming" / "Thunderbird"
            kandidaten.append(store / "Profiles")
            kandidaten += _profielen_uit_ini(store)
    thuis = Path.home()
    kandidaten += [thuis / ".thunderbird", thuis / "snap/thunderbird/common/.thunderbird",
                   thuis / ".var/app/org.mozilla.Thunderbird/.thunderbird",
                   thuis / "Library/Thunderbird/Profiles"]
    def is_profiel(p: Path) -> bool:
        return p.is_dir() and ((p / "ImapMail").is_dir() or (p / "Mail").is_dir())

    profielen = []
    for basis in kandidaten:
        if is_profiel(basis):
            profielen.append(basis)
        elif basis.is_dir():
            profielen += [p for p in basis.iterdir() if is_profiel(p)]
    uniek = []
    for p in profielen:
        if p.resolve() not in [u.resolve() for u in uniek]:
            uniek.append(p)
    return uniek


def _is_mbox(pad: Path) -> bool:
    if not pad.is_file() or pad.suffix.lower() in {".msf", ".dat", ".json", ".sqlite", ".html", ".txt"}:
        return False
    try:
        with pad.open("rb") as f:
            begin = f.read(5)
        return begin == b"From "
    except OSError:
        return False


def _mapnaam(pad: Path, wortel: Path) -> str:
    try:
        rel = pad.relative_to(wortel)
    except ValueError:
        rel = pad
    return "/".join(d.replace(".sbd", "") for d in rel.parts)


def _mbox_headers(pad: Path) -> Iterator[bytes]:
    """Snel door een mbox lopen en per bericht alleen het headerblok teruggeven."""
    blok: list[bytes] = []
    in_header = False
    vorige_leeg = True  # een scheidingsregel volgt altijd op een lege regel (of begin bestand)
    with pad.open("rb") as f:
        for regel in f:
            if regel.startswith(b"From ") and not in_header and vorige_leeg:
                if blok:
                    yield b"".join(blok)
                blok, in_header = [], True
                continue
            vorige_leeg = regel in (b"\n", b"\r\n")
            if in_header:
                if regel in (b"\n", b"\r\n"):
                    in_header = False
                else:
                    blok.append(regel)
        if blok:
            yield b"".join(blok)


def lees_thunderbird(profiel: Path, max_per_map: int = 0) -> Iterator[dict]:
    """Geeft per bericht: {'bron','map','spam','headers'}."""
    for soort in ("ImapMail", "Mail"):
        wortel = profiel / soort
        if not wortel.is_dir():
            continue
        for pad in sorted(wortel.rglob("*")):
            maplaag = pad.name.lower()
            if maplaag in OVERSLAAN_MAPPEN:
                continue
            # Maildir (cur/new)
            if pad.is_dir() and pad.name in ("cur", "new"):
                mapnaam = _mapnaam(pad.parent, wortel)
                spam = pad.parent.name.lower() in SPAM_MAPPEN
                for i, bestand in enumerate(sorted(pad.iterdir())):
                    if max_per_map and i >= max_per_map:
                        break
                    try:
                        data = bestand.read_bytes().split(b"\n\n", 1)[0].split(b"\r\n\r\n", 1)[0]
                        yield {"bron": "thunderbird", "map": mapnaam, "spam": spam,
                               "headers": _klein(HEADER_PARSER.parsebytes(data))}
                    except OSError:
                        continue
                continue
            if not _is_mbox(pad):
                continue
            mapnaam = _mapnaam(pad, wortel)
            spam = maplaag in SPAM_MAPPEN
            for i, data in enumerate(_mbox_headers(pad)):
                if max_per_map and i >= max_per_map:
                    break
                try:
                    yield {"bron": "thunderbird", "map": mapnaam, "spam": spam,
                           "headers": _klein(HEADER_PARSER.parsebytes(data))}
                except Exception:
                    continue


def lees_mbox_bestand(pad: Path) -> Iterator[dict]:
    """Losse mbox (bijv. een export) lezen."""
    for data in _mbox_headers(pad):
        yield {"bron": "mbox", "map": pad.name, "spam": False,
               "headers": _klein(HEADER_PARSER.parsebytes(data))}


# ---------------------------------------------------------------- IMAP

def _imap_mappen(conn: imaplib.IMAP4_SSL) -> list[tuple[str, bool]]:
    typ, data = conn.list()
    mappen = []
    for regel in data or []:
        if not regel:
            continue
        tekst = regel.decode(errors="replace")
        m = re.match(r'\((?P<flags>[^)]*)\) "(?P<sep>[^"]*)" (?P<naam>.+)$', tekst)
        if not m:
            continue
        flags = m.group("flags").lower()
        naam = m.group("naam").strip().strip('"')
        laag = naam.lower().split(m.group("sep") or "/")[-1]
        if "\\noselect" in flags or "\\trash" in flags or "\\drafts" in flags or laag in OVERSLAAN_MAPPEN:
            continue
        spam = "\\junk" in flags or laag in SPAM_MAPPEN
        mappen.append((naam, spam))
    return mappen


def lees_imap(account: dict, staat: dict | None = None) -> Iterator[dict]:
    """Read-only IMAP-scan. `staat` onthoudt de hoogste UID per map (incrementeel)."""
    staat = staat if staat is not None else {}
    wachtwoord = account.get("wachtwoord") or os.environ.get(account.get("wachtwoord_env", ""), "")
    if not wachtwoord:
        raise RuntimeError(f"Geen wachtwoord voor {account.get('gebruiker')} (zet 'wachtwoord_env').")
    conn = imaplib.IMAP4_SSL(account["server"], int(account.get("poort", 993)))
    try:
        conn.login(account["gebruiker"], wachtwoord)
        for mapnaam, spam in _imap_mappen(conn):
            sleutel = f"{account['gebruiker']}|{mapnaam}"
            typ, _ = conn.select(f'"{mapnaam}"', readonly=True)  # = EXAMINE
            if typ != "OK":
                continue
            vanaf = int(staat.get(sleutel, 0)) + 1
            typ, data = conn.uid("SEARCH", None, f"UID {vanaf}:*")
            uids = [int(u) for u in (data[0] or b"").split() if int(u) >= vanaf]
            for i in range(0, len(uids), 300):
                stuk = ",".join(str(u) for u in uids[i:i + 300])
                typ, resp = conn.uid("FETCH", stuk, "(UID BODY.PEEK[HEADER])")
                for deel in resp or []:
                    if isinstance(deel, tuple) and len(deel) == 2:
                        yield {"bron": f"imap:{account['gebruiker']}", "map": mapnaam, "spam": spam,
                               "headers": _klein(HEADER_PARSER.parsebytes(deel[1]))}
            if uids:
                staat[sleutel] = max(uids)
    finally:
        try:
            conn.logout()
        except Exception:
            pass


if __name__ == "__main__":  # klein testje: python -m core.mailbronnen
    for p in thunderbird_profielen():
        print("Profiel:", p)
    if len(sys.argv) > 1:
        for i, m in enumerate(lees_mbox_bestand(Path(sys.argv[1]))):
            print(json.dumps(m, ensure_ascii=False)[:200])
            if i > 3:
                break
