"""Gratis-Spiele (Steam, Epic, GOG) - taeglich frisch aus den oeffentlichen Store-Seiten.

Wird von generate_news.py importiert. Liefert ein dict mit:
  stand      - Zeitstempel der Abfrage (Europe/Berlin)
  steam      - [{titel, typ, bis, bis_iso, wert, url, bild, screens}]
  epic       - [{titel, typ, bis, bis_iso, wert, url, bild}]
  gog        - [{titel, typ, bis, bis_iso, wert, url, bild}]
  naechste   - [{titel, typ, ab, ab_iso, store}]
  f2p        - [{name, spieler, hoch}]
  quellen    - Liste der benutzten Adressen
Alles optional: faellt eine Quelle aus, bleibt die Liste leer, das Skript laeuft weiter.
"""

import base64
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
}
TIMEOUT = 25

STORE_PAGES = {
    "steam": "https://steamdb.com/de/tools/free-games/steam",
    "epic":  "https://steamdb.com/de/tools/free-games/epic",
    "gog":   "https://steamdb.com/de/tools/free-games/gog",
}


def _get(url):
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    # Steam-Seiten melden kein charset - immer UTF-8 lesen, sonst kaputte Umlaute
    return r.content.decode("utf-8", "replace")


def _decode(s):
    s = s or ""
    return base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")


def _clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = (text.replace("&amp;", "&").replace("&nbsp;", " ").replace("&quot;", '"')
                .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">"))
    return " ".join(text.replace("\u00a0", " ").split())


def _iso(dt_attr):
    """'2026-12-18T16:00:00.000Z' -> (ISO mit +00:00, Anzeige in Berliner Zeit)."""
    if not dt_attr:
        return "", ""
    try:
        utc = datetime.fromisoformat(dt_attr.replace("Z", "+00:00"))
        lokal = utc.astimezone(ZoneInfo("Europe/Berlin"))
        return utc.isoformat(), lokal.strftime("%d.%m. %H:%M")
    except Exception:
        return dt_attr, ""


def _parse_offer_page(html):
    """Liest die Karten aus 'Jetzt gratis' und 'Als Naechstes' einer steamdb.com-Tool-Seite."""
    jetzt, naechste = [], []
    for block in re.split(r'<ul class="fg-rows', html)[1:]:
        kopf = block.split(">", 1)[0]
        ist_naechste = "fg-rows--small" in kopf
        for li in re.split(r'(?=<li class="card fg-row)', block)[1:]:
            titel = re.search(r'class="fg-row__title"[^>]*>(.*?)</h3>', li, re.S)
            titel = _clean(titel.group(1)) if titel else ""
            if not titel:
                continue
            meta_html = re.search(r'class="fg-row__meta">(.*?)</p>', li, re.S)
            meta_html = meta_html.group(1) if meta_html else ""
            typ = "Zum Behalten" if "Behalten" in meta_html else (
                "Gratis-Wochenende" if "Wochenende" in meta_html else (
                    "Geschenk im Spiel" if "Geschenk" in meta_html else "Gratis"))
            wert = re.search(r'<s>(.*?)</s>', meta_html, re.S)
            wert = _clean(wert.group(1)) if wert else ""
            wert = re.split(r"\s+(?:\d|100)", wert)[0].strip() if wert else ""
            zeit = re.search(r'<time datetime="([^"]+)"', li)
            iso, anzeige = _iso(zeit.group(1)) if zeit else ("", "")
            xa = re.search(r'data-xa="([^"]+)"', li)
            xb = re.search(r'data-xb="([^"]+)"', li)
            url = (_decode(xa.group(1)) + _decode(xb.group(1))) if (xa and xb) else ""
            bild = re.search(r'<img src="([^"]+)"', li)
            bild = bild.group(1).replace("&amp;", "&") if bild else ""
            # SteamDB zeigt bei "Als Naechstes" oft das Artwork der laufenden Aktion
            if ist_naechste or "[]" in url:
                bild = ""
            # Platzhalter-Adressen wie .../p/[] sind keine gueltigen Store-Links
            if not url or "[]" in url or url.rstrip("/").endswith("/p"):
                url = ""
            eintrag = {"titel": titel, "typ": typ, "wert": wert, "url": url, "bild": bild}
            if ist_naechste:
                eintrag["ab"], eintrag["ab_iso"] = anzeige, iso
                naechste.append(eintrag)
            else:
                eintrag["bis"], eintrag["bis_iso"] = anzeige, iso
                jetzt.append(eintrag)
    return jetzt, naechste


def _parse_f2p(html):
    i = html.find('id="free-to-play"')
    if i < 0:
        return []
    rows = re.findall(r"<tr.*?</tr>", html[i:i + 12000], re.S)
    out = []
    for r in rows:
        zellen = [_clean(c) for c in re.findall(r"<td.*?</td>", r, re.S)]
        if len(zellen) >= 3 and zellen[0].isdigit():
            out.append({"name": zellen[1], "spieler": zellen[2],
                        "hoch": zellen[3] if len(zellen) > 3 else ""})
    return out[:10]


def _steam_appid(url):
    m = re.search(r"store\.steampowered\.com/app/(\d+)", url or "")
    return m.group(1) if m else ""


def _steam_bilder(appid):
    """Titelbild und echte Spielscreenshots aus der offiziellen Steam-API."""
    try:
        r = requests.get("https://store.steampowered.com/api/appdetails?appids=" + appid +
                         "&l=german&filters=basic,screenshots", headers=HEADERS, timeout=TIMEOUT)
        daten = (r.json() or {}).get(appid, {}).get("data") or {}
        if not daten:
            return "", []
        kopf = daten.get("header_image") or ""
        shots = [s.get("path_full") for s in (daten.get("screenshots") or []) if s.get("path_full")]
        return kopf, shots[:3]
    except Exception as ex:
        print("Steam-Bilder nicht ladbar:", type(ex).__name__)
        return "", []


def bilder_nachbessern(daten):
    """Fuer alle Steam-Aktionen Titelbild + Screenshots holen (max. 12 Abfragen)."""
    zaehler = 0
    for eintrag in daten.get("steam", []):
        appid = _steam_appid(eintrag.get("url"))
        if not appid:
            continue
        if zaehler >= 12:
            break
        kopf, shots = _steam_bilder(appid)
        zaehler += 1
        if kopf:
            eintrag["bild"] = kopf
        if shots:
            eintrag["screens"] = shots
    if zaehler:
        print(f"steam-bilder: {zaehler} Aktionen mit Titelbild/Screenshots")


def hole_gratis_spiele():
    jetzt_berlin = datetime.now(ZoneInfo("Europe/Berlin"))
    daten = {
        "stand": jetzt_berlin.strftime("%d.%m.%Y %H:%M"),
        "steam": [], "epic": [], "gog": [], "naechste": [], "f2p": [],
        "quellen": list(STORE_PAGES.values()),
    }

    for store, url in STORE_PAGES.items():
        try:
            html = _get(url)
            jetzt, naechste = _parse_offer_page(html)
            daten[store] = jetzt
            for n in naechste:
                n["store"] = {"steam": "Steam", "epic": "Epic Games Store", "gog": "GOG"}[store]
                daten["naechste"].append(n)
            if store == "steam":
                daten["f2p"] = _parse_f2p(html)
            print(f"{store}: {len(jetzt)} aktuell, {len(naechste)} geplant")
        except Exception as ex:
            print(f"{store} nicht ladbar: {ex}")

    # Steam-Store als zweite Quelle (Preis 0,00 EUR = Aktion zum Behalten)
    try:
        api = ("https://store.steampowered.com/search/results/?query&start=0&count=100"
               "&specials=1&infinite=1&maxprice=free&cc=de&l=german")
        d = requests.get(api, headers=HEADERS, timeout=TIMEOUT).json()
        html = d.get("results_html", "")
        bekannt = {s["titel"].lower() for s in daten["steam"]}
        for it in re.split(r'(?=<a href="https://store.steampowered.com/app/)', html)[1:]:
            aid = re.search(r'data-ds-appid="(\d+)"', it)
            name = re.search(r'<span class="title">(.*?)</span>', it, re.S)
            preis = re.search(r'discount_final_price">(.*?)</span>', it, re.S)
            orig = re.search(r'discount_original_price">(.*?)</span>', it, re.S)
            if not (aid and name and preis) or "0,00" not in preis.group(1):
                continue
            titel = _clean(name.group(1))
            if titel.lower() in bekannt:
                continue
            daten["steam"].append({
                "titel": titel, "typ": "Zum Behalten", "bis": "", "bis_iso": "",
                "wert": _clean(orig.group(1)).split()[0] if orig else "",
                "url": f"https://store.steampowered.com/app/{aid.group(1)}", "bild": "",
            })
        daten["quellen"].append("store.steampowered.com/search (100 % Rabatt)")
        print(f"steam-store: {len(daten['steam'])} Aktionen insgesamt")
    except Exception as ex:
        print("Steam-Store nicht ladbar:", ex)

    bilder_nachbessern(daten)
    return daten


if __name__ == "__main__":
    print(json.dumps(hole_gratis_spiele(), ensure_ascii=False, indent=2))
