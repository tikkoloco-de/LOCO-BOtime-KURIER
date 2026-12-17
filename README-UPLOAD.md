# LOCO BOtime KURIER – Version 5 (mit täglich aktuellen Gratis-Spielen)

## Was neu ist

- **Neue Seite 6 „Gratis-Spiele“** – direkt aus den Stores gelesen (Steam, Epic Games Store, GOG),
  mit Typ (Zum Behalten / Gratis-Wochenende / Geschenk im Spiel), regulärem Preis, Endzeit in
  deutscher Zeit, Direktlink, „Als Nächstes“ und den Live-Free-to-Play-Charts.
  Die Seiten danach rücken: 7 Konsolen, 8 Bundesliga, 9 Satire & Studio.
- **`steam_deals.py`** holt die Aktionen bei jedem Lauf frisch (steamdb.com-Tool-Seiten + Steam-Store-Suche).
  Fällt eine Quelle aus, bleibt der Rest der Ausgabe stehen.
- **`generate_news.py`** schreibt die echten Store-Daten in `news.json` – die Gratis-Spiele kommen
  nicht aus der KI, sondern aus den Stores. Neue Gaming-Feeds (PC Gamer, PlayStation Blog).
- **`requirements.txt`**: `tzdata` ergänzt (nötig für Europe/Berlin auf Windows und in Actions).
- **`update.yml`**: läuft jetzt zweimal täglich (05:00 und 17:00 UTC), prüft vorher die Gratis-Spiele.
- **`build-apk.yml`**: robuster – `mkdir` für Icon-Ordner, `chmod +x gradlew`, legt `news.json`
  an, falls sie noch fehlt.

## Hochladen

1. GitHub-Repo öffnen (das mit dem bisherigen KURIER-Projekt).
2. **Add file → Upload files**, den kompletten Inhalt des ZIPs hineinziehen
   (die Ordner `.github` und `.github/workflows` müssen mit – der Explorer zeigt sie nur,
   wenn „Ausgeblendete Elemente“ an ist).
3. Commit. Der Push auf `index.html` startet automatisch **„APK bauen“**.

## APK holen

- Tab **Actions → APK bauen → Run workflow** (falls der Push nichts gestartet hat).
- Nach ca. 10–20 Minuten: **Releases → „apk-latest“ → LOCO-Kurier.apk** herunterladen.
- Die APK lädt `news.json` aus dem Repo (Adresse wird beim Bauen automatisch eingesetzt),
  die Inhalte aktualisieren sich also ohne Neuinstallation.

## Einmalig prüfen

- **Secret `GEMINI_API_KEY`** muss im Repo unter *Settings → Secrets and variables → Actions* liegen.
- **Actions-Rechte**: *Settings → Actions → General → Workflow permissions → Read and write*
  (sonst kann der Bot `news.json` nicht pushen).
- Lokal testen: `pip install -r requirements.txt`, dann `python steam_deals.py`.

## Hinweis zu steamdb.info

`https://steamdb.info/upcoming/free/` blockt automatische Abrufe (HTTP 403).
Verwendet wird deshalb `https://steamdb.com/de/tools/free-games` (deutsch, Euro-Preise,
alle drei Stores) plus die Steam-Store-Suche nach 100 % Rabatt.
