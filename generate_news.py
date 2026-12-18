import os, re, sys, json, time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests, feedparser
from google import genai
from google.genai import types

import lokal_norden
import steam_deals
import gratis_apps
import mydealz_deals
import gezeiten
import artikel_text

TAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]

jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
heute = f"{TAGE[jetzt.weekday()]}, {jetzt.day}. {MONATE[jetzt.month - 1]} {jetzt.year}"
kw = jetzt.isocalendar()[1]
saison = jetzt.year if jetzt.month >= 7 else jetzt.year - 1
HEADERS = {"User-Agent": "LOCO-BOtime-Kurier/2.0"}

try:
    with open("news.json", encoding="utf-8") as f:
        alt = json.load(f)
except Exception:
    alt = {}

# --- Stundencache: jede Stunde frisch, aber nicht mehrfach in derselben Stunde ---
stunde = jetzt.strftime("%Y-%m-%dT%H")

# Gratis-Spiele immer zuerst holen - sie aendern sich innerhalb der Stunde
try:
    gratis = steam_deals.hole_gratis_spiele()
except Exception as ex:
    print("Gratis-Spiele nicht ladbar:", ex)
    gratis = alt.get("gratis", {})
try:
    apps = gratis_apps.hole_apps()
    if apps.get("android") or apps.get("windows"):
        gratis["apps"] = apps
except Exception as ex:
    print("Gratis-Apps nicht ladbar:", type(ex).__name__)
try:
    mydealz = mydealz_deals.hole_mydealz(limit=10)
except Exception as ex:
    print("mydealz nicht ladbar:", type(ex).__name__)
    mydealz = []
try:
    gezeiten_daten = gezeiten.hole_gezeiten()
except Exception as ex:
    print("Gezeiten nicht ladbar:", type(ex).__name__)
    gezeiten_daten = {}


def aufhaenger_bauen():
    aktuell = (gratis.get("steam") or []) + (gratis.get("epic") or []) + (gratis.get("gog") or [])
    if not aktuell:
        return ""
    top = aktuell[0]
    return f'Gratis: {top.get("titel", "")}' + (f' (statt {top["wert"]})' if top.get("wert") else "")


# Stunden-Cache: Text nur einmal pro Stunde neu, Store-Daten aber jedes Mal
if os.environ.get("KURIER_FORCE") != "1" and alt.get("meta", {}).get("stunde") == stunde:
    neu_meta = dict(alt["meta"])
    neu_meta["stand"] = jetzt.strftime("%d.%m.%Y %H:%M")
    neu_meta["aufhaenger"] = aufhaenger_bauen()
    if alt.get("gratis") == gratis and alt.get("meta", {}).get("aufhaenger") == neu_meta["aufhaenger"]:
        print(f"{stunde}: keine Aenderung - nichts zu tun.")
        sys.exit(0)
    alt["gratis"] = gratis
    alt.setdefault("seite5", {})["gratis"] = gratis
    alt["meta"] = neu_meta
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump(alt, f, ensure_ascii=False, indent=2)
    print(f"{stunde}: Store-Daten aktualisiert (Text bleibt).")
    sys.exit(0)

# --- Bundesliga-Tabelle (bei Ausfall: letzter bekannter Stand) ---
try:
    r = requests.get(f"https://api.openligadb.de/getbltable/bl1/{saison}", timeout=20, headers=HEADERS)
    r.raise_for_status()
    tabelle = [[i + 1, t["teamName"], t["matches"], t["points"], f'{t.get("won", 0)}-{t.get("draw", 0)}-{t.get("lost", 0)}',
               f'{t.get("goals", 0)}:{t.get("opponentGoals", 0)}', f'{t.get("goalDiff", 0):+d}'] for i, t in enumerate(r.json())]
except Exception as ex:
    print("Tabelle nicht ladbar:", ex)
    tabelle = alt.get("seite7", {}).get("tabelle", [])


# --- Nachrichtenquellen (einzeln abgesichert) ---
quellen = {
    "Welt": ["https://www.deutschlandfunk.de/nachrichten-100.rss", "https://www.tagesschau.de/xml/rss2/"],
    "Ostfriesland": [
        "https://www.ndr.de/nachrichten/niedersachsen/oldenburg_ostfriesland/index-rss.xml",
        # Norden und Norddeich: Lokales aus der Region
        "https://www.ndr.de/nachrichten/niedersachsen/oldenburg_ostfriesland/norden/index-rss.xml",
        "https://www.ndr.de/nachrichten/niedersachsen/oldenburg_ostfriesland/aurich/index-rss.xml",
    ],
    "Norden & Norddeich": [
        # Faehre, Hafen, Tourismuszahlen - direkt von der Quelle
        "https://www.norderney.de/rss.xml",
        "https://www.ostfriesland.travel/rss.xml",
    ],
    "Gaming": ["https://www.pcgamer.com/rss/", "https://blog.playstation.com/feed/"],
}
def _bild(eintrag):
    """Erstes Bild aus dem Feed-Eintrag (media, enclosure oder img im HTML)."""
    for feld in ("media_content", "media_thumbnail", "links"):
        for m in eintrag.get(feld, []) or []:
            u = m.get("url") or m.get("href") or ""
            if u and re.search(r"\.(jpe?g|png|webp)(\?|$)", u, re.I):
                return u
    html = ""
    if eintrag.get("content"):
        html = eintrag["content"][0].get("value", "")
    html += eintrag.get("summary", "") or ""
    m = re.search(r'<img[^>]+src="([^"]+)"', html)
    return m.group(1) if m else ""


def _auszug(eintrag, laenge=900):
    """Moeglichst viel echter Text aus dem Eintrag - Grundlage fuer ausfuehrliche Meldungen."""
    teile = []
    if eintrag.get("content"):
        teile.append(eintrag["content"][0].get("value", ""))
    teile.append(eintrag.get("summary", "") or "")
    teile.append(eintrag.get("description", "") or "")
    text = " ".join(teile)
    text = re.sub(r"<[^>]+>", " ", text)
    text = (text.replace("&amp;", "&").replace("&nbsp;", " ").replace("&quot;", '"')
                .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">"))
    return " ".join(text.split())[:laenge]


bilder = {}          # titel -> bild-url, damit die App echte Bilder zeigen kann
gesammelt = []
for kat, urls in quellen.items():
    gesammelt.append(f"\n--- {kat} ---")
    for u in urls:
        try:
            r = requests.get(u, timeout=15, headers=HEADERS)
            r.raise_for_status()
            for e in feedparser.parse(r.content).entries[:6]:
                auszug = _auszug(e)
                bild = _bild(e)
                if bild and e.title:
                    bilder[e.title.strip()[:120]] = bild
                gesammelt.append(f"- {e.title}: {auszug}" + (f" [BILD: {bild}]" if bild else ""))
        except Exception as ex:
            print("Feed fehlgeschlagen:", u, ex)

if len(gesammelt) <= 3:
    sys.exit("Keine Quellen erreichbar – bestehende Ausgabe bleibt unverändert.")

# --- Gratis-Spiele als Textblock fuer das Modell ---
def zeile(s, store):
    teile = [f"{s.get('titel', '?')} ({store}, {s.get('typ', 'gratis')}"]
    if s.get("wert"):
        teile.append(f", regulär {s['wert']}")
    if s.get("bis"):
        teile.append(f", bis {s['bis']} Uhr deutscher Zeit")
    if s.get("ab"):
        teile.append(f", ab {s['ab']} Uhr deutscher Zeit")
    return "- " + "".join(teile) + ")"

gratis_block = ["GRATIS-SPIELE (Stand %s, Zeiten deutsche Zeit)" % gratis.get("stand", jetzt.strftime("%d.%m.%Y %H:%M"))]
for store, name in (("steam", "Steam"), ("epic", "Epic Games Store"), ("gog", "GOG")):
    eintraege = gratis.get(store) or []
    if eintraege:
        gratis_block.append(f"{name} – jetzt:")
        gratis_block += [zeile(s, name) for s in eintraege]
    else:
        gratis_block.append(f"{name} – jetzt: keine laufende Aktion.")
naechste = gratis.get("naechste") or []
if naechste:
    gratis_block.append("Geplant:")
    gratis_block += [zeile(s, s.get("store", "?")) for s in naechste]
f2p = gratis.get("f2p") or []
if f2p:
    gratis_block.append("Free-to-Play-Charts (meistgespielt): " +
                        ", ".join(f"{s['name']} ({s['spieler']})" for s in f2p[:10]))
gratis_text = "\n".join(gratis_block)

# --- Norden & Norddeich: echte Lokalmeldungen direkt vom NDR ---
try:
    norden_meldungen = lokal_norden.hole_norden_norddeich(4)
except Exception as ex:
    print("Norden/Norddeich nicht ladbar:", ex)
    norden_meldungen = []
if norden_meldungen:
    print(f"Norden/Norddeich: {len(norden_meldungen)} Meldungen gefunden")
    norden_block = ["LOKAL NORDEN & NORDDEICH (fertig recherchiert, direkt verwenden):"]
    for m in norden_meldungen:
        norden_block.append(f'- [{m["ort"]}] {m["titel"]} ({m["datum"]})\n  {m["text"][:900]}')
        if m.get("bild"):
            norden_block.append(f'  [BILD: {m["bild"]}]')
    norden_text = "\n".join(norden_block)
else:
    norden_text = ("LOKAL NORDEN & NORDDEICH: Heute liegt keine eigene Meldung vor. "
                   "Schreibe dazu offen, dass es keine neue Meldung gibt, und erfinde nichts.")

prompt = f'''
Erstelle die heutige Ausgabe von 'LOCO BOtime KURIER' ({heute}, KW {kw}) als reines JSON.

REGELN:
- Nutze ausschließlich Fakten aus den QUELLEN, der TABELLE und dem Block GRATIS-SPIELE. Keine erfundenen Leaks, Termine oder Zahlen.
- Gibt es zu einem Thema nichts Belastbares, sage das offen statt zu spekulieren.
- Sachlicher, klarer Ton auf Deutsch. Nur Klartext, kein HTML, kein Markdown. Absätze mit \\n.
- Satire-Anzeigen (anzeigen): je 1-2 Sätze Werbeparodie auf Technik, Bürokratie oder Alltag, nie auf Parteien oder Personen.
- Die Satire (seite8) muss erkennbar satirisch sein und darf keine realen Personen verunglimpfen.
- Das Zitat muss echt und belegt sein; wenn keins vorliegt, lass "text" leer statt zu erfinden.
- Das Quiz stellt eine Frage, die sich aus dieser Ausgabe beantworten laesst (richtig = Index 0-3).
- Das Glossar erklaert 3 bis 5 Fachbegriffe, die in der Ausgabe vorkommen.
- AUSFUEHRLICHKEIT (wichtigster Punkt): seite2 hat 4 Meldungen mit je 4-6 Absaetzen (mind. 1400 Zeichen).
  seite3 hat 4-5 Meldungen mit je 3-4 Absaetzen (mind. 900 Zeichen).
  Die Feeds liefern oft nur 1-2 Saetze. Dann baue die Meldung aus dem, was da ist, sauber aus:
  Was ist passiert? Wer ist beteiligt? Was heisst das konkret fuer die Menschen in Norden, Norddeich und Ostfriesland?
  Welche Fragen sind offen? Was passiert als Naechstes? Was fehlt noch an Information?
  Jeder Absatz ist ein eigener Gedanke mit \n\n dazwischen. Kein Fuellwort, keine Wiederholung, nichts Erfundenes.
  Nenne in "quelle" den Namen der Quelle (z. B. "Tagesschau", "NDR Oldenburg/Ostfriesland") und in "link" die
  Adresse des Artikels, sofern sie in den Quellen steht.
- Bilder: Setze in "bild" die Bild-Adresse aus den Quellen, die in der eckigen Klammer hinter der Meldung steht
  (Format [BILD: https://...]). Nur echte Adressen aus den Quellen, nie erfundene. Gibt es kein Bild, lass "bild" leer.
- Erfinde keine Details: Was nicht in den Quellen steht, gehoert nicht in den Text. Einordnung ("einordnung", "tipp",
  "kommentar") ist erlaubt und erkenntlich als Einschaetzung formuliert.
- Halte exakt die JSON-Struktur ein, Listen sind wie angegeben lang (seite2: 4 Meldungen, seite3: 4-5 Meldungen).
- Seite 3 (Ostfriesland): Baue die Meldungen aus dem Block LOKAL NORDEN & NORDDEICH zuerst ein (Ortsname als "ort",
  Titel, Text ausfuehrlich, Bild-Adresse in "bild", Quelle "NDR" und "link" uebernehmen). Danach ergaenze weitere
  Meldungen aus dem NDR-Feed. Mindestens zwei Meldungen mit Bezug zu NORDEN oder NORDDEICH, wenn die Quellen das hergeben
  (Faehre nach Norderney/Juist, Hafen, Strand, Tourismuszahlen, Sperrungen, Bauarbeiten, Veranstaltungen). Als "ort" dann
  "Norden" bzw. "Norddeich" schreiben. Gibt es nichts Belastbares, schreibe das offen statt zu erfinden.

GRATIS-SPIELE:
{gratis_text}

QUELLEN:
{chr(10).join(gesammelt)}

{norden_text}

BUNDESLIGA TOP 4: {json.dumps(tabelle[:4], ensure_ascii=False)}
BUNDESLIGA LETZTE 3: {json.dumps(tabelle[-3:], ensure_ascii=False)}

JSON-STRUKTUR:
{{
  "seite1": {{
    "schlagzeile": "...", "untertitel": "...", "text": "...", "deutschland_bezug": "...",
    "weitere_themen": ["...", "...", "...", "...", "..."], "titelgedanke": "..."
  }},
  "seite2": [{{"titel": "...", "text": "... (3-5 Absaetze, \\n\\n zwischen den Absaetzen)", "einordnung": "...", "quelle": "Tagesschau", "link": "https://...", "bild": "https://..."}}],
  "seite3": [{{"ort": "Norden", "titel": "...", "text": "... (2-3 Absaetze)", "tipp": "...", "quelle": "NDR", "link": "https://...", "bild": "https://..."}}],
  "seite4": {{"ki_titel": "...", "ki_text": "...", "ki_tipps": ["...", "..."], "pc_check": ["...", "..."]}},
  "seite5": {{"sale_titel": "...", "sale_text": "...", "sale_regeln": ["...", "..."], "updates_titel": "...", "updates_text": "...", "fazit": "..."}},
  "seite6": {{"ps_titel": "...", "ps_text": "...", "nintendo_titel": "...", "nintendo_text": "...", "nintendo_wunschliste": ["...", "..."]}},
  "seite7": {{"schlagzeile": "...", "spitze": "...", "keller": "...", "kommentar": "..."}},
  "seite8": {{"satire_titel": "...", "satire_text": "...", "satire_moral": "...", "karussell": ["Folie 1: ...", "Folie 2: ...", "Folie 3: ...", "Folie 4: ...", "Folie 5: ..."], "reel_skript": "..."}},
  "zitat": {{"text": "Ein echtes, belegtes Zitat aus einer der Quellen von heute", "her": "Wer es gesagt hat, mit Anlass"}},
  "quiz": {{"frage": "Eine Frage zum Inhalt dieser Ausgabe", "antworten": ["A", "B", "C", "D"], "richtig": 0, "erklaerung": "Ein Satz, warum die Antwort stimmt"}},
  "glossar": [{{"begriff": "Fachbegriff aus der Ausgabe", "erklaerung": "In einem Satz erklaert"}}],
  "anzeigen": {{"welt": "...", "ostfriesland": "...", "bundesliga": "..."}}
}}
'''

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
daten = None
for versuch in range(1, 4):
    try:
        res = client.models.generate_content(
            model="gemini-2.5-flash", contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.4))
        d = json.loads(res.text.replace("```json", "").replace("```", "").strip())
        fehlt = [k for k in (f"seite{i}" for i in range(1, 9)) if k not in d]
        if fehlt:
            raise ValueError(f"Felder fehlen: {fehlt}")
        daten = d
        break
    except Exception as ex:
        print(f"Versuch {versuch} fehlgeschlagen:", ex)
        time.sleep(5 * versuch)

if daten is None:
    sys.exit("Generierung fehlgeschlagen – bestehende Ausgabe bleibt unverändert.")

# --- Ausfuehrliche Texte: echte Artikeltexte nachladen ---
# Die Feeds liefern nur 1-2 Saetze. Hier kommen die Absaetze von der Artikelseite dazu.
try:
    artikel_text.texte_ergaenzen(daten.get("seite2") or [], hoechstens=4)
    artikel_text.texte_ergaenzen(daten.get("seite3") or [], hoechstens=3)
except Exception as ex:
    print("Artikeltexte nicht ladbar:", type(ex).__name__)

daten["meta"] = {"datum": heute, "kw": f"KW {kw}", "stand": jetzt.strftime("%d.%m.%Y %H:%M"),
                 "stunde": stunde}
daten["seite7"]["tabelle"] = tabelle
# Gratis-Spiele bleiben echte Daten aus den Stores, nicht aus dem Modell
daten["gratis"] = gratis
daten.setdefault("seite5", {})["gratis"] = gratis
daten["mydealz"] = mydealz
daten["gezeiten"] = gezeiten_daten
daten["seite5"]["gratis_titel"] = "Gratis-Spiele: Was es heute umsonst gibt"
# Titel und Reel bekommen die aktuellen Gratis-Spiele als Aufhaenger
aufhaenger = aufhaenger_bauen()
if aufhaenger:
    daten["meta"]["aufhaenger"] = aufhaenger
    if not alt.get("meta", {}).get("datum") == heute:
        daten["seite1"]["weitere_themen"] = (
            [daten["meta"]["aufhaenger"]] + (daten["seite1"].get("weitere_themen") or []))[:5]
print("Gratis-Aufhaenger:", daten["meta"].get("aufhaenger", "-"))

# --- Live-Abstimmung: Frage und Optionen fuer die App ---
umfrage = {
    "id": "woche-" + jetzt.strftime("%G-KW%V"),
    "frage": (alt.get("umfrage") or {}).get("frage")
             or "Was interessiert euch diese Woche am meisten?",
    "optionen": ["Deutschland & Welt", "Ostfriesland", "PC Gaming & Hardware",
                 "PlayStation 5", "Nintendo & Switch 2", "Bundesliga", "Satire & Kommentare"],
}
daten["umfrage"] = umfrage

# Echte Bilder aus den Feeds mitgeben (Titel -> Adresse), damit die App sie zeigen kann
daten["bilder"] = {k: v for k, v in bilder.items() if v}

# Fehlt bei einer Meldung das Bild, das passende aus den Feeds nachtragen (Titel-Abgleich)
def bild_fuer(titel):
    t = " ".join(str(titel or "").lower().split())
    if not t:
        return ""
    for k, v in daten["bilder"].items():
        kk = " ".join(k.lower().split())
        if kk and (kk in t or t in kk):
            return v
    return ""

# Lokalmeldungen aus Norden/Norddeich sicher in Seite 3 unterbringen
if norden_meldungen:
    vorhanden = {str(a.get("link", "")) for a in (daten.get("seite3") or []) if isinstance(a, dict)}
    ergaenzt = []
    for m in norden_meldungen:
        if m["link"] in vorhanden:
            continue
        ergaenzt.append({
            "ort": m["ort"], "titel": m["titel"], "text": m["text"],
            "tipp": "", "quelle": "NDR", "link": m["link"], "bild": m.get("bild", ""),
        })
    daten["seite3"] = (ergaenzt + (daten.get("seite3") or []))[:6]
    print(f"Seite 3: {len(ergaenzt)} Lokalmeldungen aus Norden/Norddeich ergaenzt")

for abschnitt in ("seite2", "seite3"):
    for a in daten.get(abschnitt) or []:
        if isinstance(a, dict) and not a.get("bild"):
            a["bild"] = bild_fuer(a.get("titel"))
if isinstance(daten.get("seite1"), dict) and not daten["seite1"].get("bild"):
    daten["seite1"]["bild"] = bild_fuer(daten["seite1"].get("schlagzeile"))
print("Bilder aus den Quellen:", len(daten["bilder"]))

# --- Zitat des Tages, Quiz und Glossar (KI, mit Rueckfall auf Vorhandenes) ---
for feld, vorgabe in (
    ("zitat", {"text": "", "her": ""}),
    ("quiz", {"frage": "", "antworten": [], "richtig": 0, "erklaerung": "", "id": ""}),
    ("glossar", []),
):
    if not daten.get(feld):
        daten[feld] = alt.get(feld, vorgabe)
daten["seite5"]["gratis_text"] = (
    "Täglich frisch aus den Stores gelesen – Steam, Epic Games Store und GOG. "
    "Zeiten in deutscher Zeit; „Zum Behalten“ heißt: einmal hinzufügen und dauerhaft in der Bibliothek."
)

with open("news.json", "w", encoding="utf-8") as f:
    json.dump(daten, f, ensure_ascii=False, indent=2)
print("Ausgabe erstellt:", heute, "| Gratis-Aktionen:", sum(len(gratis.get(s) or []) for s in ("steam", "epic", "gog")))
