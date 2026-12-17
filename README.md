# LOCO BOtime KURIER

Die tägliche Ausgabe als App: Nachrichten aus Deutschland und der Welt, Ostfriesland,
Technik, PC-Gaming, **täglich aktuelle Gratis-Spiele**, Konsolen und Bundesliga – plus
Satire und Studio-Material für Reels und Instagram-Karussells.

Läuft als Web-App (PWA) im Browser, als installierbare Android-App (APK) und auf dem
Handy über „Zum Home-Bildschirm hinzufügen“.

---

## Was die App kann

| Seite | Inhalt |
|-------|--------|
| 1 · Titel | Schlagzeile des Tages, Deutschland-Bezug, weitere Themen, Titelgedanke |
| 2 · Welt | Vier Meldungen aus Deutschland und der Welt mit Einordnung |
| 3 · Ostfriesland | Lokale Meldungen (Aurich, Emden, Leer, Norden …) mit Tipps |
| 4 · Technik | KI und Digitalwelt, Tipps für Nutzer, Gaming-PC-Check |
| 5 · PC Gaming | Sales, Updates, Fazit |
| 6 · Gratis-Spiele | **Steam, Epic Games Store und GOG** – live gelesen: Typ (Zum Behalten / Gratis-Wochenende / Geschenk im Spiel), regulärer Preis, Endzeit in deutscher Zeit, Direktlink, „Als Nächstes“ und die Free-to-Play-Charts |
| 7 · Konsolen | PlayStation 5 und Nintendo |
| 8 · Bundesliga | Tabelle (OpenLigaDB) und Kommentar |
| 9 · Satire & Studio | Satire, Community-Abstimmung, Reel-Skript, Karussell-Folien |

Dazu: Offline-Anzeige der letzten Ausgabe, Wischgesten zwischen den Seiten,
Merkzettel für die Abstimmung und Satire-Anzeigen.

---

## Wie die Ausgabe entsteht

```
generate_news.py  ──> news.json  ──> App (index.html)
       ▲
       ├── RSS-Feeds: Deutschlandfunk, Tagesschau, NDR Ostfriesland, PC Gamer, PlayStation Blog
       ├── OpenLigaDB: Bundesliga-Tabelle
       └── steam_deals.py: Gratis-Spiele aus den Stores (keine KI, echte Store-Daten)
```

- **`generate_news.py`** sammelt Quellen und lässt daraus die Tagesausgabe als JSON schreiben
  (Gemini, `gemini-2.5-flash`). Bei Ausfall einer Quelle bleibt die alte Ausgabe stehen.
- **`steam_deals.py`** liest die Gratis-Aktionen direkt (steamdb.com-Tool-Seiten plus
  Steam-Store-Suche nach 100 % Rabatt). Fällt eine Quelle aus, bleibt der Rest der Ausgabe intakt.
- Die Gratis-Spiele in `news.json` sind **echte Store-Daten**, nicht vom Modell erfunden.

### Zeitplan – jede Stunde

`.github/workflows/update.yml` läuft **jede volle Stunde** (`0 * * * *`, UTC):

1. Gratis-Spiele aus Steam, Epic und GOG frisch holen
2. Ausgabe erzeugen (der redaktionelle Text höchstens einmal pro Stunde, der Rest der Stunde
   wird nur die Store-Liste aufgefrischt – `refresh_stores.py`)
3. Reel + 5 Karussell-Bilder bauen (`make_video.py`)
4. Release `reel-JJJJ-MM-TT` mit `JJJJ-MM-TT-HH.mp4` aktualisieren

Ohne `GEMINI_API_KEY` läuft alles trotzdem: Text bleibt, Store-Daten und Video werden
stündlich erneuert. Auch manuell startbar (*Actions → „Tagesausgabe generieren“ → Run workflow*).
GitHub Actions ist im öffentlichen Repo kostenlos; rechnet man Pausen der Runner ein,
entstehen realistisch 20–24 Videos pro Tag.

---

## Einrichtung im Repo

1. **Secret setzen** – *Settings → Secrets and variables → Actions → New repository secret*:
   `GEMINI_API_KEY` mit deinem Google-AI-Key.
2. **Schreibrechte** – *Settings → Actions → General → Workflow permissions*:
   „Read and write permissions“ (sonst kann der Bot `news.json` nicht pushen).
3. **Erste Ausgabe** – *Actions → „Tagesausgabe generieren“ → Run workflow*.

---

## Android-App (APK)

`.github/workflows/build-apk.yml` baut bei jedem Push auf `index.html`, `manifest.json`,
`sw.js`, die Icons oder die Capacitor-Konfiguration automatisch eine APK
(Capacitor + Gradle) und hängt sie an das Release **`apk-latest`**.

- Download: *Releases → apk-latest → LOCO-Kurier.apk*
- Beim Bauen wird `NEWS_URL` in der App auf die `news.json` dieses Repos gesetzt –
  Inhalte aktualisieren sich ohne Neuinstallation.
- Es ist eine **Debug-APK** (unsigniert für den Play Store). Installation erfordert
  „Unbekannte Quellen“ für den Browser/Dateimanager.

---

## Lokal starten

```bash
pip install -r requirements.txt
python steam_deals.py        # nur die Gratis-Spiele testen
python generate_news.py      # komplette Ausgabe (braucht GEMINI_API_KEY)
```

Die App selbst ist eine einzelne `index.html` – einfach im Browser öffnen.
Für den Test mit `news.json` einen lokalen Server im Projektordner starten
(z. B. `python -m http.server`), weil `fetch` sonst an `file://` scheitert.

---

## Dateien

| Datei | Zweck |
|-------|-------|
| `index.html` | Die komplette App (HTML, CSS, JS in einer Datei) |
| `manifest.json`, `sw.js`, `icon-*.png` | PWA-Installation, Offline-Cache, Icons |
| `generate_news.py` | Erzeugt die Tagesausgabe |
| `steam_deals.py` | Holt Gratis-Spiele (Steam, Epic, GOG) und Free-to-Play-Charts |
| `requirements.txt` | Python-Abhängigkeiten (inkl. `tzdata` für Europe/Berlin) |
| `capacitor.config.json`, `package.json` | Android-Verpackung |
| `news.json` | Aktuelle Ausgabe (wird vom Bot erzeugt) |
| `.github/workflows/` | Tagesausgabe und APK-Build |

---

## Quellen

Deutschlandfunk · Tagesschau · NDR Ostfriesland · PC Gamer · PlayStation Blog ·
OpenLigaDB · steamdb.com (Steam, Epic Games Store, GOG) · Steam Store

**Hinweis:** Satire-Seiten und Satire-Anzeigen sind als solche gekennzeichnet und keine
Tatsachenmeldungen. SteamDB blockt automatisierte Abrufe über `steamdb.info` (HTTP 403);
verwendet wird deshalb `steamdb.com/de/tools/free-games`.

---

*LOCO BOtime KURIER – nah dran. Klar im Blick.*
