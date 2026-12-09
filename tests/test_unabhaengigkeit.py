"""Prüft, dass die Tk-Variante unabhängig von Streamlit und `core/` bleibt.

Requirements 20.1 und 20.5: kein Import aus `core`, `app`, `streamlit` oder `fitz`,
und PyMuPDF (AGPL) steht in keiner Abhängigkeitsdatei.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

TK_ROOT = Path(__file__).resolve().parents[1]
PAKET = TK_ROOT / "serienbrief_tk"
VERBOTENE_MODULE = {"core", "app", "streamlit", "fitz"}
VERBOTENE_PAKETE = {"pymupdf", "fitz"}
ABHAENGIGKEITSDATEIEN = [
    TK_ROOT / "requirements-tk.txt",
    TK_ROOT / "requirements-tk-dev.txt",
]


def _importierte_module(pfad: Path) -> set[str]:
    baum = ast.parse(pfad.read_text(encoding="utf-8"), filename=str(pfad))
    namen: set[str] = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            namen.update(alias.name for alias in knoten.names)
        elif isinstance(knoten, ast.ImportFrom) and knoten.module and knoten.level == 0:
            namen.add(knoten.module)
    return namen


@pytest.mark.parametrize("datei", sorted(PAKET.rglob("*.py")), ids=lambda p: str(p.relative_to(TK_ROOT)))
def test_kein_verbotener_import(datei: Path) -> None:
    verletzt = sorted(
        name
        for name in _importierte_module(datei)
        if name.split(".")[0] in VERBOTENE_MODULE
    )
    assert not verletzt, f"{datei.name} importiert verbotene Module: {verletzt}"


@pytest.mark.parametrize("datei", ABHAENGIGKEITSDATEIEN, ids=lambda p: p.name)
def test_kein_pymupdf_in_abhaengigkeiten(datei: Path) -> None:
    for zeile in datei.read_text(encoding="utf-8").splitlines():
        paket = zeile.split("#")[0].strip().lower()
        if not paket or paket.startswith("-"):
            continue
        name = paket.split("==")[0].split(">=")[0].split("<")[0].split("[")[0].strip()
        assert name not in VERBOTENE_PAKETE, f"{datei.name} enthält {name} (AGPL)"


@pytest.mark.parametrize(
    "datei",
    [d for d in sorted(PAKET.rglob("*.py")) if "gui" not in d.relative_to(PAKET).parts],
    ids=lambda p: str(p.relative_to(TK_ROOT)),
)
def test_logik_ohne_tkinter(datei: Path) -> None:
    """Requirement 1.5 und Architektur: nur gui/ darf Tkinter importieren."""
    assert "tkinter" not in {n.split(".")[0] for n in _importierte_module(datei)}
