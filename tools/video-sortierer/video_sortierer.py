#!/usr/bin/env python3
"""
Video-Sortierer: durchsucht einen Ordner (Standard: Downloads) nach Videodateien
und sortiert sie NUR anhand des Dateinamens. Dabei werden die Dateien
auch sauber umbenannt ("Titel (Jahr).mkv" bzw. "Serie.S01E02.mkv"):

  Serien/<Serienname> Staffel <N>/   wenn der Name eine Folge erkennen laesst
                                      (S01E02, 1x02, Staffel 1 Folge 2, ...)
  Filme/                              wenn es nach einem Film aussieht
                                      (Jahreszahl oder typische Release-Angaben)
  Sonstiges/                          alles andere (Handyvideos, Clips, ...)

Standardmaessig ist es ein Probelauf (nichts wird verschoben).
Erst mit --ausfuehren werden Dateien wirklich bewegt.
Benoetigt nur Python 3.9+, keine Zusatzpakete.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

VIDEO_ENDUNGEN = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
    ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".m2ts", ".vob", ".ogv",
}

ORDNER_SERIEN = "Serien"
ORDNER_FILME = "Filme"
ORDNER_SONSTIGES = "Sonstiges"
LOG_NAME = "video_sortierer_log.jsonl"

# Folgen-Muster, vom genauesten zum ungenauesten.
# Jedes Muster liefert die Gruppen "staffel" (optional) und "folge" (optional).
FOLGEN_MUSTER = [
    # S01E02, s1e2, S01.E02, S01 E02, S01E01-E02
    r"\bS(?P<staffel>\d{1,2})[ ._-]?E(?P<folge>\d{1,3})(?:[ ._-]?E?(?P<folge_bis>\d{1,3})\b)?",
    # 1x02
    r"\b(?P<staffel>\d{1,2})x(?P<folge>\d{2,3})\b",
    # Staffel 1 Folge 2 / Season 1 Episode 2 / Staffel 1 Episode 2
    r"\b(?:Staffel|Season|Serie)[ ._-]?(?P<staffel>\d{1,2})[ ._-]*"
    r"(?:Folge|Episode|Ep|Teil)[ ._-]?(?P<folge>\d{1,3})",
    # nur Staffel: "Staffel 2", "Season 2", "S02"
    r"\b(?:Staffel|Season)[ ._-]?(?P<staffel>\d{1,2})\b",
    r"\bS(?P<staffel>\d{2})\b",
    # nur Folge: "Folge 12", "Episode 12", "E12", "Ep12" (dann Staffel 1)
    r"\b(?:Folge|Episode|Ep)[ ._-]?(?P<folge>\d{1,3})\b",
    r"\bE(?P<folge>\d{2,3})\b",
]

# Typische Angaben in Film-Dateinamen
FILM_HINWEISE = re.compile(
    r"\b(?:480p|576p|720p|1080p|2160p|4k|uhd|hdr|bluray|blu-ray|bdrip|brrip|"
    r"dvdrip|web-?dl|webrip|hdtv|x264|x265|h\.?264|h\.?265|hevc|"
    r"german|deutsch|dl|ac3|dts|remux|extended|unrated|directors[ ._-]?cut)\b",
    re.IGNORECASE,
)
JAHR = re.compile(r"(?:^|[ ._(\[-])((?:19|20)\d{2})(?=$|[ ._)\]-])")

# Typische Namen von Handy-, Kamera- und Bildschirmaufnahmen
PRIVAT_MUSTER = re.compile(
    r"^(?:VID|IMG|PXL|MVI|DSC|GOPR|GH\d|DJI|MOV|WhatsApp|Screen ?Recording|"
    r"Bildschirmaufnahme|Screencast|Zoom|signal|Snapchat|video)[ _-]|"
    r"^\d{8}[ _-]\d{6}|^\d{4}-\d{2}-\d{2}[ _]",
    re.IGNORECASE,
)


@dataclass
class Ergebnis:
    art: str                  # "serie", "film" oder "sonstiges"
    titel: str = ""
    staffel: int | None = None
    folge: int | None = None
    folge_bis: int | None = None  # Doppelfolgen wie S04E01E02
    jahr: str | None = None

    def zielordner(self) -> Path:
        if self.art == "serie":
            return Path(ORDNER_SERIEN) / f"{self.titel} Staffel {self.staffel}"
        if self.art == "film":
            return Path(ORDNER_FILME)
        return Path(ORDNER_SONSTIGES)

    def neuer_name(self, original: Path) -> str:
        """Sauberer Dateiname. Ohne genug Infos bleibt der alte Name."""
        endung = original.suffix.lower()
        if self.art == "film" and self.titel:
            return f"{self.titel} ({self.jahr}){endung}" if self.jahr else f"{self.titel}{endung}"
        if self.art == "serie" and self.folge is not None:
            kennung = f"S{self.staffel:02d}E{self.folge:02d}"
            if self.folge_bis and self.folge_bis > self.folge:
                kennung += f"-E{self.folge_bis:02d}"
            return f"{self.titel.replace(' ', '.')}.{kennung}{endung}"
        return original.name


# ----------------------------------------------------------- Erkennung ----

def saeubern(text: str) -> str:
    """Macht aus 'the.big_bang-theory.' -> 'The Big Bang Theory'."""
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", " ", text)   # [Gruppe] (2019) ...
    text = re.sub(r"[._]+", " ", text)
    text = re.sub(r"\s*-\s*$|^\s*-\s*", "", text.strip())
    text = re.sub(r"\s+", " ", text).strip(" -")
    if text and (text.islower() or text.isupper()):
        text = " ".join(w[:1].upper() + w[1:].lower() for w in text.split())
    # Zeichen, die in Ordnernamen nicht erlaubt sind (Windows)
    return re.sub(r'[<>:"/\\|?*]', "", text).strip(" .")


def erkenne(dateiname: str) -> Ergebnis:
    # Unterstriche wie Leerzeichen behandeln, sonst greifen die Wortgrenzen (\b) nicht
    name = Path(dateiname).stem.replace("_", " ")

    for muster in FOLGEN_MUSTER:
        m = re.search(muster, name, re.IGNORECASE)
        if not m:
            continue
        titel = saeubern(name[: m.start()])
        # Jahreszahl hinter dem Seriennamen entfernen ("Dark 2017 S01E01")
        titel = re.sub(r"\s+(?:19|20)\d{2}$", "", titel)
        if not titel:
            continue  # z. B. "E01.mp4" ohne Seriennamen
        staffel = int(m.groupdict().get("staffel") or 1)
        g = m.groupdict()
        return Ergebnis(
            "serie", titel, staffel,
            folge=int(g["folge"]) if g.get("folge") else None,
            folge_bis=int(g["folge_bis"]) if g.get("folge_bis") else None,
        )

    if PRIVAT_MUSTER.search(name):
        return Ergebnis("sonstiges")

    hinweis = FILM_HINWEISE.search(name)
    # Letzte Jahreszahl nehmen, damit "Blade Runner 2049 2017" -> Jahr 2017 ergibt
    jahre = [j for j in JAHR.finditer(name) if j.start() > 0]
    if not jahre and not hinweis:
        return Ergebnis("sonstiges")

    # Titel endet vor der Jahreszahl bzw. vor "German", "1080p" usw.
    grenzen = []
    if jahre:
        grenzen.append(jahre[-1].start())
    if hinweis:
        grenzen.append(hinweis.start())
    titel = saeubern(name[: min(grenzen)])
    if not titel:
        return Ergebnis("sonstiges")
    return Ergebnis("film", titel, jahr=jahre[-1].group(1) if jahre else None)


def vereinheitliche_seriennamen(ergebnisse: dict[Path, Ergebnis]) -> None:
    """'the office', 'The.Office' und 'THE OFFICE' landen im selben Ordner."""
    erste: dict[str, str] = {}
    for erg in ergebnisse.values():
        if erg.art == "serie":
            schluessel = re.sub(r"[^a-z0-9]", "", erg.titel.lower())
            erg.titel = erste.setdefault(schluessel, erg.titel)


# ------------------------------------------------------------- Dateien ----

def finde_videos(ordner: Path, rekursiv: bool) -> tuple[list[Path], dict]:
    """Sucht Videos, standardmaessig in allen Unterordnern.
    Gibt zusaetzlich eine kleine Statistik fuer die Fehlersuche zurueck."""
    sortiert = {ORDNER_SERIEN, ORDNER_FILME, ORDNER_SONSTIGES}
    statistik = {"ordner": 0, "dateien": 0, "endungen": Counter(), "fehler": []}
    videos = []

    def fehler(e: OSError) -> None:  # z. B. keine Leserechte: Ordner ueberspringen
        statistik["fehler"].append(str(e))

    for wurzel, unterordner, dateien in os.walk(ordner, onerror=fehler):
        statistik["ordner"] += 1
        if Path(wurzel) == ordner:
            # bereits einsortierte Ordner nicht noch einmal durchsuchen
            unterordner[:] = [u for u in unterordner if u not in sortiert]
        if not rekursiv:
            unterordner[:] = []
        for d in dateien:
            p = Path(wurzel) / d
            statistik["dateien"] += 1
            statistik["endungen"][p.suffix.lower() or "(ohne)"] += 1
            if p.suffix.lower() in VIDEO_ENDUNGEN:
                videos.append(p)
    return sorted(videos, key=lambda p: p.name.lower()), statistik


def freier_name(ziel: Path, vergeben: set[Path]) -> Path:
    """Haengt (1), (2), ... an, falls der Name schon existiert oder vergeben ist."""
    kandidat, n = ziel, 1
    while kandidat.exists() or kandidat in vergeben:
        kandidat = ziel.with_name(f"{ziel.stem} ({n}){ziel.suffix}")
        n += 1
    vergeben.add(kandidat)
    return kandidat


def entferne_leere_ordner(start: Path, bis: Path) -> None:
    p = start
    while p != bis and bis in p.parents:
        try:
            p.rmdir()  # klappt nur, wenn leer
        except OSError:
            return
        p = p.parent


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
            entferne_leere_ordner(neu.parent, ordner)
            zurueck += 1
            print(f"zurueck: {neu.name}")
    log.rename(log.with_name(f"{log.stem}.rueckgaengig_{datetime.now():%Y%m%d_%H%M%S}.jsonl"))
    print(f"\n{zurueck} Datei(en) zurueckverschoben.")


# ---------------------------------------------------------------- main ----

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Sortiert Videos anhand des Dateinamens in Serien (nach Staffel), Filme und Sonstiges.")
    ap.add_argument("ordner", nargs="?", default=str(Path.home() / "Downloads"),
                    help="Zu durchsuchender Ordner (Standard: ~/Downloads)")
    ap.add_argument("--ausfuehren", action="store_true",
                    help="Dateien wirklich verschieben (sonst nur Probelauf)")
    ap.add_argument("--nicht-rekursiv", action="store_true",
                    help="Nur den Ordner selbst durchsuchen, keine Unterordner")
    ap.add_argument("--sonstiges-liegen-lassen", action="store_true",
                    help="Nicht erkannte Videos nicht nach 'Sonstiges' verschieben")
    ap.add_argument("--namen-behalten", action="store_true",
                    help="Dateien nicht umbenennen, nur verschieben")
    ap.add_argument("--rueckgaengig", action="store_true",
                    help="Letzte Sortierung anhand des Logs rueckgaengig machen")
    args = ap.parse_args()

    ordner = Path(args.ordner).expanduser().resolve()
    if not ordner.is_dir():
        sys.exit(f"Ordner nicht gefunden: {ordner}")

    if args.rueckgaengig:
        rueckgaengig(ordner)
        return

    videos, statistik = finde_videos(ordner, rekursiv=not args.nicht_rekursiv)
    print(f"Durchsucht: {ordner}")
    print(f"  {statistik['ordner']} Ordner, {statistik['dateien']} Dateien, "
          f"davon {len(videos)} Video(s)")
    for f in statistik["fehler"][:5]:
        print(f"  Kein Zugriff: {f}")
    if not videos:
        print("\nKeine Videos gefunden.")
        if statistik["endungen"]:
            haeufig = ", ".join(f"{e} ({n})" for e, n in statistik["endungen"].most_common(10))
            print(f"Haeufigste Dateiendungen dort: {haeufig}")
        print("Falls deine Videos woanders liegen, gib den Ordner an, z. B.:\n"
              '  python video_sortierer.py "D:\\Filme"')
        return
    print()

    ergebnisse = {v: erkenne(v.name) for v in videos}
    vereinheitliche_seriennamen(ergebnisse)
    # Zielpfade vorab festlegen, damit doppelte Namen schon im Probelauf auffallen
    vergeben: set[Path] = set()
    ziele: dict[Path, Path] = {}
    for v, erg in sorted(ergebnisse.items(), key=lambda x: x[0].name.lower()):
        if erg.art == "sonstiges" and args.sonstiges_liegen_lassen:
            continue
        name = v.name if args.namen_behalten else erg.neuer_name(v)
        ziele[v] = freier_name(ordner / erg.zielordner() / name, vergeben)

    modus = "AUSFUEHREN" if args.ausfuehren else "PROBELAUF (nichts wird verschoben)"
    print(f"Modus: {modus}\n")

    # Uebersicht gruppiert nach Zielordner ausgeben
    gruppen: dict[Path, list[Path]] = {}
    for v, erg in ergebnisse.items():
        gruppen.setdefault(erg.zielordner(), []).append(v)
    for ziel in sorted(gruppen, key=lambda z: (z.parts[0] != ORDNER_SERIEN, str(z).lower())):
        hinweis = ""
        if ziel == Path(ORDNER_SONSTIGES) and args.sonstiges_liegen_lassen:
            hinweis = "  (bleibt liegen)"
        print(f"{ziel}/{hinweis}")
        for v in sorted(gruppen[ziel], key=lambda v: (ziele[v].name if v in ziele else v.name).lower()):
            if v not in ziele or ziele[v].name == v.name:
                print(f"    {v.name}")
            else:
                print(f"    {ziele[v].name}    <- {v.name}")
        print()

    if not args.ausfuehren:
        print("Das war ein Probelauf. Mit --ausfuehren wird wirklich verschoben.")
        return

    log = ordner / LOG_NAME
    verschoben = 0
    for v, ziel in ziele.items():
        erg = ergebnisse[v]
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(v), str(ziel))
        verschoben += 1
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"von": str(v), "nach": str(ziel), "art": erg.art,
                                "zeit": datetime.now().isoformat()}, ensure_ascii=False) + "\n")

    print(f"{verschoben} Datei(en) verschoben.")
    print(f"Log: {log}  (rueckgaengig mit --rueckgaengig)")


if __name__ == "__main__":
    main()
