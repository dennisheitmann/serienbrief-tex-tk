"""Tests für pdflatex-Suche, Einstellungen, Protokoll und Ausgabe (Requirements 14, 17, 18)."""

from __future__ import annotations

import csv
import json
import zipfile
from datetime import datetime
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pypdf import PdfReader, PdfWriter

from serienbrief_tk.ausgabe import (
    AusgabeFehler,
    fuehre_pdf_zusammen,
    pruefe_ausgabeordner,
    pruefe_ziel,
    schreibe_zip,
)
from serienbrief_tk.einstellungen import (
    Einstellungen,
    finde_pdflatex,
    lade,
    pfad_akzeptieren,
    speichere,
    standardpfad,
)
from serienbrief_tk.protokoll import KOPFZEILE, BriefStatus, schreibe_protokoll


def _pdf(pfad: Path, seiten: int) -> Path:
    schreiber = PdfWriter()
    for _ in range(seiten):
        schreiber.add_blank_page(width=72, height=72)
    with pfad.open("wb") as datei:
        schreiber.write(datei)
    return pfad


# --- pdflatex-Suche ----------------------------------------------------------


def _programm(ordner: Path, name: str = "pdflatex.exe") -> Path:
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / name
    pfad.write_bytes(b"MZ")
    return pfad


def test_pdflatex_pfad_hat_vorrang(tmp_path: Path) -> None:
    angegeben = _programm(tmp_path / "a")
    im_path = _programm(tmp_path / "b")
    ergebnis = finde_pdflatex({"PDFLATEX_PFAD": str(angegeben), "PATH": str(tmp_path / "b")})
    assert ergebnis.pfad == angegeben
    assert im_path.exists()


def test_ungueltiger_pdflatex_pfad_gibt_hinweis_und_sucht_weiter(tmp_path: Path) -> None:
    im_path = _programm(tmp_path / "b")
    ergebnis = finde_pdflatex(
        {"PDFLATEX_PFAD": str(tmp_path / "nicht_da.exe"), "PATH": str(tmp_path / "b")}
    )
    assert ergebnis.pfad == im_path
    assert any("PDFLATEX_PFAD" in h for h in ergebnis.hinweise)


def test_path_vor_miktex_standardort(tmp_path: Path) -> None:
    im_path = _programm(tmp_path / "path")
    _programm(tmp_path / "local" / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64")
    ergebnis = finde_pdflatex({"PATH": str(tmp_path / "path"), "LOCALAPPDATA": str(tmp_path / "local")})
    assert ergebnis.pfad == im_path


def test_miktex_standardort_wird_gefunden(tmp_path: Path) -> None:
    ort = _programm(tmp_path / "local" / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64")
    ergebnis = finde_pdflatex({"LOCALAPPDATA": str(tmp_path / "local"), "PATH": ""})
    assert ergebnis.pfad == ort


def test_gespeicherter_pfad_hat_vorrang_vor_path(tmp_path: Path) -> None:
    gespeichert = _programm(tmp_path / "gespeichert")
    _programm(tmp_path / "path")
    ergebnis = finde_pdflatex({"PATH": str(tmp_path / "path")}, gespeicherter_pfad=str(gespeichert))
    assert ergebnis.pfad == gespeichert


def test_pdflatex_pfad_vor_gespeichertem_pfad(tmp_path: Path) -> None:
    gespeichert = _programm(tmp_path / "gespeichert")
    angegeben = _programm(tmp_path / "angegeben")
    ergebnis = finde_pdflatex({"PDFLATEX_PFAD": str(angegeben)}, gespeicherter_pfad=str(gespeichert))
    assert ergebnis.pfad == angegeben


def test_gespeicherter_pfad_wird_verwendet_wenn_sonst_nichts_gefunden(tmp_path: Path) -> None:
    gespeichert = _programm(tmp_path / "gespeichert")
    ergebnis = finde_pdflatex({"PATH": ""}, gespeicherter_pfad=str(gespeichert))
    assert ergebnis.pfad == gespeichert


def test_kein_treffer_gibt_hinweis(tmp_path: Path) -> None:
    ergebnis = finde_pdflatex({"PATH": str(tmp_path)})
    assert ergebnis.pfad is None
    assert any("MiKTeX" in h for h in ergebnis.hinweise)


def test_pfad_akzeptieren_nur_pdflatex_namen(tmp_path: Path) -> None:
    gueltig = _programm(tmp_path, "PDFLATEX.EXE")
    falsch = _programm(tmp_path, "notepad.exe")
    assert pfad_akzeptieren(gueltig)
    assert not pfad_akzeptieren(falsch)
    assert not pfad_akzeptieren(tmp_path / "fehlt" / "pdflatex.exe")


# --- Einstellungsdatei -------------------------------------------------------


def test_einstellungen_speichern_und_lesen(tmp_path: Path) -> None:
    pfad = tmp_path / "x" / "einstellungen.json"
    speichere(Einstellungen(pdflatex_pfad="C:/tex/pdflatex.exe"), pfad)
    einstellungen, hinweis = lade(pfad)
    assert einstellungen.pdflatex_pfad == "C:/tex/pdflatex.exe"
    assert hinweis is None
    assert json.loads(pfad.read_text(encoding="utf-8")) == {"pdflatex_pfad": "C:/tex/pdflatex.exe"}


def test_fehlende_einstellungsdatei_ist_leer_ohne_hinweis(tmp_path: Path) -> None:
    einstellungen, hinweis = lade(tmp_path / "fehlt.json")
    assert einstellungen == Einstellungen()
    assert hinweis is None


def test_defekte_einstellungsdatei_gibt_hinweis(tmp_path: Path) -> None:
    pfad = tmp_path / "defekt.json"
    pfad.write_text("{kaputt", encoding="utf-8")
    einstellungen, hinweis = lade(pfad)
    assert einstellungen == Einstellungen()
    assert hinweis and "Standardwerte" in hinweis


def test_schreibfehler_wird_gemeldet_statt_geworfen(tmp_path: Path) -> None:
    datei = tmp_path / "datei"
    datei.write_text("x", encoding="utf-8")  # Unterordner unter einer Datei ist nicht anlegbar
    meldung = speichere(Einstellungen(pdflatex_pfad="C:/x/pdflatex.exe"), datei / "einstellungen.json")
    assert meldung is not None
    assert "nicht gespeichert" in meldung


def test_standardpfad_liegt_unter_appdata(tmp_path: Path) -> None:
    assert standardpfad({"APPDATA": str(tmp_path)}) == tmp_path / "serienbrief-tk" / "einstellungen.json"


# --- Protokoll ---------------------------------------------------------------


def test_protokoll_format(tmp_path: Path) -> None:
    ergebnisse = [
        BriefStatus(2, "Anna.pdf", "erfolgreich"),
        BriefStatus(3, "Bert.pdf", "erfolgreich mit Warnung", ["Leerer Wert; zweiter Teil"]),
        BriefStatus(4, None, "fehlgeschlagen", ["Zeile 1\nZeile 2"]),
    ]
    pfad = schreibe_protokoll(ergebnisse, tmp_path, jetzt=datetime(2026, 1, 15, 9, 30, 5))
    assert pfad.name == "protokoll_20260115_093005.csv"
    roh = pfad.read_bytes()
    assert roh.startswith(b"\xef\xbb\xbf")
    with pfad.open(encoding="utf-8-sig", newline="") as datei:
        zeilen = list(csv.reader(datei, delimiter=";"))
    assert zeilen[0] == KOPFZEILE
    assert zeilen[1] == ["2", "Anna.pdf", "erfolgreich", ""]
    assert zeilen[2] == ["3", "Bert.pdf", "erfolgreich mit Warnung", "Leerer Wert; zweiter Teil"]
    assert zeilen[3] == ["4", "", "fehlgeschlagen", "Zeile 1\nZeile 2"]


def test_unbekannter_status_ist_ungueltig() -> None:
    with pytest.raises(ValueError):
        BriefStatus(2, None, "vielleicht")


def test_formeln_in_protokoll_werden_neutralisiert(tmp_path: Path) -> None:
    ergebnisse = [
        BriefStatus(2, '=HYPERLINK("http://x")', "erfolgreich", ["=1+1", "normal"]),
    ]
    pfad = schreibe_protokoll(ergebnisse, tmp_path, jetzt=datetime(2026, 1, 1))
    with pfad.open(encoding="utf-8-sig", newline="") as datei:
        zeilen = list(csv.reader(datei, delimiter=";"))
    assert zeilen[1][1] == '\'=HYPERLINK("http://x")'
    assert zeilen[1][3] == "'=1+1; normal"


# Feature: serienbrief-tk, Property 13: Protokoll ist vollständig
@settings(max_examples=100, deadline=None)
@given(st.lists(st.tuples(st.integers(min_value=2, max_value=999), st.sampled_from(["erfolgreich", "erfolgreich mit Warnung", "fehlgeschlagen"])), min_size=1, max_size=8))
def test_property_protokoll_ist_vollstaendig(eintraege: list[tuple[int, str]]) -> None:
    import tempfile

    ergebnisse = [BriefStatus(zeile, f"b{zeile}.pdf", status) for zeile, status in eintraege]
    with tempfile.TemporaryDirectory() as ordner:
        pfad = schreibe_protokoll(ergebnisse, Path(ordner), jetzt=datetime(2026, 1, 1))
        with pfad.open(encoding="utf-8-sig", newline="") as datei:
            zeilen = list(csv.reader(datei, delimiter=";"))
    assert len(zeilen) == len(ergebnisse) + 1
    assert [int(z[0]) for z in zeilen[1:]] == [e.excel_zeile for e in ergebnisse]


# --- Ausgabe -----------------------------------------------------------------


def test_pdf_zusammenfuehren_seitenzahl(tmp_path: Path) -> None:
    a = _pdf(tmp_path / "a.pdf", 1)
    b = _pdf(tmp_path / "b.pdf", 2)
    ziel = tmp_path / "gesamt.pdf"
    fuehre_pdf_zusammen([a, b], ziel)
    assert len(PdfReader(str(ziel)).pages) == 3


def test_pdf_zusammenfuehren_ohne_dateien_ist_fehler(tmp_path: Path) -> None:
    with pytest.raises(AusgabeFehler):
        fuehre_pdf_zusammen([], tmp_path / "x.pdf")


def test_zip_enthaelt_namen_und_inhalt(tmp_path: Path) -> None:
    a = _pdf(tmp_path / "a.pdf", 1)
    ziel = tmp_path / "briefe.zip"
    schreibe_zip([("Anna Muster", a), ("Bert", a)], ziel)
    with zipfile.ZipFile(ziel) as archiv:
        assert sorted(archiv.namelist()) == ["Anna Muster.pdf", "Bert.pdf"]
        assert archiv.read("Bert.pdf") == a.read_bytes()


def test_abbruch_beim_zip_hinterlaesst_keine_halbe_datei(tmp_path: Path, monkeypatch) -> None:
    a = _pdf(tmp_path / "a.pdf", 1)
    ziel = tmp_path / "briefe.zip"
    ziel.write_bytes(b"alt")

    def abbruch(self, *args, **kwargs):
        raise OSError("Simulierter Abbruch")

    monkeypatch.setattr(zipfile.ZipFile, "write", abbruch)
    with pytest.raises(OSError):
        schreibe_zip([("Anna", a)], ziel)
    assert ziel.read_bytes() == b"alt"
    assert not list(tmp_path.glob(".tmp_*"))


def test_abbruch_beim_pdf_hinterlaesst_keine_halbe_datei(tmp_path: Path, monkeypatch) -> None:
    a = _pdf(tmp_path / "a.pdf", 1)
    ziel = tmp_path / "gesamt.pdf"
    ziel.write_bytes(b"alt")

    def abbruch(self, *args, **kwargs):
        raise OSError("Simulierter Abbruch")

    monkeypatch.setattr(PdfWriter, "write", abbruch)
    with pytest.raises(OSError):
        fuehre_pdf_zusammen([a], ziel)
    assert ziel.read_bytes() == b"alt"
    assert not list(tmp_path.glob(".tmp_*"))


def test_abbruch_beim_protokoll_hinterlaesst_keine_halbe_datei(tmp_path: Path, monkeypatch) -> None:
    import serienbrief_tk.protokoll as protokoll_modul

    def abbruch(*args, **kwargs):
        raise OSError("Simulierter Abbruch")

    monkeypatch.setattr(protokoll_modul.csv, "writer", abbruch)
    with pytest.raises(OSError):
        schreibe_protokoll([BriefStatus(2, "Anna.pdf", "erfolgreich")], tmp_path, jetzt=datetime(2026, 1, 1))
    assert not list(tmp_path.glob("protokoll_*.csv"))
    assert not list(tmp_path.glob(".tmp_*"))


def test_ausgabeordner_wird_angelegt(tmp_path: Path) -> None:
    ordner = tmp_path / "neu" / "ausgabe"
    pruefe_ausgabeordner(ordner)
    assert ordner.is_dir()
    assert list(ordner.iterdir()) == []


def test_ausgabeordner_nicht_beschreibbar(tmp_path: Path) -> None:
    datei = tmp_path / "datei"
    datei.write_text("x", encoding="utf-8")
    with pytest.raises(AusgabeFehler) as fehler:
        pruefe_ausgabeordner(datei / "unterordner")
    assert "nicht beschreibbar" in str(fehler.value)


def test_rueckfrage_bei_vorhandener_zieldatei(tmp_path: Path) -> None:
    ziel = tmp_path / "gesamt.pdf"
    ziel.write_bytes(b"alt")
    gefragt: list[Path] = []

    def nein(pfad: Path) -> bool:
        gefragt.append(pfad)
        return False

    with pytest.raises(AusgabeFehler):
        pruefe_ziel(ziel, nein)
    assert gefragt == [ziel]
    pruefe_ziel(tmp_path / "frei.pdf", nein)
