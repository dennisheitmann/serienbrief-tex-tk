"""Tests für die Fehlerpfade des Laufs (Planung P1.2): Arbeitsordner und Nachbardateien."""

from __future__ import annotations

from pathlib import Path

from serienbrief_tk.excel import Datensatz
from serienbrief_tk.lauf import Lauf, fuehre_lauf_aus
from serienbrief_tk.platzhalter import Fundstelle, Kandidat
from serienbrief_tk.zuordnung import Entscheidung


class _NieAufgerufen:
    def __init__(self) -> None:
        self.aufrufe = 0

    def __call__(self, tex: Path, arbeitsordner: Path, timeout: float) -> Lauf:
        self.aufrufe += 1
        return Lauf(exit_code=1, zeitueberschritten=False, log="")


def _lauf(tmp_path: Path, uebersetzer, nachbarn, basis: Path):
    kandidat = Kandidat("NAME", [Fundstelle(0, 1, "rund", 1)], True)
    return fuehre_lauf_aus(
        vorlage="(NAME)",
        nachbarn=nachbarn,
        kandidaten=[kandidat],
        entscheidungen={"NAME": Entscheidung("NAME", "entfernen")},
        datensaetze=[Datensatz(2, {}), Datensatz(3, {})],
        dateinamen=["a", "b"],
        hinweise_je_zeile={},
        uebersetzer=uebersetzer,
        basis=basis,
    )


def test_nicht_kopierbare_nachbardatei_meldet_alle_briefe(tmp_path: Path) -> None:
    fehlend = tmp_path / "fehlt.png"  # existiert nicht, copy2 wirft OSError
    uebersetzer = _NieAufgerufen()
    ergebnis = _lauf(tmp_path, uebersetzer, [fehlend], tmp_path / "temp")
    assert [b.status for b in ergebnis.briefe] == ["fehlgeschlagen", "fehlgeschlagen"]
    assert "kopiert" in ergebnis.briefe[0].hinweise[0]
    assert uebersetzer.aufrufe == 0


def test_nicht_anlegbarer_arbeitsordner_meldet_alle_briefe(tmp_path: Path) -> None:
    datei = tmp_path / "basis_ist_datei"
    datei.write_text("x", encoding="utf-8")  # mkdir auf einem Dateipfad wirft OSError
    uebersetzer = _NieAufgerufen()
    ergebnis = _lauf(tmp_path, uebersetzer, [], datei)
    assert [b.status for b in ergebnis.briefe] == ["fehlgeschlagen", "fehlgeschlagen"]
    assert "Arbeitsordner" in ergebnis.briefe[0].hinweise[0]
    assert uebersetzer.aufrufe == 0
