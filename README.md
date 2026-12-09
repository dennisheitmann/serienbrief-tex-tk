# Serienbrief-TK

Eine Oberfläche mit Tkinter, die aus einer LaTeX-Vorlage (`.tex`) und einer Excel-Datei (`.xlsx`) Briefe als PDF erzeugt.

## Voraussetzungen

- **pdflatex** muss installiert sein. Empfohlen: MiKTeX. Die Suche läuft in dieser Reihenfolge:
  1. Umgebungsvariable `PDFLATEX_PFAD` (vollständiger Pfad zu `pdflatex.exe`)
  2. Der Pfad, den die Schaltfläche „pdflatex-Pfad angeben“ in Schritt 1 gespeichert hat
  3. Ordner im `PATH`
  4. Standardordner von MiKTeX unter `%LOCALAPPDATA%` und `%ProgramFiles%`
- Für den Build: Python 3.11 oder neuer.

Wird pdflatex nicht gefunden, zeigt Schritt 1 einen Hinweis. Über „pdflatex-Pfad angeben“ kann die Datei `pdflatex.exe` direkt gewählt werden. Der Pfad landet in `%APPDATA%\serienbrief-tk\einstellungen.json`.

## Starten unter Linux

```bash
cd tk
chmod +x start.sh    # nur beim ersten Mal
./start.sh           # oder: bash start.sh
```

Das Skript legt `tk/.venv` an, installiert `requirements-tk.txt` und startet die App. Es braucht Python 3.11 oder neuer mit Tkinter. Unter Debian/Ubuntu: `sudo apt install python3-venv python3-tk`. Außerdem braucht es eine Desktop-Sitzung. pdflatex installiert man z. B. mit `sudo apt install texlive-latex-base texlive-latex-extra`.

Eine `.venv`, die unter Windows angelegt wurde, passt nicht zu Linux. Das Skript meldet das und verlangt, den Ordner `tk/.venv` zu löschen.

## Starten aus dem Quelltext

```powershell
cd tk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-tk-dev.txt
.\.venv\Scripts\python.exe -m serienbrief_tk
```

## Ablauf in der Oberfläche

1. **Vorlage**: `.tex`-Datei wählen. Nachbardateien wie Bilder daneben hinzufügen. Sie werden flach in den Arbeitsordner kopiert. Verweise mit Unterordner wie `bilder/foto.png` finden die Datei nicht. Schritt 1 zeigt dafür einen Hinweis, ebenso für fehlende Nachbardateien und abgelehnte Nachbar-`.tex`-Dateien.
2. **Excel**: Datei, Tabellenblatt und Kopfzeile wählen. Die Vorschau zeigt die ersten 10 Datensätze. Doppelte Spaltennamen sperren diesen Schritt.
3. **Zuordnung**: Jeder markierte Platzhalter braucht eine Spalte oder die Entscheidung „Platzhalter entfernen“. Erkannt werden nur die Formen `(NAME)` und `$<$NAME$>$`. Beide sind vormarkiert. Andere Klammern wie `[NAME]`, `{NAME}` oder `<NAME>` sind keine Platzhalter.
4. **Prüfung**: Datensätze per Zeilen oder Filter auswählen. Ausgabe als ein PDF oder als ZIP. Der Prüfbericht zeigt Sperren und Warnungen. Sperren verhindern den Lauf.
5. **Vorschau**: Ein Datensatz wird übersetzt. Die ersten fünf Seiten erscheinen als Bilder.
6. **Lauf**: Ausgabeordner wählen und starten. Die Option „Zweiten pdflatex-Lauf“ berechnet Verweise und Inhaltsverzeichnis neu. Ohne diese Option warnt das Protokoll, wenn pdflatex eine Neuberechnung verlangt. Der Lauf schreibt ein Protokoll (`protokoll_JJJJMMTT_HHMMSS.csv`, UTF-8 mit BOM, Semikolon).

## Sicherheit der Vorlage

Die Vorlage gilt als nicht vertrauenswürdig. Vor jedem Brief prüft die App den Quelltext:

- `\write18` (und Varianten mit Leerraum oder Zeilenumbruch) wird abgelehnt.
- `\input`, `\include`, `\includegraphics`, `\openin` und `\openout` mit absoluten Pfaden, `..`, Laufwerksbuchstaben oder `~` werden abgelehnt.

pdflatex läuft mit `-no-shell-escape`. Die Excel-Datei und die Vorlage werden nie verändert.

## Build der .exe

```powershell
powershell -ExecutionPolicy Bypass -File tk\build_exe.ps1
```

Das Ergebnis liegt in `tk\dist\serienbrief-tk.exe`. Die Datei ist eine Einzeldatei ohne Konsolenfenster. pdflatex ist nicht enthalten. Das Skript blendet MiKTeX-Einträge aus dem PATH aus, damit PyInstaller keine DLLs aus dem MiKTeX-Ordner aufnimmt.

## Aufräumen

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tk\aufraeumen.ps1                # Trockenlauf, löscht nichts
powershell -NoProfile -ExecutionPolicy Bypass -File tk\aufraeumen.ps1 -Ausfuehren    # löscht .venv, build, .pytest_cache, __pycache__
powershell -NoProfile -ExecutionPolicy Bypass -File tk\aufraeumen.ps1 -Ausfuehren -MitExe   # zusätzlich dist\ mit der .exe
```

Das Skript löscht nur innerhalb von `tk/`. Quellcode, Tests, Requirements und Build-Skripte bleiben.

## Tests

```powershell
cd tk
.\.venv\Scripts\python.exe -m pytest tests                # ohne pdflatex
.\.venv\Scripts\python.exe -m pytest tests -m latex       # mit echtem pdflatex
```

Tests mit der Markierung `latex` werden übersprungen, wenn pdflatex fehlt.

## Lizenzen

| Paket | Lizenz | Zweck |
|---|---|---|
| openpyxl | MIT | Excel lesen |
| pypdf | BSD | PDFs zusammenführen |
| pypdfium2 | Apache-2.0 / BSD-3-Clause | Vorschau als PNG rendern |
| pytest | MIT | Tests (nur Entwicklung) |
| hypothesis | MPL-2.0 | Property-Tests (nur Entwicklung) |
| PyInstaller | GPL mit Ausnahme für Programme (Bootloader) | Build der .exe (nur Build) |

PyMuPDF (AGPL) wird nicht verwendet. Ein Test prüft das.

## Bekannte Grenzen

- pdflatex läuft pro Brief standardmäßig einmal. Verweise und Inhaltsverzeichnisse können dann veraltet sein. Das Protokoll warnt in diesem Fall. Der zweite Lauf ist optional.
- Während eines Laufs reagiert das Fenster nur zwischen den Briefen. Der Lauf läuft im Hauptthread.
