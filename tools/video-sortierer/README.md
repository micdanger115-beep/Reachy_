# Video-Sortierer (lokale KI)

Durchsucht deinen Download-Ordner nach Videos, lässt eine lokale KI ein paar Standbilder
jedes Videos anschauen und verschiebt die Videos in passende Unterordner
(z. B. `Downloads/Gaming`, `Downloads/Tutorials`).

Alles läuft auf deinem Rechner. Es wird nichts ins Internet hochgeladen.

## Einmalige Einrichtung

1. **Python 3.9+** installieren (unter Windows bei der Installation „Add to PATH“ anhaken).
2. **ffmpeg** installieren:
   - Windows: `winget install ffmpeg`
   - macOS: `brew install ffmpeg`
   - Linux: `sudo apt install ffmpeg`
3. **Ollama** installieren: https://ollama.com/download
4. Ein Vision-Modell laden (ca. 6 GB):

   ```bash
   ollama pull qwen2.5vl:7b
   ```

   Bei wenig Grafikspeicher oder RAM geht auch ein kleineres Modell, z. B. `qwen2.5vl:3b`
   (dann beim Start `--modell qwen2.5vl:3b` angeben).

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
| `--kategorien "Filme,Serien,Kinder"` | eigene Kategorien statt der Standardliste |
| `--modell NAME` | anderes Ollama-Modell |
| `--bilder 5` | mehr Standbilder pro Video (genauer, aber langsamer) |
| `--rekursiv` | auch Unterordner durchsuchen |

Standardkategorien: Filme, Serien, Musikvideos, Tutorials, Bildschirmaufnahmen, Gaming,
Sport, Natur und Tiere, Familie und Privat, Nachrichten und Doku, Sonstiges.

## Hinweise

- Jede Verschiebung wird in `video_sortierer_log.jsonl` im Zielordner protokolliert.
  Darüber funktioniert `--rueckgaengig`.
- Gleichnamige Dateien werden nicht überschrieben, sondern bekommen `(1)`, `(2)` usw.
- Unfertige Downloads (`.part`, `.crdownload`) werden ignoriert.
- Die KI kann sich irren. Darum immer erst den Probelauf anschauen.
