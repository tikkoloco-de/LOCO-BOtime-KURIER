"""Tagesausgabe als Video (Instagram Reel / TikTok / YouTube Short) - komplett kostenlos.

Baut aus news.json ein 1080x1920-Video im Karussell-Stil:
Folie 1 = Titel, danach die Themen des Tages, letzte Folie = Aufruf.
Kein KI-Video, keine Cloud: ffmpeg rendert die Bilder und haengt sie aneinander.

Voraussetzungen:
  - ffmpeg im PATH  (Windows: winget install Gyan.FFmpeg)
  - Pillow          (pip install pillow)

Aufruf:
  python make_video.py            -> video/ reels/YYYY-MM-DD.mp4
  python make_video.py --cover    -> zusaetzlich 5 Standbilder fuer das Karussell
"""

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
BG = (11, 17, 30)
CARD = (21, 31, 50)
ACCENT = (56, 189, 248)
TEXT = (241, 245, 249)
MUTED = (148, 163, 184)
AMBER = (251, 191, 36)
GREEN = (134, 239, 172)

FONT_DIRS = [
    r"C:\Windows\Fonts",
    "/usr/share/fonts/truetype/dejavu",
    "/System/Library/Fonts",
]
FONT_BOLD = ["arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf", "Helvetica.ttc"]
FONT_REG = ["arial.ttf", "DejaVuSans.ttf", "Arial.ttf", "Helvetica.ttc"]


def font(size, bold=False):
    for d in FONT_DIRS:
        for name in (FONT_BOLD if bold else FONT_REG):
            p = os.path.join(d, name)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
    return ImageFont.load_default()


def wrap(draw, text, fnt, max_w):
    """Bricht Text auf die Breite max_w um."""
    zeilen = []
    for absatz in str(text).split("\n"):
        if not absatz.strip():
            zeilen.append("")
            continue
        worte, aktuell = absatz.split(), ""
        for w in worte:
            probe = (aktuell + " " + w).strip()
            if draw.textlength(probe, font=fnt) <= max_w:
                aktuell = probe
            else:
                if aktuell:
                    zeilen.append(aktuell)
                aktuell = w
        if aktuell:
            zeilen.append(aktuell)
    return zeilen


def text_block(draw, xy, text, fnt, fill, max_w, lh=1.35):
    x, y = xy
    for zeile in wrap(draw, text, fnt, max_w):
        draw.text((x, y), zeile, font=fnt, fill=fill)
        y += int(fnt.size * lh)
    return y


def kachel(img, d, x, y, w, h, radius=32, fill=CARD):
    d.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill)


def folie_titel(daten, index, gesamt):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # Kopf
    d.text((72, 96), "LOCO BOTIME KURIER", font=font(40, True), fill=ACCENT)
    meta = daten.get("meta", {})
    uhr = (meta.get("stand", "")[-5:] + " Uhr") if meta.get("stand") else ""
    d.text((72, 152), f'{meta.get("datum", "")}  ·  {meta.get("kw", "")}' + (f'  ·  {uhr}' if uhr else ""),
           font=font(30), fill=MUTED)
    d.line([72, 214, W - 72, 214], fill=(30, 41, 59), width=3)

    s1 = daten.get("seite1", {})
    aufhaenger = meta.get("aufhaenger") or ""
    kopf = 300
    if aufhaenger:
        d.text((72, 286), "JETZT GRATIS", font=font(32, True), fill=GREEN)
        # "Gratis:" am Anfang waere doppelt zur Ueberschrift
        aufhaenger = re.sub(r"^Gratis:\s*", "", aufhaenger)
        y0 = text_block(d, (72, 336), aufhaenger, font(46, True), GREEN, W - 144, 1.25)
        kopf = y0 + 54
        d.line([72, kopf - 24, W - 72, kopf - 24], fill=(30, 41, 59), width=2)
    d.text((72, kopf), "DIE THEMEN DES TAGES", font=font(34, True), fill=AMBER)
    y = text_block(d, (72, kopf + 70), s1.get("schlagzeile", "Ausgabe des Tages"), font(70, True), TEXT, W - 144, 1.15)
    y = text_block(d, (72, y + 40), s1.get("untertitel", ""), font(42), MUTED, W - 144, 1.3)

    # Kennzahlen-Kacheln – direkt unter dem Untertitel, aber nie in die Fusszeile
    ky = min(y + 60, H - 470)
    g = daten.get("gratis") or {}
    anzahl = sum(len(g.get(k) or []) for k in ("steam", "epic", "gog"))
    kachel(img, d, 72, ky, W - 144, 170, fill=(17, 26, 43))
    d.text((112, ky + 34), "GRATIS-SPIELE HEUTE", font=font(28, True), fill=GREEN)
    d.text((112, ky + 82), f"{anzahl} Aktion{'en' if anzahl != 1 else ''} in Steam, Epic & GOG",
           font=font(42, True), fill=TEXT)

    # freien Platz mit den weiteren Themen fuellen
    themen = (s1.get("weitere_themen") or [])[:3]
    ty = ky + 210
    if themen and ty < H - 330:
        d.text((72, ty), "AUSSERDEM", font=font(28, True), fill=AMBER)
        ty += 56
        for t in themen:
            if ty > H - 300:
                break
            d.ellipse([76, ty + 16, 88, ty + 28], fill=ACCENT)
            ty = text_block(d, (108, ty), t, font(32), (203, 213, 225), W - 200, 1.3) + 18

    d.text((72, H - 190), "Mehr auf jeder Seite – jeden Morgen neu.", font=font(34), fill=MUTED)
    d.text((72, H - 130), f"{index}/{gesamt}", font=font(30, True), fill=ACCENT)
    return img


def folie_thema(nummer, titel, text, badge, farbe=ACCENT):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((72, 96), "LOCO BOTIME KURIER", font=font(36, True), fill=ACCENT)
    d.line([72, 168, W - 72, 168], fill=(30, 41, 59), width=3)

    d.text((72, 230), badge, font=font(32, True), fill=farbe)
    y = text_block(d, (72, 296), titel, font(66, True), TEXT, W - 144, 1.18)
    text_block(d, (72, min(y + 60, 1180)), text, font(42), (203, 213, 225), W - 144, 1.45)
    d.text((72, H - 150), f"{nummer}", font=font(34, True), fill=ACCENT)
    return img


def folie_gratis(daten, index, gesamt):
    g = daten.get("gratis") or {}
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((72, 96), "GRATIS-SPIELE", font=font(38, True), fill=GREEN)
    d.text((72, 152), f'Stand {g.get("stand", "")} Uhr', font=font(28), fill=MUTED)
    d.line([72, 206, W - 72, 206], fill=(30, 41, 59), width=3)

    y = 250
    for key, name in (("steam", "STEAM"), ("epic", "EPIC GAMES"), ("gog", "GOG")):
        for s in (g.get(key) or [])[:3]:
            if y > H - 320:
                break
            h = 210
            kachel(img, d, 60, y, W - 120, h)
            d.text((100, y + 28), name, font=font(26, True), fill=ACCENT)
            typ = s.get("typ", "Gratis")
            d.text((W - 100 - d.textlength(typ, font=font(26, True)), y + 28), typ,
                   font=font(26, True), fill=GREEN if "Behalten" in typ else AMBER)
            yy = text_block(d, (100, y + 72), s.get("titel", ""), font(40, True), TEXT, W - 260, 1.2)
            info = []
            if s.get("wert"):
                info.append(f"statt {s['wert']}")
            if s.get("bis"):
                info.append(f"bis {s['bis']}")
            d.text((100, min(yy + 8, y + h - 46)), " · ".join(info) or "kostenlos",
                   font=font(30), fill=MUTED)
            y += h + 26

    # naechste Aktion bzw. Hinweis, damit unten nichts leer bleibt
    naechste = (g.get("naechste") or [])
    hinweis = ""
    if naechste:
        n = naechste[0]
        hinweis = f'Naechstes: {n.get("titel", "")}'
        if n.get("ab"):
            hinweis += f' ab {n["ab"]}'
    if not hinweis:
        hinweis = "Tipp: „Zum Behalten“ sofort hinzufügen – dann bleibt es dauerhaft."
    if y < H - 300:
        kachel(img, d, 60, min(y + 10, H - 300), W - 120, 150, radius=24, fill=(17, 26, 43))
        text_block(d, (100, min(y + 40, H - 270)), hinweis, font(32), AMBER if naechste else MUTED, W - 200, 1.3)
    d.text((72, H - 150), f"{index}/{gesamt}  ·  Zeiten deutsche Zeit", font=font(30), fill=MUTED)
    return img


def folie_cta(daten, index, gesamt):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((72, 380), "LOCO BOTIME", font=font(72, True), fill=ACCENT)
    d.text((72, 470), "KURIER", font=font(96, True), fill=TEXT)
    text_block(d, (72, 620), "Nachrichten, Ostfriesland, Gaming und die Gratis-Spiele des Tages – jeden Morgen neu.",
               font(42), (203, 213, 225), W - 144, 1.4)
    d.text((72, 1020), "In der App nachlesen:", font=font(34), fill=MUTED)
    d.text((72, 1080), "github.com/tikkoloco-de", font=font(40, True), fill=TEXT)
    d.text((72, 1140), "/LOCO-BOtime-KURIER", font=font(40, True), fill=TEXT)
    d.text((72, 1300), "Jeden Morgen automatisch erzeugt –", font=font(30), fill=MUTED)
    d.text((72, 1350), "Tagesausgabe, Karussell und Reel.", font=font(30), fill=MUTED)
    d.text((72, H - 190), "Speichern, teilen, dabei bleiben.", font=font(34), fill=MUTED)
    d.text((72, H - 130), f"{index}/{gesamt}", font=font(30, True), fill=ACCENT)
    return img


def folien(daten):
    s1 = daten.get("seite1", {})
    themen = s1.get("weitere_themen") or []
    # 2-3 starke Themen fuer das Video
    auswahl = themen[:3]
    gesamt = 1 + len(auswahl) + 1 + 1  # Titel + Themen + Gratis + CTA
    bilder = [folie_titel(daten, 1, gesamt)]
    nr = 2
    badges = ["WELT & DEUTSCHLAND", "OSTFRIESLAND", "GAMING"]
    for i, t in enumerate(auswahl):
        # kurze Fassung: Titel und erster Satz
        teile = re.split(r"(?<=[.!?])\s+", str(t))
        titel = teile[0]
        rest = " ".join(teile[1:])[:260]
        bilder.append(folie_thema(nr, titel, rest, badges[i % len(badges)], ACCENT))
        nr += 1
    if any((daten.get("gratis") or {}).get(k) for k in ("steam", "epic", "gog")):
        bilder.append(folie_gratis(daten, nr, gesamt))
        nr += 1
    bilder.append(folie_cta(daten, gesamt, gesamt))
    return bilder


def baue_video(pfad_news="news.json", ziel="video", dauer=4, mit_cover=False):
    if not shutil.which("ffmpeg"):
        print("ffmpeg fehlt. Windows: winget install Gyan.FFmpeg  – dann neu starten.")
        return None
    with open(pfad_news, encoding="utf-8") as f:
        daten = json.load(f)

    jetzt_berlin = datetime.now(ZoneInfo("Europe/Berlin"))
    heute = jetzt_berlin.strftime("%Y-%m-%d")
    stunde_datei = jetzt_berlin.strftime("%H")
    os.makedirs(ziel, exist_ok=True)
    frames_dir = os.path.join(ziel, f"frames-{heute}")
    os.makedirs(frames_dir, exist_ok=True)

    bilder = folien(daten)
    pfade = []
    for i, b in enumerate(bilder, 1):
        p = os.path.join(frames_dir, f"folie{i:02d}.png")
        b.save(p, "PNG")
        pfade.append(p)

    if mit_cover:
        os.makedirs("karussell", exist_ok=True)
        for i, b in enumerate(bilder[:5], 1):
            b.save(os.path.join("karussell", f"{heute}-folie{i}.png"), "PNG")
        print(f"Karussell-Bilder: karussell/{heute}-folie1..5.png")

    # Aus den Standbildern ein Video: jede Folie steht `dauer` Sekunden, leichter Zoom
    liste = os.path.join(frames_dir, "liste.txt")
    with open(liste, "w", encoding="utf-8") as f:
        for p in pfade:
            f.write(f"file '{os.path.abspath(p)}'\n")
            f.write(f"duration {dauer}\n")
        f.write(f"file '{os.path.abspath(pfade[-1])}'\n")

    ausgabe = os.path.join("reels")
    os.makedirs(ausgabe, exist_ok=True)
    mp4 = os.path.join(ausgabe, f"{heute}-{stunde_datei}.mp4")
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", liste,
           "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-movflags", "+faststart", mp4]
    print("ffmpeg läuft …")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("ffmpeg-Fehler:", r.stderr[-800:])
        return None
    print(f"Video fertig: {mp4}  ({os.path.getsize(mp4) // 1024} KB, {len(bilder)} Folien)")
    return mp4


if __name__ == "__main__":
    baue_video(mit_cover="--cover" in sys.argv)
