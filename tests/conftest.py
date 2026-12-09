"""Gemeinsame Fixtures für die Tk-Tests.

Die Attrappe `FakeUebersetzer` erfüllt die Schnittstelle `Uebersetzer` aus
`serienbrief_tk.lauf`: (tex, arbeitsordner, timeout) -> Lauf.
"""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pytest

TK_ROOT = Path(__file__).resolve().parents[1]
PROJEKT_ROOT = TK_ROOT.parent
BEISPIEL_TEX = TK_ROOT / "input" / "anschreiben.tex"
BEISPIEL_XLSX = TK_ROOT / "input" / "testdaten.xlsx"


@dataclass
class FakeUebersetzer:
    """Ersatz für pdflatex.

    `ergebnisse` legt je Aufruf fest: "erfolg", "fehler" oder "zeit".
    Der letzte Eintrag gilt für alle weiteren Aufrufe.
    """

    ergebnisse: list[str] = field(default_factory=lambda: ["erfolg"])
    aufrufe: list[Path] = field(default_factory=list)
    log: str = "Output written"  # Logtext bei erfolgreichem Lauf, z. B. eine Rerun-Warnung

    def __call__(self, tex: Path, arbeitsordner: Path, timeout: float):
        from serienbrief_tk.lauf import Lauf

        self.aufrufe.append(Path(tex))
        index = min(len(self.aufrufe), len(self.ergebnisse)) - 1
        ergebnis = self.ergebnisse[index]
        if ergebnis == "erfolg":
            (Path(arbeitsordner) / f"{Path(tex).stem}.pdf").write_bytes(b"%PDF-fake")
            return Lauf(exit_code=0, zeitueberschritten=False, log=self.log)
        if ergebnis == "zeit":
            return Lauf(exit_code=None, zeitueberschritten=True, log="läuft noch")
        return Lauf(exit_code=1, zeitueberschritten=False, log="! Undefined control sequence.")


@pytest.fixture
def fake_uebersetzer() -> FakeUebersetzer:
    """Ersatz für pdflatex. Standard: jeder Aufruf gelingt."""
    return FakeUebersetzer()


@pytest.fixture
def arbeitskopie_beispiel(tmp_path: Path) -> Path:
    """Kopie der Kassenvorlage in einem Temp-Ordner. Das Original bleibt unberührt."""
    ziel = tmp_path / BEISPIEL_TEX.name
    shutil.copyfile(BEISPIEL_TEX, ziel)
    return ziel


def _sha256(pfad: Path) -> str:
    return hashlib.sha256(Path(pfad).read_bytes()).hexdigest()


@pytest.fixture
def sha256_von():
    """Liefert eine Funktion, die den SHA-256-Wert einer Datei berechnet."""
    return _sha256
