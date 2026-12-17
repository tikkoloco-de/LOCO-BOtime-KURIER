"""Live-Abstimmung fuer den LOCO BOtime KURIER - ohne Server, ohne Kosten.

Abstimmung und Stimmen liegen in einem oeffentlichen GitHub-Gist, das ueber die
GitHub-API gelesen und geschrieben wird. Die App holt die Prozente jede Minute.

  python umfrage.py                     # Frage + Optionen aus news.json anlegen/anzeigen
  python umfrage.py --neu "Frage|A|B"   # neue Abstimmung setzen (loescht die Stimmen)
  python umfrage.py --simulieren 40     # Teststimmen (Demo)

Umgebungsvariablen:
  GIST_ID       - ID des Gists (Pflicht)
  GIST_TOKEN    - GitHub-Token mit Scope "gist" (Pflicht zum Schreiben)
"""

import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

API = "https://api.github.com/gists"
DATEI = "umfrage.json"


def _token(schreiben):
    tok = os.environ.get("GIST_TOKEN") or (os.environ.get("GITHUB_TOKEN") if schreiben else None)
    return tok


def _headers(schreiben=False):
    tok = _token(schreiben)
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    return h


def gist_id():
    gid = os.environ.get("GIST_ID", "").strip()
    if not gid:
        raise SystemExit("GIST_ID fehlt. Gist anlegen und die ID als Secret GIST_ID setzen.")
    return gid


def laden():
    r = requests.get(f"{API}/{gist_id()}", headers=_headers(), timeout=25)
    r.raise_for_status()
    inhalt = r.json()["files"].get(DATEI, {}).get("content") or "{}"
    daten = json.loads(inhalt)
    daten.setdefault("frage", "")
    daten.setdefault("optionen", [])
    daten.setdefault("stimmen", {})
    return daten


def speichern(daten):
    if not _token(True):
        raise SystemExit("Kein Schreib-Token (GIST_TOKEN) gesetzt.")
    daten["aktualisiert"] = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y %H:%M")
    r = requests.patch(f"{API}/{gist_id()}", headers=_headers(True), timeout=25, json={
        "files": {DATEI: {"content": json.dumps(daten, ensure_ascii=False, indent=2)}}})
    r.raise_for_status()
    return daten


def neu(frage, optionen):
    daten = {"frage": frage, "optionen": list(optionen), "stimmen": {},
             "gestartet": datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y %H:%M")}
    return speichern(daten)


def prozente(daten):
    stimmen = daten.get("stimmen", {})
    gesamt = sum(int(v or 0) for v in stimmen.values())
    out = []
    for opt in daten.get("optionen", []):
        n = int(stimmen.get(opt, 0) or 0)
        out.append({"option": opt, "stimmen": n,
                    "prozent": round(n * 100 / gesamt) if gesamt else 0})
    return {"gesamt": gesamt, "optionen": out}


def _frage_aus_news():
    """Erste Frage aus news.json nehmen, sonst eine Standardfrage."""
    try:
        with open("news.json", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    u = d.get("umfrage") or {}
    frage = u.get("frage") or "Was interessiert euch diese Woche am meisten?"
    optionen = u.get("optionen") or [
        "Deutschland & Welt", "Ostfriesland", "PC Gaming & Hardware",
        "PlayStation 5", "Nintendo & Switch 2", "Bundesliga", "Satire & Kommentare"]
    return frage, optionen


def _zeigen(daten):
    erg = prozente(daten)
    print(f'Frage: {daten.get("frage")}')
    for o in erg["optionen"]:
        balken = "#" * int(o["prozent"] / 5)
        print(f'  {o["prozent"]:3d} %  {balken:<20} {o["option"]} ({o["stimmen"]})')
    print(f'  Stimmen gesamt: {erg["gesamt"]} | Stand: {daten.get("aktualisiert", "-")}')


def main(argv):
    if "--neu" in argv:
        arg = argv[argv.index("--neu") + 1]
        teile = [t.strip() for t in arg.split("|") if t.strip()]
        frage, optionen = (teile[0], teile[1:]) if len(teile) > 2 else _frage_aus_news()
        _zeigen(neu(frage, optionen))
        return
    daten = laden()
    if "--simulieren" in argv:
        n = int(argv[argv.index("--simulieren") + 1])
        import random
        for i in range(n):
            opt = random.choice(daten["optionen"])
            daten["stimmen"][opt] = int(daten["stimmen"].get(opt, 0)) + 1
        daten = speichern(daten)
    if not daten.get("frage"):
        frage, optionen = _frage_aus_news()
        daten = neu(frage, optionen)
    _zeigen(daten)


if __name__ == "__main__":
    main(sys.argv[1:])
