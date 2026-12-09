#!/usr/bin/env bash
# Startskript der Tk-Variante (Serienbrief-TK) für Linux.
# Aufruf: chmod +x start.sh && ./start.sh   (oder: bash start.sh)
set -euo pipefail

MIN_MAJOR=3
MIN_MINOR=11

fehler() {
    echo "FEHLER: $*" >&2
    exit 1
}

# In den Ordner tk/ wechseln (der Pfad darf Leerzeichen enthalten).
SKRIPT_PFAD="${BASH_SOURCE[0]}"
TK_ORDNER="$(cd -- "$(dirname -- "$SKRIPT_PFAD")" && pwd)"
cd -- "$TK_ORDNER"

VENV_PYTHON=".venv/bin/python"

# Prüft, ob der Interpreter ($1) mindestens Python 3.11 ist.
version_ok() {
    "$1" -c "import sys; sys.exit(0 if sys.version_info >= ($MIN_MAJOR, $MIN_MINOR) else 1)" \
        >/dev/null 2>&1
}

# 1. Grafische Oberfläche prüfen. Tkinter und eine Anzeige sind Voraussetzung.
if [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then
    fehler "Keine grafische Anzeige gefunden (DISPLAY und WAYLAND_DISPLAY sind leer). Das Skript muss in einer Desktop-Sitzung laufen."
fi

# 2. Python prüfen und .venv nur bei Bedarf anlegen.
if [ ! -e .venv ]; then
    command -v python3 >/dev/null 2>&1 \
        || fehler "python3 wurde nicht gefunden. Bitte Python $MIN_MAJOR.$MIN_MINOR oder höher installieren."
    version_ok python3 \
        || fehler "Python $MIN_MAJOR.$MIN_MINOR oder höher ist erforderlich. Gefunden: $(python3 --version 2>&1)"
    echo "Lege virtuelle Umgebung tk/.venv an ..."
    if ! python3 -m venv .venv; then
        rm -rf -- .venv
        fehler "Die virtuelle Umgebung konnte nicht angelegt werden. Unter Debian/Ubuntu hilft: sudo apt install python3-venv"
    fi
fi

if [ ! -x "$VENV_PYTHON" ]; then
    fehler "Die vorhandene Umgebung .venv enthält keinen Linux-Interpreter ($VENV_PYTHON). Vermutlich wurde sie unter Windows angelegt. Bitte den Ordner tk/.venv löschen und das Skript erneut starten."
fi
version_ok "$VENV_PYTHON" \
    || fehler "Die Umgebung .venv verwendet eine Python-Version unter $MIN_MAJOR.$MIN_MINOR. Bitte den Ordner tk/.venv löschen und das Skript erneut starten."

# 3. Pakete installieren. Nur die Laufzeitpakete, keine Entwicklungswerkzeuge.
echo "Installiere Pakete aus requirements-tk.txt ..."
if ! "$VENV_PYTHON" -m pip install -r requirements-tk.txt; then
    fehler "Die Installation der Pakete ist fehlgeschlagen. Die App wird nicht gestartet. Bitte Internetverbindung und Meldungen oben prüfen."
fi

# 4. Tkinter prüfen. Die Python-Pakete liefern es nicht mit.
if ! "$VENV_PYTHON" -c "import tkinter" >/dev/null 2>&1; then
    fehler "Das Modul tkinter fehlt. Unter Debian/Ubuntu hilft: sudo apt install python3-tk (danach .venv löschen und das Skript erneut starten)."
fi

# 5. pdflatex suchen (nur Hinweis, die App startet trotzdem). Die App sucht selbst über
# PDFLATEX_PFAD, PATH und den gespeicherten Pfad. Ohne pdflatex bleibt die Vorschau gesperrt.
if ! command -v pdflatex >/dev/null 2>&1 && [ -z "${PDFLATEX_PFAD:-}" ]; then
    echo "HINWEIS: pdflatex wurde nicht gefunden. Die Briefe können dann nicht erzeugt werden." >&2
    echo "         Installation z. B. mit: sudo apt install texlive-latex-base texlive-latex-extra" >&2
    echo "         Oder Pfad über die Umgebungsvariable PDFLATEX_PFAD setzen. Die App fragt auch im Schritt Vorlage." >&2
fi

# 6. App starten.
echo "Starte Serienbrief-TK ..."
exec "$VENV_PYTHON" -m serienbrief_tk
