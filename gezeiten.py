"""Gezeiten Norddeich fuer den LOCO BOtime KURIER.

Quelle: https://www.norddeich.de/service/informieren/wetter-gezeiten/gezeiten
        Die Seite nennt das BSH als Quelle der Gezeitendaten.
        Im HTML steht ein JavaScript-Array:
            ndstides.tides = [["01.01.2026, 08:42",1], ...]
        1 = Hochwasser, 0 = Niedrigwasser (an echten Daten geprueft:
        01.01.2026 08:42 HW, 15:27 NW, 21:17 HW -> passt zum Tidenrhythmus).

Kein Konto, kein Schluessel. Faellt die Seite aus, bleibt "gezeiten" leer
und die App zeigt den Link zum BSH-Kalender - es wird nichts geschaetzt.
"""
import re
import datetime as dt

import requests

URL = "https://www.norddeich.de/service/informieren/wetter-gezeiten/gezeiten"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}

# Wie viele Tage im Voraus mitnehmen? 3 reicht fuer den Ticker und haelt news.json klein.
TAGE = 3


def _lesen():
    r = requests.get(URL, headers=HEADERS, timeout=25)
    r.raise_for_status()
    m = re.search(r"ndstides\.tides\s*=\s*(\[\[.*?\]\])", r.text, re.S)
    if not m:
        return []
    roh = m.group(1)
    eintraege = re.findall(r'\["(\d{2}\.\d{2}\.\d{4}), (\d{2}:\d{2})",\s*([01])\]', roh)
    return eintraege


def hole_gezeiten(tage=TAGE):
    """Hoch- und Niedrigwasser fuer heute und die naechsten Tage."""
    try:
        roh = _lesen()
    except Exception as ex:
        print("Gezeiten nicht ladbar:", type(ex).__name__)
        return {}

    if not roh:
        print("Gezeiten: keine Daten in der Seite gefunden")
        return {}

    heute = dt.date.today()
    grenze = heute + dt.timedelta(days=tage - 1)

    tage_map = {}
    for datum, zeit, art in roh:
        try:
            tag = dt.datetime.strptime(datum, "%d.%m.%Y").date()
        except ValueError:
            continue
        if tag < heute or tag > grenze:
            continue
        key = tag.isoformat()
        tage_map.setdefault(key, []).append({
            "zeit": zeit,
            "art": "HW" if art == "1" else "NW",
        })

    for tag in tage_map:
        tage_map[tag].sort(key=lambda x: x["zeit"])

    if not tage_map:
        print("Gezeiten: kein Eintrag fuer den gewuenschten Zeitraum")
        return {}

    print(f"Gezeiten: {len(tage_map)} Tage geladen "
          f"({sum(len(v) for v in tage_map.values())} Zeiten)")
    return {
        "ort": "Norddeich (Westerriede)",
        "quelle": "norddeich.de, Daten vom BSH",
        "link": "https://gezeiten.bsh.de/norddeich_westerriede",
        "tage": tage_map,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(hole_gezeiten(), ensure_ascii=False, indent=1))
