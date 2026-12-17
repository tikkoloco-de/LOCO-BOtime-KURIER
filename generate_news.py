import os, re, sys, json, time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests, feedparser
from google import genai
from google.genai import types

import steam_deals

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
    "Ostfriesland": ["https://www.ndr.de/nachrichten/niedersachsen/oldenburg_ostfriesland/index-rss.xml"],
    "Gaming": ["https://www.pcgamer.com/rss/", "https://blog.playstation.com/feed/"],
}
gesammelt = []
for kat, urls in quellen.items():
    gesammelt.append(f"\n--- {kat} ---")
    for u in urls:
        try:
            r = requests.get(u, timeout=15, headers=HEADERS)
            r.raise_for_status()
            for e in feedparser.parse(r.content).entries[:5]:
                text = re.sub(r"<[^>]+>", " ", e.get("summary", ""))
                gesammelt.append(f"- {e.title}: {' '.join(text.split())[:250]}")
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
- Halte exakt die JSON-Struktur ein, Listen sind wie angegeben lang (seite2: 4 Meldungen, seite3: 3-4 Meldungen).

GRATIS-SPIELE:
{gratis_text}

QUELLEN:
{chr(10).join(gesammelt)}

BUNDESLIGA TOP 4: {json.dumps(tabelle[:4], ensure_ascii=False)}
BUNDESLIGA LETZTE 3: {json.dumps(tabelle[-3:], ensure_ascii=False)}

JSON-STRUKTUR:
{{
  "seite1": {{
    "schlagzeile": "...", "untertitel": "...", "text": "...", "deutschland_bezug": "...",
    "weitere_themen": ["...", "...", "...", "...", "..."], "titelgedanke": "..."
  }},
  "seite2": [{{"titel": "...", "text": "...", "einordnung": "..."}}],
  "seite3": [{{"ort": "Ostfriesland", "titel": "...", "text": "...", "tipp": "..."}}],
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

daten["meta"] = {"datum": heute, "kw": f"KW {kw}", "stand": jetzt.strftime("%d.%m.%Y %H:%M"),
                 "stunde": stunde}
daten["seite7"]["tabelle"] = tabelle
# Gratis-Spiele bleiben echte Daten aus den Stores, nicht aus dem Modell
daten["gratis"] = gratis
daten.setdefault("seite5", {})["gratis"] = gratis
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
