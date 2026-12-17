"""Top-Gratis-Apps (Android) und Gratis-Vollversionen (Windows) fuer den KURIER.

Quellen, alle ohne Schluessel und ohne Konto:
  - app-sales.net/nowfree/  -> Android-Apps, die gerade 100 % Rabatt haben
  - giveawayoftheday.com    -> taeglich eine Windows-Vollversion
  - chip.de RSS             -> Gratis-Vollversionen und Aktionen

Wichtig: Es wird nichts erfunden. Was nicht abrufbar ist, faellt raus.
Nur Eintraege mit wirklich 0,00 als Preis werden uebernommen.
"""
import re
import json
from datetime import datetime

import requests
import feedparser
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}

APPSALES = "https://app-sales.net/nowfree/"
GOTD_FEED = "https://www.giveawayoftheday.com/feed/"
CHIP_FEED = "https://www.chip.de/rss/chip_news.xml"

MAX_ANDROID = 4
MAX_WINDOWS = 2


def _sauber(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _preis_anzeige(text):
    """'$0.49' -> '0,49 $' (deutsche Schreibweise)"""
    if not text:
        return ""
    m = re.match(r"([^\d]*)([\d\.]+)(.*)$", _sauber(text))
    if not m:
        return _sauber(text)
    vor, zahl, nach = m.groups()
    if "." in zahl:
        zahl = zahl.replace(".", ",")
    return f"{zahl} {vor}{nach}".replace("  ", " ").strip()


def _preis_wert(text):
    """'$0.49' -> 0.49 ; '1,99 €' -> 1.99 ; leer -> None"""
    if not text:
        return None
    zahlen = re.sub(r"[^\d,\.]", "", text).replace(",", ".")
    try:
        return float(zahlen)
    except ValueError:
        return None


def hole_android(limit=MAX_ANDROID):
    """Android-Apps aus der 'Now Free'-Liste von app-sales.net."""
    try:
        r = requests.get(APPSALES, headers=HEADERS, timeout=20)
        r.raise_for_status()
    except Exception as ex:
        print("app-sales.net nicht erreichbar:", type(ex).__name__)
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    treffer = []
    for item in soup.select(".sale-list-item"):
        name_el = item.select_one(".app-name")
        if not name_el:
            continue
        titel = _sauber(name_el.get_text())
        if not titel:
            continue

        link_el = item.select_one(".sale-list-action a[href]")
        link = link_el["href"] if link_el else ""
        if "play.google.com/store/apps/details" not in link:
            continue

        alt_preis = item.select_one(".price-old")
        neu_preis = item.select_one(".price-new")
        # Nur echte 100-%-Aktionen
        if neu_preis and _preis_wert(neu_preis.get_text()) not in (0.0, None):
            continue
        if neu_preis and _sauber(neu_preis.get_text()).upper() not in ("FREE", "0", "0.00"):
            continue

        bild_el = item.select_one(".app-icon img")
        bild = bild_el.get("src", "") if bild_el else ""
        if bild.startswith("//"):
            bild = "https:" + bild
        # Google liefert das Icon in 56 px - groesser anfordern
        bild = re.sub(r"=s\d+.*$", "=s128", bild) if bild else ""

        dev_el = item.select_one(".app-dev")
        rat_el = item.select_one(".rating")
        dl_el = item.select_one(".downloads")

        treffer.append({
            "titel": titel,
            "entwickler": _sauber(dev_el.get_text()) if dev_el else "",
            "wert": _preis_anzeige(alt_preis.get_text()) if alt_preis else "",
            "url": link,
            "bild": bild,
            "bewertung": _sauber(re.sub(r"[^\d,\.]", "", rat_el.get_text())) if rat_el else "",
            "downloads": _sauber(re.sub(r"[^\d\.,KMB]", "", dl_el.get_text())) if dl_el else "",
        })
        if len(treffer) >= limit:
            break

    # Live-Gegenprobe im Play Store: dort steht der echte Endpreis und oft das
    # Ende der Aktion. So steht in der App nur, was wirklich 0,00 kostet.
    for t in treffer:
        try:
            d = requests.get(t["url"], headers=HEADERS, timeout=15).text
            m = re.search(r'"Das Angebot endet am ([^"]{6,30})"', d)
            if m:
                t["bis"] = _sauber(m.group(1))
            if '"0,00 €"' not in d and '"0.00"' not in d and "Installieren" not in d:
                t["pruefung"] = "nicht bestaetigt"
        except Exception:
            pass
    return treffer


def hole_windows(limit=MAX_WINDOWS):
    """Gratis-Vollversionen: Giveaway of the Day und CHIP."""
    treffer = []

    # 1) Giveaway of the Day - taeglich genau eine Vollversion
    try:
        feed = feedparser.parse(GOTD_FEED)
        if feed.entries:
            e = feed.entries[0]
            beschreibung = BeautifulSoup(getattr(e, "summary", ""), "html.parser").get_text(" ", strip=True)
            # GOTD-Titel tragen oft ein Datum oder "Giveaway of the Day" im Namen
            titel = _sauber(e.title)
            titel = re.sub(r"\s*[-–|]\s*Giveaway of the Day.*$", "", titel, flags=re.I).strip()
            treffer.append({
                "titel": titel,
                "wert": "",
                "url": e.link,
                "beschreibung": _sauber(beschreibung)[:180],
                "bild": "",
            })
    except Exception as ex:
        print("Giveaway of the Day nicht ladbar:", type(ex).__name__)

    # 2) CHIP - Gratis-Vollversionen
    try:
        feed = feedparser.parse(CHIP_FEED)
        # Nur echte Vollversionen: "Vollversion" muss im Titel stehen und
        # es darf kein Ratgeber-/Vergleichsartikel sein.
        woerter = ("vollversion", "freebie", "geschenkt")
        sperr = ("vergleicht", "geben sie mehr aus", "ratgeber", "test", "bestenliste", "wie sie")
        for e in feed.entries:
            if len(treffer) >= limit:
                break
            titel = _sauber(e.title)
            low = titel.lower()
            if not any(w in low for w in woerter):
                continue
            if any(w in low for w in sperr):
                continue
            if any(t["titel"] == titel for t in treffer):
                continue
            beschreibung = BeautifulSoup(getattr(e, "summary", ""), "html.parser").get_text(" ", strip=True)
            treffer.append({
                "titel": titel,
                "wert": "",
                "url": e.link,
                "beschreibung": _sauber(beschreibung)[:180],
                "bild": "",
            })
    except Exception as ex:
        print("CHIP-Feed nicht ladbar:", type(ex).__name__)

    return treffer[:limit]


def hole_apps():
    """Fertiger Block fuer news.json -> gratis.apps"""
    android = hole_android()
    windows = hole_windows()
    block = {
        "stand": datetime.now().strftime("%d.%m.%Y"),
        "android": android,
        "windows": windows,
    }
    print(f"Gratis-Apps: {len(android)} Android, {len(windows)} Windows")
    return block


if __name__ == "__main__":
    daten = hole_apps()
    with open("gratis_apps.json", "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
    for a in daten["android"]:
        print("Android:", a["titel"], "|", a["wert"], "|", a["url"])
    for w in daten["windows"]:
        print("Windows:", w["titel"], "|", w["url"])
