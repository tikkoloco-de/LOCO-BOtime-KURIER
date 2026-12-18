"""Ausfuehrliche Texte direkt von den Artikelseiten.

Die RSS-Feeds liefern oft nur 1-2 Saetze (Tagesschau rund 230 Zeichen, NDR rund 120).
Fuer ausfuehrliche Meldungen holt dieses Modul den echten Artikeltext nach:
  - NDR: Absaetze aus <p>, og:image als Bild
  - Tagesschau: ebenso

Kein Konto, kein Schluessel. Faellt eine Seite aus, bleibt der Auszug aus dem Feed
stehen - es wird nichts erfunden und nichts zusammengesetzt.
"""
import re

import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}
TIMEOUT = 20

# Zeilen, die auf jeder NDR-Seite stehen und nichts mit dem Artikel zu tun haben
NEBEN = (
    "Suchbegriff", "NDR RADIO & TV", "Feuerwehr-FAQ", "Zur Startseite", "Mehr Informationen",
    "Dieses Thema im Programm", "Weitere Informationen", "© NDR", "Stand:", "Bildrechte",
    "Nachrichten Niedersachsen", "Schleswig-Holstein", "Mecklenburg-Vorpommern",
    "Ratgeber", "Kontakt", "Datenschutz", "Impressum",
)


def _text(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    s = (s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
          .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
          .replace("&auml;", "ä").replace("&ouml;", "ö").replace("&uuml;", "ü")
          .replace("&Auml;", "Ä").replace("&Ouml;", "Ö").replace("&Uuml;", "Ü")
          .replace("&szlig;", "ß"))
    return " ".join(s.split())


def _brauchbar(absatz):
    if len(absatz) < 60:
        return False
    if any(n in absatz for n in NEBEN):
        return False
    # Navigationsreste: viele Worte ohne Satzzeichen
    if absatz.count(" ") > 12 and absatz.count(".") == 0 and absatz.count(",") == 0:
        return False
    return True


def artikel_holen(url, max_zeichen=4000):
    """Gibt (absaetze, bild) zurueck. Beides leer, wenn die Seite nicht lesbar ist."""
    if not url or not url.startswith("http"):
        return [], ""
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
    except Exception as ex:
        print("Artikel nicht ladbar:", type(ex).__name__, url[:60])
        return [], ""

    html = r.text
    bild = ""
    m = re.search(r'property="og:image"\s+content="([^"]+)"', html)
    if m:
        bild = m.group(1)

    # Tagesschau markiert die echten Absaetze mit class="textabsatz" - die zuerst nehmen
    roh = re.findall(r'<p[^>]*class="textabsatz[^"]*"[^>]*>(.*?)</p>', html, re.S)
    if not roh:
        roh = re.findall(r"<p[^>]*>(.*?)</p>", html, re.S)
    absaetze = []
    gesamt = 0
    for p in roh:
        x = _text(p)
        if not _brauchbar(x):
            continue
        if x in absaetze:
            continue
        absaetze.append(x)
        gesamt += len(x)
        if gesamt >= max_zeichen:
            break
    return absaetze, bild


def texte_ergaenzen(meldungen, hoechstens=6):
    """Fuellt 'text' und 'bild' in einer Liste von Meldungen aus den Artikelseiten.

    meldungen: [{"titel":..., "text":..., "link":..., "bild":...}, ...]
    Kurze Texte (unter 400 Zeichen) werden ersetzt, wenn die Seite mehr hergibt.
    """
    geholt = 0
    for m in meldungen:
        if geholt >= hoechstens:
            break
        if len((m.get("text") or "")) >= 400:
            continue
        link = m.get("link") or ""
        if not link:
            continue
        absaetze, bild = artikel_holen(link)
        if not absaetze:
            continue
        neuer_text = "\n\n".join(absaetze)
        if len(neuer_text) > len(m.get("text") or ""):
            m["text"] = neuer_text
        if bild and not m.get("bild"):
            m["bild"] = bild
        geholt += 1
    if geholt:
        print(f"Artikeltexte nachgeladen: {geholt}")
    return meldungen
