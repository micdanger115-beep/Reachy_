# Video-Sortierer

Durchsucht deinen Download-Ordner nach Videos und sortiert sie **nur anhand des Dateinamens**:

```
Downloads/
├── Serien/
│   ├── Breaking Bad/
│   │   ├── Staffel 1/
│   │   └── Staffel 2/
│   └── Haus des Geldes/
│       └── Staffel 2/
├── Filme/
└── Sonstiges/      (Handyvideos, Bildschirmaufnahmen, nicht erkannte Clips)
```

Es braucht nur Python. Keine KI, kein Internet, keine Zusatzpakete.

## Was wird wie erkannt?

| Dateiname | Ergebnis |
|---|---|
| `Breaking.Bad.S01E01.German.1080p.mkv` | Serien/Breaking Bad/Staffel 1 |
| `Friends 1x05.avi` | Serien/Friends/Staffel 1 |
| `Haus des Geldes - Staffel 2 Folge 4.mp4` | Serien/Haus des Geldes/Staffel 2 |
| `Stranger Things Season 4 Episode 1.mp4` | Serien/Stranger Things/Staffel 4 |
| `Die Simpsons Folge 12.mp4` | Serien/Die Simpsons/Staffel 1 (keine Staffel angegeben) |
| `Inception.2010.German.1080p.BluRay.mkv` | Filme |
| `Der Pate (1972).mp4` | Filme |
| `VID_20240512_183022.mp4`, `WhatsApp Video ...` | Sonstiges |
| `lustige katze.mp4` | Sonstiges (weder Folge noch Film erkennbar) |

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
| `--rekursiv` | auch Unterordner durchsuchen |
| `--sonstiges-liegen-lassen` | nicht erkannte Videos bleiben, wo sie sind |

## Hinweise

- Dateinamen werden nicht verändert, die Videos werden nur verschoben.
- Gleichnamige Dateien werden nicht überschrieben, sondern bekommen `(1)`, `(2)` usw.
- Jede Verschiebung wird in `video_sortierer_log.jsonl` protokolliert. Darüber funktioniert `--rueckgaengig`.
