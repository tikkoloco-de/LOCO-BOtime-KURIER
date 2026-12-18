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

### Zeitplan

`.github/workflows/update.yml` erzeugt die Ausgabe zweimal täglich:
**05:00 UTC** (06:00/07:00 Uhr deutscher Zeit) und **17:00 UTC** (18:00/19:00 Uhr),
damit neue Gratis-Aktionen des Tages mitkommen. Auch manuell startbar
(*Actions → „Tagesausgabe generieren“ → Run workflow*).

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

## Kino-Fenster (kostenlose Filme + News)

Das Kino öffnet sich über den Knopf **Kino** in der Werkzeugleiste und hat drei Tabs:

- **Kostenlose Filme** – Suche nach ganzen, frei zugänglichen Filmen
- **Serien & Dokus** – Serien und Dokus, frei zugänglich
- **Kino-News** – vier Themen für tagesaktuelle Videos rund um kostenlose Filme
  (Gratis-Filme heute, Free-TV-Premiere, Streaming gratis, Film-Neuheiten)

Wiedergabe über `youtube-nocookie.com` (Datenschutz). Suchanfragen mit „kaufen", „mieten",
„Abo" oder „premium" werden abgewiesen; an jede Suche wird „kostenlos" angehängt, damit
keine Kaufangebote oben stehen.

## Was nach jedem Stundenlauf frisch ist

| Bereich | Quelle | Modul |
|---|---|---|
| Gratis-Spiele + Titelbilder + Screenshots | steamdb.com, Steam-API | `steam_deals.py` |
| mydealz Top 10 mit Temperatur | mydealz RSS + Deals-Übersicht | `mydealz_deals.py` |
| Gezeiten Norddeich | norddeich.de (Daten vom BSH) | `gezeiten.py` |
| Gratis-Apps / Windows-Vollversionen | app-sales.net, giveawayoftheday, CHIP | `gratis_apps.py` |
| Ausführliche Meldungen | Artikelseiten von NDR/Tagesschau | `artikel_text.py` |
| Nachrichten, Quiz, Zitat | RSS-Feeds + Gemini | `generate_news.py` |

Fällt eine Quelle aus, bleibt ihr Bereich leer und die App sagt das offen – es wird nichts erfunden.

## Download-Kopf im Kino (Video und Ton)

In der Kopfzeile des Kino-Fensters sitzt der Knopf **Download**. Er klappt ein Feld auf:

1. YouTube-Link einfügen (`youtube.com/watch?v=…`, `youtu.be/…`, `/shorts/…` oder die
   reine Kennung) → **Prüfen**
2. Art wählen: **Video (MP4)** oder **Ton (M4A)** → **Herunterladen**

Geholt werden die direkten Dateiadressen über die kostenlose Piped-Schnittstelle
(`/streams/<kennung>`). Der Download läuft danach direkt vom Dateiserver – keine
Werbeseiten, kein Konto, kein Schlüssel.

Grenzen, die die App offen anzeigt statt zu verschweigen:

- Liefert die Quelle keine reine Tonspur, sagt die App das und schaltet „Herunterladen" ab.
  Dann bleibt der Weg über das MP4.
- Eine unbekannte Dateigröße wird nicht als „0 kB" angezeigt, sondern weggelassen.
- Ist die Abfrage nicht erreichbar, sagt die App das – sie rät keine Adresse.
