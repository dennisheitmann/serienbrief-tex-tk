"""Python-Attrappe, die anstelle von pdflatex gestartet wird.

Sie protokolliert Argumente, Startverzeichnis und den Inhalt von stdin in `aufruf.json`
im Arbeitsordner. Das Verhalten steuert die Umgebungsvariable ATTRAPPE_MODUS:
  erfolg (Standard): schreibt <stem>.pdf und endet mit 0
  fehler:            endet mit 1
  schlafen:          wartet länger als das Zeitlimit des Tests
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def main() -> int:
    arbeitsordner = Path.cwd()
    stdin_inhalt = sys.stdin.read()
    (arbeitsordner / "aufruf.json").write_text(
        json.dumps(
            {"argv": sys.argv[1:], "cwd": str(arbeitsordner), "stdin": stdin_inhalt},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print("LOG-AUSGABE der Attrappe")
    modus = os.environ.get("ATTRAPPE_MODUS", "erfolg")
    if modus == "schlafen":
        time.sleep(60)
        return 0
    if modus == "fehler":
        print("! Attrappe: Fehler")
        return 1
    tex = Path(sys.argv[-1])
    (arbeitsordner / f"{tex.stem}.pdf").write_bytes(b"%PDF-1.4 attrappe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
