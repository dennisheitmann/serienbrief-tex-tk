"""Atomares Schreiben: erst in eine temporäre Datei, dann ersetzen (Requirement 17, 18)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Callable


def atomar(ziel: Path, schreibe: Callable[[Path], None]) -> None:
    """Schreibt in eine temporäre Datei im Zielordner und ersetzt das Ziel erst nach Erfolg.

    Bei einem Fehler bleibt das bestehende Ziel unverändert, die temporäre Datei wird gelöscht.
    """
    ziel = Path(ziel)
    temp = ziel.parent / f".tmp_{uuid.uuid4().hex}_{ziel.name}"
    try:
        schreibe(temp)
        os.replace(temp, ziel)
    finally:
        if temp.exists():
            temp.unlink()