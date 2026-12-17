"""Frischt nur die Gratis-Spiele in news.json auf - ohne KI, ohne Kosten.

Wird im Workflow benutzt, wenn kein GEMINI_API_KEY gesetzt ist: Der redaktionelle
Text bleibt stehen, die Store-Daten (Steam, Epic, GOG) werden stuendlich neu geholt.
"""

import json

import steam_deals

with open("news.json", encoding="utf-8") as f:
    daten = json.load(f)

gratis = steam_deals.hole_gratis_spiele()
daten["gratis"] = gratis
daten.setdefault("seite5", {})["gratis"] = gratis

# Aufhaenger fuer Titel und Reel
aktuell = (gratis.get("steam") or []) + (gratis.get("epic") or []) + (gratis.get("gog") or [])
if aktuell:
    top = aktuell[0]
    daten.setdefault("meta", {})["aufhaenger"] = (
        f'Gratis: {top.get("titel", "")}' + (f' (statt {top["wert"]})' if top.get("wert") else ""))
daten.setdefault("meta", {})["stand"] = gratis.get("stand", "")

# Abstimmungsfrage fuer die App (Optionen bleiben, Frage aus der Vorlage)
from datetime import datetime
from zoneinfo import ZoneInfo

jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
daten["umfrage"] = {
    "id": "woche-" + jetzt.strftime("%G-KW%V"),
    "frage": (daten.get("umfrage") or {}).get("frage")
             or "Was interessiert euch diese Woche am meisten?",
    "optionen": ["Deutschland & Welt", "Ostfriesland", "PC Gaming & Hardware",
                 "PlayStation 5", "Nintendo & Switch 2", "Bundesliga", "Satire & Kommentare"],
}

with open("news.json", "w", encoding="utf-8") as f:
    json.dump(daten, f, ensure_ascii=False, indent=2)

anzahl = sum(len(gratis.get(k) or []) for k in ("steam", "epic", "gog"))
print(f"Store-Daten aktualisiert: {anzahl} Aktionen ({gratis.get('stand')})")
