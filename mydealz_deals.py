"""mydealz Top-Angebote fuer den LOCO BOtime KURIER.

Quellen, beide kostenlos und ohne Konto:
  1. https://www.mydealz.de/rss          -> 30 aktuelle Deals (RSS, kein Bot-Schutz)
  2. https://www.mydealz.de/deals        -> Temperatur je Deal im eingebetteten
                                            data-vue3-Attribut ("temperature":105.47)

Wichtig, was der RSS-Feed NICHT liefert:
  - keine Kategorie-Feeds (/rss/heiss, /rss/beliebt ... gibt es nicht, alle 404)
  - keine Temperatur im Feed selbst
  Die Temperatur holt das Modul aus der Deals-Uebersicht und ordnet sie ueber die
  Thread-ID zu. Ist sie nicht da, steht sie als leer da - es wird nichts geschaetzt.

Gibt es keine Daten, gibt es eine leere Liste. Keine erfundenen Deals.
"""
import re
import json
import time

import requests
import feedparser
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}

RSS = "https://www.mydealz.de/rss"
LISTE = "https://www.mydealz.de/deals"

# Filter-Schlagwoerter (bewusst konservativ, damit nichts falsch einsortiert wird)
# "gratis" nur, wenn es wirklich gratis ist. Rabatte wie "20% Rabatt" gehoeren nicht dazu.
GRATIS_WOERTER = ("gratis", "kostenlos", "freebie", "geschenkt", "for free")
# Diese Woerter deuten auf einen Preis hin, dann ist es nicht gratis
PREIS_WOERTER = re.compile(r"\d+[.,]\d{2}\s*€|\d+\s*€|rabatt|%", re.I)
TECH_WOERTER = ("ssd", "nvme", "laptop", "notebook", "handy", "smartphone", "tv", "monitor",
                "gaming", "ps5", "playstation", "xbox", "nintendo", "switch", "pc", "usb",
                "kopfhörer", "headset", "maus", "tastatur", "grafikkarte", "gpu", "cpu",
                "router", "tablet", "app", "software", "steam", "akku", "powerbank")


def _sauber(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _thread_id(url):
    """mydealz-Deal-URLs enden auf ...-2897490 -> 2897490"""
    m = re.search(r"-(\d{5,})(?:\?|$)", url or "")
    return m.group(1) if m else ""


def temperaturen_holen():
    """Temperatur je Thread-ID aus der Deals-Uebersicht."""
    werte = {}
    try:
        r = requests.get(LISTE, headers=HEADERS, timeout=25)
        r.raise_for_status()
    except Exception as ex:
        print("mydealz Temperatur nicht ladbar:", type(ex).__name__)
        return werte

    # Die Deals stehen als JSON im Attribut data-vue3
    for m in re.finditer(r"data-vue3='(.*?)'\s*>", r.text, re.S):
        roh = m.group(1)
        try:
            daten = json.loads(roh.replace("&quot;", '"').replace("&amp;", "&"))
        except Exception:
            continue
        thread = (daten.get("props") or {}).get("thread") or {}
        tid = str(thread.get("threadId") or "")
        temp = thread.get("temperature")
        if tid and isinstance(temp, (int, float)):
            werte[tid] = round(float(temp))
    print(f"mydealz: Temperaturen fuer {len(werte)} Deals gelesen")
    return werte


def _filter_tag(titel, beschreibung, preis=""):
    blob = (titel + " " + beschreibung).lower()
    ist_gratis = (
        any(w in blob for w in GRATIS_WOERTER)
        and not PREIS_WOERTER.search(titel)
        and (not preis or preis.lower() in ("gratis", "kostenlos", "0,00", "0,00 €"))
    )
    if ist_gratis:
        return "gratis"
    if any(w in blob for w in TECH_WOERTER):
        return "tech"
    return "shopping"


def _preis(entry, titel):
    """Preis aus dem Feed-Feld pepper:merchant, sonst aus dem Titel."""
    haendler = entry.get("pepper_merchant") or {}
    preis = _sauber(haendler.get("price", "")) if isinstance(haendler, dict) else ""
    if preis:
        return preis, _sauber(haendler.get("name", ""))
    m = re.search(r"(\d+[.,]\d{2}\s*€|\bKostenlos\b|\bGratis\b|\b0,00\b)", titel, re.I)
    return (m.group(1) if m else ""), ""


def _bild(entry):
    for k in ("media_thumbnail", "media_content"):
        liste = entry.get(k) or []
        if liste and isinstance(liste, list):
            u = liste[0].get("url", "")
            if u:
                # 150x150 -> groesser anfordern
                return re.sub(r"/re/\d+x\d+/", "/re/300x200/", u)
    return ""


def hole_mydealz(limit=10):
    """Top-Angebote nach Temperatur sortiert."""
    try:
        r = requests.get(RSS, headers=HEADERS, timeout=25)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
    except Exception as ex:
        print("mydealz RSS nicht ladbar:", type(ex).__name__)
        return []

    if not feed.entries:
        print("mydealz RSS lieferte keine Eintraege")
        return []

    temps = temperaturen_holen()

    deals = []
    for e in feed.entries:
        link = (e.get("link") or "").split("?")[0]
        if not link:
            continue
        titel = _sauber(e.get("title", ""))
        beschreibung = _sauber(BeautifulSoup(e.get("summary", ""), "html.parser").get_text(" ", strip=True))
        preis, haendler = _preis(e, titel)
        tid = _thread_id(e.get("link") or "")
        temp = temps.get(tid)

        deals.append({
            "titel": titel,
            "preis": preis,
            "haendler": haendler,
            "temp": temp if temp is not None else None,
            "filter": _filter_tag(titel, beschreibung, preis),
            "beschreibung": beschreibung[:200],
            "bild": _bild(e),
            "url": link,
            "datum": e.get("published", ""),
        })

    # Nach Temperatur sortieren; Deals ohne Temperatur nach hinten
    deals.sort(key=lambda d: (d["temp"] is not None, d["temp"] or 0), reverse=True)

    top = deals[:limit]
    for i, d in enumerate(top, start=1):
        d["rang"] = i
    mit_temp = sum(1 for d in top if d["temp"] is not None)
    print(f"mydealz: {len(top)} Deals, davon {mit_temp} mit Temperatur")
    return top


if __name__ == "__main__":
    daten = hole_mydealz()
    for d in daten:
        temp = f"{d['temp']}°" if d["temp"] is not None else "—"
        print(f"#{d['rang']} [{temp}] {d['preis']:>10} | {d['filter']:8} | {d['titel'][:60]}")
    with open("mydealz.json", "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
