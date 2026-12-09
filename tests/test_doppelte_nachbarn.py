"""Tests für die Dublettenprüfung der Nachbardateien (P2.4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from serienbrief_tk.sicherheit import doppelte_nachbarnamen


def test_gleichnamige_nachbarn_werden_gemeldet(tmp_path: Path) -> None:
    a = tmp_path / "a" / "logo.png"
    b = tmp_path / "b" / "logo.png"
    meldungen = doppelte_nachbarnamen([a, b])
    assert len(meldungen) == 1
    assert "logo.png" in meldungen[0]


@pytest.mark.parametrize(("erster", "zweiter"), [("Logo.png", "logo.PNG"), ("x.tex", "X.tex")])
def test_dublette_ignoriert_gross_und_kleinschreibung(tmp_path: Path, erster: str, zweiter: str) -> None:
    meldungen = doppelte_nachbarnamen([tmp_path / erster, tmp_path / zweiter])
    assert len(meldungen) == 1


def test_verschiedene_namen_sind_erlaubt(tmp_path: Path) -> None:
    assert doppelte_nachbarnamen([tmp_path / "a.png", tmp_path / "b.png"]) == []