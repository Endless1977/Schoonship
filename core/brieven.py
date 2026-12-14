"""Brieven en concepten: AVG-verzoeken en Word -> opgemaakte mail.

Alles wordt een .eml-concept dat je in Thunderbird opent
(Bestand > Openen > Opgeslagen bericht, daarna 'Bewerken als nieuw bericht').
Schoonschip verstuurt zelf nooit iets.
"""
from __future__ import annotations

import base64
import re
import uuid
from datetime import date
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import quote

AVG_SJABLONEN = {
    "verwijderen": {
        "onderwerp": "Verzoek tot verwijdering persoonsgegevens (art. 17 AVG) - {email}",
        "nl": """Geachte heer/mevrouw,

Hierbij verzoek ik u op grond van artikel 17 van de Algemene Verordening Gegevensbescherming (AVG) om alle persoonsgegevens die u van mij verwerkt te verwijderen, en mijn account (indien aanwezig) op te heffen.

Mijn gegevens bij u:
- E-mailadres: {email}
- Naam: {naam}
{extra}
Daarnaast trek ik hierbij iedere eerder gegeven toestemming in (art. 7 lid 3 AVG) en maak ik bezwaar tegen het gebruik van mijn gegevens voor direct marketing (art. 21 lid 2 AVG).

Ik verzoek u mij binnen één maand na ontvangst (art. 12 lid 3 AVG) schriftelijk te bevestigen dat mijn gegevens zijn verwijderd. Als u gegevens wettelijk moet bewaren, verzoek ik u mij te laten weten welke gegevens dat zijn, op welke grond en hoe lang.

Als u niet of niet tijdig reageert, kan ik een klacht indienen bij de Autoriteit Persoonsgegevens.

Met vriendelijke groet,

{naam}
{datum}
""",
    },
    "inzage": {
        "onderwerp": "Verzoek om inzage persoonsgegevens (art. 15 AVG) - {email}",
        "nl": """Geachte heer/mevrouw,

Hierbij verzoek ik u op grond van artikel 15 van de Algemene Verordening Gegevensbescherming (AVG) om inzage in de persoonsgegevens die u van mij verwerkt.

Mijn gegevens bij u:
- E-mailadres: {email}
- Naam: {naam}
{extra}
Ik ontvang graag:
- een kopie van alle persoonsgegevens die u van mij verwerkt;
- de doeleinden van de verwerking;
- aan wie u mijn gegevens heeft verstrekt;
- hoe lang u mijn gegevens bewaart;
- waar u mijn gegevens vandaan heeft, als u ze niet van mij zelf heeft gekregen.

Ik verzoek u binnen één maand na ontvangst te reageren (art. 12 lid 3 AVG).

Met vriendelijke groet,

{naam}
{datum}
""",
    },
}

AVG_ENGELS = {
    "verwijderen": ("Request for erasure of personal data (Art. 17 GDPR) - {email}",
                    """Dear Sir/Madam,

Under Article 17 of the General Data Protection Regulation (GDPR) I request that you erase all personal data you hold about me and close my account (if any).

My details:
- Email address: {email}
- Name: {naam}
{extra}
I also withdraw any consent previously given (Art. 7(3) GDPR) and object to the use of my data for direct marketing (Art. 21(2) GDPR).

Please confirm the erasure in writing within one month of receipt (Art. 12(3) GDPR). If you are legally required to retain any data, please tell me which data, on what legal basis and for how long.

Kind regards,

{naam}
{datum}
"""),
    "inzage": ("Subject access request (Art. 15 GDPR) - {email}",
               """Dear Sir/Madam,

Under Article 15 of the General Data Protection Regulation (GDPR) I request access to the personal data you process about me, including a copy of the data, the purposes, the recipients, the retention period and the source of the data.

My details:
- Email address: {email}
- Name: {naam}
{extra}
Please respond within one month of receipt (Art. 12(3) GDPR).

Kind regards,

{naam}
{datum}
"""),
}


def avg_brief(soort: str, email: str, naam: str, taal: str = "nl", extra: str = "") -> dict:
    soort = soort if soort in AVG_SJABLONEN else "verwijderen"
    extra_regel = f"- Overig: {extra}\n" if extra.strip() else ""
    vars_ = {"email": email, "naam": naam or "", "extra": extra_regel, "datum": date.today().strftime("%d-%m-%Y")}
    if taal == "en":
        onderwerp, tekst = AVG_ENGELS[soort]
    else:
        onderwerp, tekst = AVG_SJABLONEN[soort]["onderwerp"], AVG_SJABLONEN[soort]["nl"]
    return {"onderwerp": onderwerp.format(**vars_), "tekst": tekst.format(**vars_)}


def mailto_link(aan: str, onderwerp: str, tekst: str) -> str:
    return f"mailto:{quote(aan or '')}?subject={quote(onderwerp)}&body={quote(tekst)}"


def eml_concept(aan: str, van: str, onderwerp: str, tekst: str | None = None, html: str | None = None,
                bijlagen: list[tuple[str, bytes, str]] | None = None) -> bytes:
    """Bouwt een .eml-concept. HTML-afbeeldingen als data-URI worden inline (cid) bijlagen."""
    msg = EmailMessage()
    if aan:
        msg["To"] = aan
    if van:
        msg["From"] = van
    msg["Subject"] = onderwerp
    msg["Date"] = formatdate(localtime=True)
    msg["X-Unsent"] = "1"
    msg["Message-ID"] = make_msgid(domain="schoonschip.local")

    if html:
        afbeeldingen = []

        def vervang(m):
            mime, data = m.group(1), m.group(2)
            cid = f"img{len(afbeeldingen) + 1}.{uuid.uuid4().hex[:8]}@schoonschip"
            afbeeldingen.append((cid, mime, base64.b64decode(data)))
            return f'src="cid:{cid}"'

        html = re.sub(r'src="data:(image/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)"', vervang, html)
        platte = tekst or re.sub(r"<[^>]+>", "", re.sub(r"<(br|/p|/h\d|/li)[^>]*>", "\n", html))
        msg.set_content(platte)
        volledig = ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head>"
                    "<body style=\"font-family:Calibri,Arial,sans-serif;font-size:11pt\">" + html + "</body></html>")
        msg.add_alternative(volledig, subtype="html")
        html_deel = msg.get_payload()[1]
        for cid, mime, data in afbeeldingen:
            hoofd, sub = mime.split("/", 1)
            html_deel.add_related(data, maintype=hoofd, subtype=sub, cid=f"<{cid}>")
    else:
        msg.set_content(tekst or "")

    for naam, data, mime in bijlagen or []:
        hoofd, _, sub = (mime or "application/octet-stream").partition("/")
        msg.add_attachment(data, maintype=hoofd, subtype=sub or "octet-stream", filename=naam)
    return bytes(msg)


def word_naar_html(docx_bytes: bytes) -> dict:
    """Word (.docx) -> nette HTML met opmaak (koppen, vet, lijsten, tabellen, afbeeldingen)."""
    import io
    import mammoth
    stijlen = "\n".join([
        "p[style-name='Title'] => h1:fresh",
        "p[style-name='Titel'] => h1:fresh",
        "p[style-name='Kop 1'] => h1:fresh",
        "p[style-name='Kop 2'] => h2:fresh",
        "p[style-name='Kop 3'] => h3:fresh",
        "u => u",
    ])
    r = mammoth.convert_to_html(io.BytesIO(docx_bytes), style_map=stijlen)
    html = r.value
    # tabellen zichtbaar maken in mailprogramma's
    html = html.replace("<table>", '<table border="1" cellpadding="4" cellspacing="0" style="border-collapse:collapse">')
    return {"html": html, "meldingen": [str(m.message) for m in r.messages][:20]}
