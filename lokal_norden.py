"""Lokalmeldungen fuer Norden und Norddeich - direkt aus dem NDR.

Der NDR-Regionalfeed (Oldenburg/Ostfriesland) deckt die ganze Region ab; Meldungen aus
Norden oder Norddeich stehen dort nur zufaellig. Deshalb dieser Weg:

1. Sitemap des NDR (nur Niedersachsen) lesen -> alle Artikel-Adressen
2. Adressen mit Ortsbezug (norden, norddeich, norderney, juist) einsammeln
3. Von den neuesten Artikeln Bild, Datum und die ersten Absaetze holen

Liefert eine Liste:
  [{"ort", "titel", "text", "link", "bild", "quelle", "datum"}]

Faellt etwas aus, bleibt die Liste leer - der Kurier laeuft weiter.
"""

import re
from datetime import datetime

import requests
from zoneinfo import ZoneInfo

SITEMAP = "https://www.ndr.de/sitemap/sitemap-ndr-niedersachsen-100~sitemap_p-{i}.xml"
SEITEN = 7          # 0..6 deckt die juengsten Meldungen ab
MAX_ARTIKEL = 4

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    "Accept-Language": "de-DE,de;q=0.9",
}
TIMEOUT = 20

# Ortsbezug im Link: Norden, Norddeich, Norderney, Juist, Hafen
ORT_MUSTER = [
    ("Norddeich", r"norddeich"),
    ("Norden", r"[/-]norden[-,\d]"),
    ("Norderney", r"norderney"),
    ("Juist", r"[/-]juist[-,\d]"),
]


def _sauber(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    ersatz = {"&amp;": "&", "&nbsp;": " ", "&quot;": '"', "&#39;": "'", "&lt;": "<",
              "&gt;": ">", "&auml;": "ä", "&ouml;": "ö", "&uuml;": "ü",
              "&Auml;": "Ä", "&Ouml;": "Ö", "&Uuml;": "Ü", "&szlig;": "ß"}
    for a, b in ersatz.items():
        text = text.replace(a, b)
    return " ".join(text.split())


def _ort(url, titel=""):
    for name, muster in ORT_MUSTER:
        if re.search(muster, url, re.I) or re.search(muster, titel, re.I):
            return name
    return ""


def _links():
    """Alle Artikel-Adressen aus der NDR-Sitemap (Niedersachsen)."""
    gefunden = {}
    for i in range(SEITEN):
        try:
            r = requests.get(SITEMAP.format(i=i), timeout=TIMEOUT, headers=HEADERS)
            if r.status_code != 200:
                continue
            for block in re.findall(r"<url>(.*?)</url>", r.text, re.S):
                loc = re.search(r"<loc>([^<]+)</loc>", block)
                mod = re.search(r"<lastmod>([^<]+)</lastmod>", block)
                if loc:
                    gefunden[loc.group(1)] = mod.group(1) if mod else ""
        except Exception as ex:
            print(f"Norden/Norddeich: Sitemap {i} nicht ladbar ({type(ex).__name__})")
    return gefunden


def _artikel(url):
    """Bild, Titel und Text eines NDR-Artikels."""
    try:
        r = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        html = r.content.decode("utf-8", "replace")
    except Exception:
        return None
    titel = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    titel = _sauber(titel.group(1)) if titel else ""
    bild = re.search(r'<img src="(https://images\.ndr\.de/[^"]+)"', html)
    bild = bild.group(1).replace("&amp;", "&") if bild else ""
    datum = (re.search(r'"datePublished"\s*:\s*"([^"]+)"', html)
             or re.search(r'<time[^>]*datetime="([^"]+)"', html))
    datum = datum.group(1) if datum else ""

    absaetze = []
    for a in re.findall(r"<p[^>]*>(.{150,}?)</p>", html, re.S):
        text = _sauber(a)
        if text.startswith("NDR RADIO") or "Suchbegriff" in text:
            continue
        absaetze.append(text)
        if len(absaetze) >= 4:
            break
    text = "\n\n".join(absaetze)[:1600]
    return {"titel": titel, "text": text, "bild": bild, "datum": datum}


FEED = "https://www.ndr.de/nachrichten/niedersachsen/oldenburg_ostfriesland/index-rss.xml"


def _aus_feed():
    """Aktuelle Meldungen des Regionalfeeds, die Norden/Norddeich betreffen."""
    import feedparser

    try:
        r = requests.get(FEED, timeout=TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        eintraege = feedparser.parse(r.content).entries
    except Exception as ex:
        print(f"Norden/Norddeich: Feed nicht ladbar ({type(ex).__name__})")
        return []
    treffer = []
    for e in eintraege:
        ort = _ort(e.get("link", ""), e.get("title", ""))
        if not ort:
            continue
        text = _sauber(re.sub(r"<[^>]+>", " ", e.get("summary", "") or ""))
        bild = ""
        for m in (e.get("media_content") or []) + (e.get("links") or []):
            u = m.get("url") or m.get("href") or ""
            if u and re.search(r"\.(jpe?g|png|webp)", u, re.I):
                bild = u
                break
        if len(text) < 200:
            mehr = _artikel(e.get("link", ""))
            if mehr:
                text = (text + "\n\n" + mehr["text"]).strip()
                bild = bild or mehr["bild"]
        if len(text) < 120:
            continue
        treffer.append({
            "ort": ort,
            "titel": _sauber(e.get("title", "")),
            "text": text[:1600],
            "link": e.get("link", ""),
            "bild": bild,
            "quelle": "NDR Oldenburg/Ostfriesland",
            "datum": (e.get("published", "") or "")[:16].replace("T", " "),
        })
    return treffer


def hole_norden_norddeich(max_artikel=MAX_ARTIKEL):
    frisch = _aus_feed()
    if frisch:
        return frisch[:max_artikel]
    # Kein Treffer im Feed: aeltere Meldungen aus der Sitemap nehmen
    links = _links()
    kandidaten = []
    for url, mod in links.items():
        ort = _ort(url)
        if ort and "/oldenburg_ostfriesland/" in url:
            kandidaten.append((mod, url, ort))
    # neueste zuerst (lastmod ist ISO, laesst sich als Text sortieren)
    kandidaten.sort(reverse=True)
    jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
    treffer = []
    grenze = jetzt.strftime("%Y-%m-%d")
    # nur Meldungen der letzten 60 Tage - aeltere sind fuer eine Tagesausgabe nicht brauchbar
    from datetime import timedelta
    grenze = (jetzt - timedelta(days=60)).strftime("%Y-%m-%d")
    kandidaten = [(m, u, o) for m, u, o in kandidaten if m[:10] >= grenze]
    for mod, url, ort in kandidaten[:max_artikel * 3]:
        a = _artikel(url)
        if not a or len(a["text"]) < 200:
            continue
        # Titel aus dem Artikel ist genauer als der Slug
        datum = a["datum"][:16].replace("T", " ") if a["datum"] else mod[:16].replace("T", " ")
        treffer.append({
            "ort": _ort(url, a["titel"]) or ort,
            "titel": a["titel"] or url.rsplit("/", 1)[-1].split(",")[0].replace("-", " "),
            "text": a["text"],
            "link": url,
            "bild": a["bild"],
            "quelle": "NDR Oldenburg/Ostfriesland",
            "datum": datum,
        })
        if len(treffer) >= max_artikel:
            break
    if not treffer:
        print("Norden/Norddeich: gerade keine aktuelle Meldung gefunden.")
    return treffer


if __name__ == "__main__":
    for t in hole_norden_norddeich():
        print(f'[{t["ort"]}] {t["titel"]}  ({t["datum"]})')
        print(f'   {t["text"][:200]}...')
        print(f'   {t["link"]}')
