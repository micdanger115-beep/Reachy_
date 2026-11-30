# Video-Sortierer

Durchsucht deinen Download-Ordner nach Videos, sortiert sie **nur anhand des Dateinamens**
und benennt sie dabei sauber um:

```
Downloads/
├── Serien/
│   ├── Breaking Bad Staffel 1/
│   │   ├── Breaking.Bad.S01E01.mkv
│   │   └── Breaking.Bad.S01E02.mkv
│   ├── Breaking Bad Staffel 2/
│   └── Ted Staffel 1/
│       └── Ted.S01E03.mkv
├── Filme/
│   ├── Inception (2010).mkv
│   └── Der Pate (1972).mp4
└── Sonstiges/      (Handyvideos, Bildschirmaufnahmen, nicht erkannte Clips)
```

Es braucht nur Python. Keine KI, kein Internet, keine Zusatzpakete.

## Was wird wie erkannt?

| Alter Name | Neuer Ort und Name |
|---|---|
| `Breaking.Bad.S01E01.German.1080p.mkv` | `Serien/Breaking Bad Staffel 1/Breaking.Bad.S01E01.mkv` |
| `Friends 1x05.avi` | `Serien/Friends Staffel 1/Friends.S01E05.avi` |
| `Haus des Geldes - Staffel 2 Folge 4.mp4` | `Serien/Haus des Geldes Staffel 2/Haus.des.Geldes.S02E04.mp4` |
| `Stranger Things Season 4 Episode 1.mp4` | `Serien/Stranger Things Staffel 4/Stranger.Things.S04E01.mp4` |
| `Die Simpsons Folge 12.mp4` | `Serien/Die Simpsons Staffel 1/Die.Simpsons.S01E12.mp4` |
| `Ozark.S04E01E02.mkv` | `Serien/Ozark Staffel 4/Ozark.S04E01-E02.mkv` |
| `Inception.2010.German.DL.1080p.BluRay.x264.mkv` | `Filme/Inception (2010).mkv` |
| `Blade.Runner.2049.2017.German.1080p.mkv` | `Filme/Blade Runner 2049 (2017).mkv` |
| `Avatar 2 The Way of Water 1080p.mkv` | `Filme/Avatar 2 The Way of Water.mkv` (kein Jahr im Namen) |
| `VID_20240512_183022.mp4`, `WhatsApp Video ...` | `Sonstiges/` (Name bleibt) |
| `lustige katze.mp4` | `Sonstiges/` (Name bleibt) |

Gleiche Serien mit unterschiedlicher Schreibweise (`breaking bad`, `Breaking.Bad`, `Breaking_Bad`)
landen im selben Ordner.

## Benutzung

Erst ein Probelauf. Er zeigt nur an, was wohin käme:

```bash
python video_sortierer.py
```

Wenn das Ergebnis passt, wirklich verschieben:

```bash
python video_sortierer.py --ausfuehren
```

Alles wieder zurück an den alten Platz:

```bash
python video_sortierer.py --rueckgaengig
```

## Optionen

| Option | Bedeutung |
|---|---|
| `ORDNER` | anderer Ordner als `~/Downloads`, z. B. `python video_sortierer.py D:\Videos` |
| `--nicht-rekursiv` | nur den Ordner selbst durchsuchen (Standard: alle Unterordner) |
| `--sonstiges-liegen-lassen` | nicht erkannte Videos bleiben, wo sie sind |
| `--namen-behalten` | nur verschieben, nicht umbenennen |

## Hinweise

- Es werden alle Unterordner durchsucht. Die Ordner `Serien`, `Filme` und `Sonstiges`
  werden dabei übersprungen, weil dort schon Sortiertes liegt.
- Werden keine Videos gefunden, zeigt das Skript, welcher Ordner durchsucht wurde und welche
  Dateitypen dort liegen. Liegen deine Videos woanders, gib den Ordner direkt an.

- Steht bei einer Serie nur die Staffel im Namen, aber keine Folge, bleibt der alte Name.
- Ergeben zwei Dateien denselben neuen Namen (z. B. zwei Versionen eines Films),
  bekommt die zweite `(1)` angehängt. Das siehst du schon im Probelauf. Überschrieben wird nie etwas.
- `--rueckgaengig` stellt auch die alten Dateinamen wieder her.
- Jede Verschiebung wird in `video_sortierer_log.jsonl` protokolliert. Darüber funktioniert `--rueckgaengig`.
