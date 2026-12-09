"""Tests für das Einlesen der Excel-Datei (Requirements 2 und 3)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import openpyxl
import pytest

from serienbrief_tk import excel
from serienbrief_tk.excel import (
    DoppelteSpalten,
    ExcelGesperrt,
    ExcelNichtLesbar,
    KeineDatensaetze,
    lese_blaetter,
    lese_tabelle,
)

from tests.conftest import BEISPIEL_XLSX


def _schreibe(pfad: Path, zeilen: list[list], blatt: str = "Tabelle1") -> Path:
    mappe = openpyxl.Workbook()
    ws = mappe.active
    ws.title = blatt
    for zeile in zeilen:
        ws.append(zeile)
    mappe.save(pfad)
    return pfad


def test_blaetter_in_reihenfolge(tmp_path: Path) -> None:
    pfad = tmp_path / "a.xlsx"
    mappe = openpyxl.Workbook()
    mappe.active.title = "Erste"
    mappe.create_sheet("Zweite")
    mappe.save(pfad)
    assert lese_blaetter(pfad) == ["Erste", "Zweite"]


def test_kopfzeile_1_mit_leerzeilen_und_bereinigten_namen(tmp_path: Path) -> None:
    pfad = _schreibe(
        tmp_path / "a.xlsx",
        [
            [" VORNAME ", "NACHNAME "],
            ["Anna", "Muster"],
            [None, None],
            ["", "   "],
            ["Bert", None],
        ],
    )
    tabelle = lese_tabelle(pfad, "Tabelle1", kopfzeile=1)
    assert tabelle.spalten == ["VORNAME", "NACHNAME"]
    assert [d.excel_zeile for d in tabelle.datensaetze] == [2, 5]
    assert tabelle.datensaetze[0].werte == {"VORNAME": "Anna", "NACHNAME": "Muster"}
    assert tabelle.datensaetze[1].werte == {"VORNAME": "Bert", "NACHNAME": None}


def test_kopfzeile_3_ueberspringt_die_ersten_zeilen(tmp_path: Path) -> None:
    pfad = _schreibe(
        tmp_path / "a.xlsx",
        [
            ["Bericht"],
            ["Stand 2025"],
            ["NAME", "ORT"],
            ["Muster", "Basel"],
        ],
    )
    tabelle = lese_tabelle(pfad, "Tabelle1", kopfzeile=3)
    assert tabelle.kopfzeile == 3
    assert tabelle.spalten == ["NAME", "ORT"]
    assert tabelle.datensaetze[0].excel_zeile == 4
    assert tabelle.datensaetze[0].werte == {"NAME": "Muster", "ORT": "Basel"}


def test_datum_bleibt_datum_und_zahl_bleibt_zahl(tmp_path: Path) -> None:
    pfad = _schreibe(
        tmp_path / "a.xlsx",
        [["GEBURTSTAG", "BETRAG"], [date(1960, 3, 7), 12.5]],
    )
    werte = lese_tabelle(pfad, "Tabelle1").datensaetze[0].werte
    assert werte["GEBURTSTAG"] == date(1960, 3, 7)
    assert isinstance(werte["BETRAG"], float)
    assert werte["BETRAG"] == 12.5


def test_text_mit_leerzeichen_bleibt_unveraendert(tmp_path: Path) -> None:
    pfad = _schreibe(tmp_path / "a.xlsx", [["A"], ["  Text mit Rand  "]])
    assert lese_tabelle(pfad, "Tabelle1").datensaetze[0].werte["A"] == "  Text mit Rand  "


def test_doppelte_spaltennamen_nennen_alle_dubletten(tmp_path: Path) -> None:
    pfad = _schreibe(
        tmp_path / "a.xlsx",
        [["ANREDE", "ANREDE ", "ORT", "ORT"], ["Herr", "Frau", "Basel", "Bern"]],
    )
    with pytest.raises(DoppelteSpalten) as fehler:
        lese_tabelle(pfad, "Tabelle1")
    assert fehler.value.namen == ["ANREDE", "ORT"]


def test_blatt_ohne_datensaetze(tmp_path: Path) -> None:
    pfad = _schreibe(tmp_path / "a.xlsx", [["NAME"], [None]])
    with pytest.raises(KeineDatensaetze) as fehler:
        lese_tabelle(pfad, "Tabelle1")
    assert str(fehler.value) == "Keine Datensätze gefunden"


def test_formelzelle_ohne_gespeicherten_wert_ist_leer(tmp_path: Path) -> None:
    pfad = tmp_path / "a.xlsx"
    mappe = openpyxl.Workbook()
    ws = mappe.active
    ws.title = "Tabelle1"
    ws.append(["A", "B"])
    ws.append(["Eins", "=1+1"])
    mappe.save(pfad)
    tabelle = lese_tabelle(pfad, "Tabelle1")
    assert tabelle.datensaetze[0].werte["B"] is None


def test_keine_xlsx_datei(tmp_path: Path) -> None:
    pfad = tmp_path / "kaputt.xlsx"
    pfad.write_text("das ist kein Excel", encoding="utf-8")
    with pytest.raises(ExcelNichtLesbar) as fehler:
        lese_tabelle(pfad, "Tabelle1")
    assert "kaputt.xlsx" in str(fehler.value)


def test_gesperrte_datei_meldet_schliessen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pfad = _schreibe(tmp_path / "a.xlsx", [["A"], ["x"]])

    def gesperrt(*_args, **_kwargs):
        raise PermissionError("gesperrt")

    monkeypatch.setattr(excel.openpyxl, "load_workbook", gesperrt)
    with pytest.raises(ExcelGesperrt) as fehler:
        lese_blaetter(pfad)
    assert "schließen" in str(fehler.value)


def test_defekter_blattinhalt_wird_als_nicht_lesbar_gemeldet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fehler beim Iterieren über die Zeilen werden als ExcelFehler gemeldet, nicht als rohe Exception (P1.6)."""
    pfad = _schreibe(tmp_path / "a.xlsx", [["A"], ["x"]])

    class _DefektesBlatt:
        def iter_rows(self, values_only: bool = True):
            raise ValueError("defekte Zelle")

    class _Mappe:
        sheetnames = ["Tabelle1"]

        def __getitem__(self, name: str) -> _DefektesBlatt:
            return _DefektesBlatt()

        def close(self) -> None:
            pass

    monkeypatch.setattr(excel.openpyxl, "load_workbook", lambda *_a, **_k: _Mappe())
    with pytest.raises(ExcelNichtLesbar) as fehler:
        lese_tabelle(pfad, "Tabelle1")
    assert "ValueError" in str(fehler.value)


def test_referenzdatei_wird_nur_gelesen(sha256_von) -> None:
    """Die Referenzdatei liest sich ohne Fehler und bleibt unverändert."""
    if not BEISPIEL_XLSX.exists():
        pytest.skip("Beispiel-Excel fehlt")
    vorher = sha256_von(BEISPIEL_XLSX)
    blaetter = lese_blaetter(BEISPIEL_XLSX)
    tabelle = lese_tabelle(BEISPIEL_XLSX, blaetter[0], kopfzeile=1)
    assert len(tabelle.datensaetze) == 79
    assert sha256_von(BEISPIEL_XLSX) == vorher
