#!/usr/bin/env python3
"""
Video-Sortierer: durchsucht einen Ordner (Standard: Downloads) nach Videodateien,
laesst eine LOKALE KI (Ollama mit Vision-Modell) ein paar Standbilder jedes Videos
anschauen und verschiebt die Videos in passende Kategorie-Unterordner.

Alles laeuft lokal: ffmpeg zieht die Standbilder, Ollama bewertet sie.
Es werden keine Daten ins Internet geschickt.

Standardmaessig ist es ein Probelauf (nichts wird verschoben).
Erst mit --ausfuehren werden Dateien wirklich bewegt.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

VIDEO_ENDUNGEN = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
    ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".m2ts", ".vob", ".ogv",
}

STANDARD_KATEGORIEN = [
    "Filme",
    "Serien",
    "Musikvideos",
    "Tutorials",
    "Bildschirmaufnahmen",
    "Gaming",
    "Sport",
    "Natur und Tiere",
    "Familie und Privat",
    "Nachrichten und Doku",
    "Sonstiges",
]

FALLBACK = "Sonstiges"
LOG_NAME = "video_sortierer_log.jsonl"


# ---------------------------------------------------------------- ffmpeg ----

def video_dauer(pfad: Path) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(pfad)],
            capture_output=True, text=True, timeout=60,
        )
        return float(out.stdout.strip())
    except (ValueError, subprocess.SubprocessError, OSError):
        return None


def standbilder(pfad: Path, anzahl: int, zielordner: Path) -> list[Path]:
    """Zieht `anzahl` gleichmaessig verteilte Standbilder (JPEG, max. 512 px breit)."""
    dauer = video_dauer(pfad)
    if not dauer or dauer <= 0:
        zeitpunkte = [0.0]
    else:
        # 10 % bis 90 % der Laenge, damit Intro/Abspann nicht dominieren
        zeitpunkte = [dauer * (0.1 + 0.8 * i / max(anzahl - 1, 1)) for i in range(anzahl)]

    bilder = []
    for i, t in enumerate(zeitpunkte):
        ziel = zielordner / f"bild_{i}.jpg"
        res = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(pfad),
             "-frames:v", "1", "-vf", "scale='min(512,iw)':-2", "-q:v", "4", str(ziel)],
            capture_output=True, timeout=120,
        )
        if res.returncode == 0 and ziel.exists() and ziel.stat().st_size > 0:
            bilder.append(ziel)
    return bilder


# ---------------------------------------------------------------- Ollama ----

def ollama_frage(host: str, modell: str, prompt: str, bilder: list[Path]) -> str:
    daten = {
        "model": modell,
        "prompt": prompt,
        "images": [base64.b64encode(b.read_bytes()).decode() for b in bilder],
        "stream": False,
        "options": {"temperature": 0},
    }
    req = urllib.request.Request(
        f"{host.rstrip('/')}/api/generate",
        data=json.dumps(daten).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read())["response"]


def baue_prompt(dateiname: str, kategorien: list[str]) -> str:
    liste = "\n".join(f"- {k}" for k in kategorien)
    return (
        "Du bekommst Standbilder aus EINEM Video und seinen Dateinamen.\n"
        f"Dateiname: {dateiname}\n\n"
        "Ordne das Video genau einer dieser Kategorien zu:\n"
        f"{liste}\n\n"
        "Antworte NUR mit dem exakten Kategorienamen aus der Liste, ohne weitere Worte."
    )


def finde_kategorie(antwort: str, kategorien: list[str]) -> str:
    text = antwort.strip().strip(".\"'*` ").lower()
    for k in kategorien:
        if text == k.lower():
            return k
    # Modell hat mehr geschrieben: erste erwaehnte Kategorie nehmen
    treffer = [(text.find(k.lower()), k) for k in kategorien if k.lower() in text]
    if treffer:
        return min(treffer)[1]
    # Toleranter: Wortstamm des ersten Worts (z. B. "Musikvideo" fuer "Musikvideos")
    treffer = []
    for k in kategorien:
        stamm = re.sub(r"(en|e|n|s)$", "", k.split()[0].lower())
        if len(stamm) >= 4 and stamm in text:
            treffer.append((text.find(stamm), k))
    if treffer:
        return min(treffer)[1]
    return FALLBACK if FALLBACK in kategorien else kategorien[-1]


def pruefe_ollama(host: str, modell: str) -> None:
    try:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=10) as r:
            namen = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except (urllib.error.URLError, OSError) as e:
        sys.exit(f"Ollama nicht erreichbar unter {host} ({e}).\n"
                 "Starte Ollama (App oder 'ollama serve') und versuche es erneut.")
    if not any(n == modell or n.split(":")[0] == modell.split(":")[0] for n in namen):
        sys.exit(f"Modell '{modell}' ist nicht installiert. Installieren mit:\n"
                 f"  ollama pull {modell}")


# ------------------------------------------------------------- Dateien ----

def finde_videos(ordner: Path, rekursiv: bool, kategorien: list[str]) -> list[Path]:
    muster = ordner.rglob("*") if rekursiv else ordner.iterdir()
    ziel_ordner = {ordner / k for k in kategorien}
    videos = []
    for p in muster:
        if not p.is_file() or p.suffix.lower() not in VIDEO_ENDUNGEN:
            continue
        if any(z in p.parents for z in ziel_ordner):
            continue  # schon einsortiert
        if p.name.endswith((".part", ".crdownload")):
            continue
        videos.append(p)
    return sorted(videos)


def freier_name(ziel: Path) -> Path:
    if not ziel.exists():
        return ziel
    n = 1
    while True:
        kandidat = ziel.with_name(f"{ziel.stem} ({n}){ziel.suffix}")
        if not kandidat.exists():
            return kandidat
        n += 1


def rueckgaengig(ordner: Path) -> None:
    log = ordner / LOG_NAME
    if not log.exists():
        sys.exit(f"Kein Log gefunden: {log}")
    eintraege = [json.loads(z) for z in log.read_text(encoding="utf-8").splitlines() if z.strip()]
    zurueck = 0
    for e in reversed(eintraege):
        neu, alt = Path(e["nach"]), Path(e["von"])
        if neu.exists() and not alt.exists():
            alt.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(neu), str(alt))
            zurueck += 1
            print(f"zurueck: {neu.name} -> {alt.parent}")
            try:
                neu.parent.rmdir()  # nur wenn leer
            except OSError:
                pass
    log.rename(log.with_suffix(f".rueckgaengig_{datetime.now():%Y%m%d_%H%M%S}.jsonl"))
    print(f"\n{zurueck} Datei(en) zurueckverschoben.")


# ---------------------------------------------------------------- main ----

def main() -> None:
    ap = argparse.ArgumentParser(description="Sortiert Videos mit einer lokalen KI (Ollama).")
    ap.add_argument("ordner", nargs="?", default=str(Path.home() / "Downloads"),
                    help="Zu durchsuchender Ordner (Standard: ~/Downloads)")
    ap.add_argument("--ausfuehren", action="store_true",
                    help="Dateien wirklich verschieben (sonst nur Probelauf)")
    ap.add_argument("--modell", default="qwen2.5vl:7b",
                    help="Ollama-Vision-Modell (Standard: qwen2.5vl:7b)")
    ap.add_argument("--host", default="http://localhost:11434", help="Ollama-Adresse")
    ap.add_argument("--kategorien", help="Eigene Kategorien, kommagetrennt")
    ap.add_argument("--bilder", type=int, default=3, help="Standbilder pro Video (Standard: 3)")
    ap.add_argument("--rekursiv", action="store_true", help="Auch Unterordner durchsuchen")
    ap.add_argument("--rueckgaengig", action="store_true",
                    help="Letzte Sortierung anhand des Logs rueckgaengig machen")
    args = ap.parse_args()

    ordner = Path(args.ordner).expanduser().resolve()
    if not ordner.is_dir():
        sys.exit(f"Ordner nicht gefunden: {ordner}")

    if args.rueckgaengig:
        rueckgaengig(ordner)
        return

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"'{tool}' fehlt. Bitte ffmpeg installieren (https://ffmpeg.org).")

    kategorien = ([k.strip() for k in args.kategorien.split(",") if k.strip()]
                  if args.kategorien else STANDARD_KATEGORIEN)
    if FALLBACK not in kategorien:
        kategorien.append(FALLBACK)

    pruefe_ollama(args.host, args.modell)

    videos = finde_videos(ordner, args.rekursiv, kategorien)
    if not videos:
        print(f"Keine Videos in {ordner} gefunden.")
        return

    modus = "AUSFUEHREN" if args.ausfuehren else "PROBELAUF (nichts wird verschoben)"
    print(f"{len(videos)} Video(s) in {ordner}  |  Modell: {args.modell}  |  {modus}\n")

    zaehler: dict[str, int] = {}
    log = ordner / LOG_NAME
    for i, video in enumerate(videos, 1):
        print(f"[{i}/{len(videos)}] {video.name} ... ", end="", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            bilder = standbilder(video, args.bilder, Path(tmp))
            if not bilder:
                print("keine Standbilder lesbar, uebersprungen")
                continue
            try:
                antwort = ollama_frage(args.host, args.modell,
                                       baue_prompt(video.name, kategorien), bilder)
            except (urllib.error.URLError, OSError, KeyError, json.JSONDecodeError) as e:
                print(f"KI-Fehler ({e}), uebersprungen")
                continue

        kat = finde_kategorie(antwort, kategorien)
        zaehler[kat] = zaehler.get(kat, 0) + 1
        print(kat)

        if args.ausfuehren:
            ziel = freier_name(ordner / kat / video.name)
            ziel.parent.mkdir(exist_ok=True)
            shutil.move(str(video), str(ziel))
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"von": str(video), "nach": str(ziel),
                                    "kategorie": kat, "zeit": datetime.now().isoformat()},
                                   ensure_ascii=False) + "\n")

    print("\nErgebnis:")
    for k, n in sorted(zaehler.items(), key=lambda x: -x[1]):
        print(f"  {k:<25} {n}")
    if not args.ausfuehren:
        print("\nDas war ein Probelauf. Mit --ausfuehren wird wirklich verschoben.")
    else:
        print(f"\nLog: {log}  (rueckgaengig mit --rueckgaengig)")


if __name__ == "__main__":
    main()
