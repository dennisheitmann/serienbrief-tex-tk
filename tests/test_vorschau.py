"""Tests für die Vorschau (Requirement 13)."""

from __future__ import annotations

import struct
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfWriter

from serienbrief_tk.excel import Datensatz
from serienbrief_tk.lauf import Lauf
from serienbrief_tk.platzhalter import Fundstelle, Kandidat
from serienbrief_tk.vorschau import MAX_SEITEN, _rgb_zeilen, erzeuge_vorschau, rendere_seiten
from serienbrief_tk.zuordnung import Entscheidung


def _blanko_pdf(pfad: Path, seiten: int) -> Path:
    schreiber = PdfWriter()
    for _ in range(seiten):
        schreiber.add_blank_page(width=200, height=300)
    with pfad.open("wb") as datei:
        schreiber.write(datei)
    return pfad


class _PdfUebersetzer:
    """Schreibt bei jedem Aufruf eine echte PDF-Datei mit der angegebenen Seitenzahl."""

    def __init__(self, seiten: int = 1, exit_code: int = 0, log: str = "") -> None:
        self.seiten = seiten
        self.exit_code = exit_code
        self.log = log
        self.aufrufe = 0

    def __call__(self, tex: Path, arbeitsordner: Path, timeout: float) -> Lauf:
        self.aufrufe += 1
        if self.exit_code == 0:
            _blanko_pdf(Path(arbeitsordner) / f"{tex.stem}.pdf", self.seiten)
        return Lauf(exit_code=self.exit_code, zeitueberschritten=False, log=self.log)


def _kandidat(name: str) -> Kandidat:
    return Kandidat(name, [Fundstelle(0, 1, "rund", 1)], True)


def _vorschau(tmp_path: Path, uebersetzer, vorlage: str = "(NAME)", entscheidungen=None,
              kandidaten=None, arbeitsordner: Path | None = None):
    arbeitsordner = arbeitsordner or tmp_path / "arbeit"
    arbeitsordner.mkdir(exist_ok=True)
    return erzeuge_vorschau(
        vorlage=vorlage,
        nachbarn=[],
        kandidaten=kandidaten if kandidaten is not None else [_kandidat("NAME")],
        entscheidungen=entscheidungen if entscheidungen is not None else {"NAME": Entscheidung("NAME", "entfernen")},
        datensatz=Datensatz(excel_zeile=2, werte={}),
        uebersetzer=uebersetzer,
        arbeitsordner=arbeitsordner,
    )


def _ppm_groesse(pfad: Path) -> tuple[int, int]:
    daten = pfad.read_bytes()
    assert daten.startswith(b"P6\n")
    kopf = daten.split(b"\n", 3)
    breite, hoehe = (int(z) for z in kopf[1].split())
    return breite, hoehe


def test_vorschau_rendert_eine_seite_als_png(tmp_path: Path) -> None:
    ergebnis = _vorschau(tmp_path, _PdfUebersetzer(seiten=1))
    assert ergebnis.erfolgreich
    assert len(ergebnis.bilder) == 1
    assert ergebnis.weitere_seiten == 0
    # 200 x 300 pt bei Skalierung 1,5
    assert ergebnis.bilder[0].suffix == ".ppm"
    assert _ppm_groesse(ergebnis.bilder[0]) == (300, 450)


def test_hoechstens_fuenf_seiten_mit_hinweis(tmp_path: Path) -> None:
    ergebnis = _vorschau(tmp_path, _PdfUebersetzer(seiten=7))
    assert ergebnis.erfolgreich
    assert len(ergebnis.bilder) == MAX_SEITEN == 5
    assert ergebnis.weitere_seiten == 2


def test_unvollstaendige_zuordnung_ist_sperre(tmp_path: Path) -> None:
    uebersetzer = _PdfUebersetzer()
    ergebnis = _vorschau(tmp_path, uebersetzer, entscheidungen={})
    assert not ergebnis.erfolgreich
    assert "NAME" in ergebnis.grund
    assert uebersetzer.aufrufe == 0


def test_quelltextverstoss_ist_sperre(tmp_path: Path) -> None:
    ergebnis = _vorschau(tmp_path, _PdfUebersetzer(), vorlage="\\write18{x} (NAME)")
    assert not ergebnis.erfolgreich
    assert "Quelltext abgelehnt" in ergebnis.grund


def test_fehlschlag_liefert_grund_und_log_auszug(tmp_path: Path) -> None:
    log = "! Undefined control sequence.\nl.3 \\foo"
    ergebnis = _vorschau(tmp_path, _PdfUebersetzer(exit_code=1, log=log))
    assert not ergebnis.erfolgreich
    assert "Exit-Code 1" in ergebnis.grund
    assert "Undefined control sequence" in ergebnis.log_auszug


def test_vorschau_schreibt_nur_in_den_arbeitsordner(tmp_path: Path) -> None:
    ausgabe = tmp_path / "ausgabe"
    ausgabe.mkdir()
    (ausgabe / "vorhanden.txt").write_text("alt", encoding="utf-8")
    vorher = sorted(p.name for p in ausgabe.iterdir())
    arbeit = tmp_path / "arbeit"
    _vorschau(tmp_path, _PdfUebersetzer(), arbeitsordner=arbeit)
    assert sorted(p.name for p in ausgabe.iterdir()) == vorher
    assert (arbeit / "vorschau.tex").exists()


def test_ppm_datei_laesst_sich_mit_tk_laden(tmp_path: Path) -> None:
    """Tk muss die gerenderte .ppm-Datei über file= laden können (P7.1).

    Eigener Prozess, weil Tk pro Prozess nur eine Wurzel verträgt.
    """
    import subprocess
    import sys

    pdf = _blanko_pdf(tmp_path / "seite.pdf", 1)
    ausgabe = tmp_path / "bild"
    ausgabe.mkdir()
    bilder, _ = rendere_seiten(pdf, ausgabe, max_seiten=1)
    skript = (
        "import tkinter as tk, sys\n"
        "r = tk.Tk(); r.withdraw()\n"
        "bild = tk.PhotoImage(file=sys.argv[1])\n"
        "print(bild.width(), bild.height())\n"
        "r.destroy()\n"
    )
    lauf = subprocess.run(
        [sys.executable, "-c", skript, str(bilder[0])],
        capture_output=True, text=True, timeout=60,
    )
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.split() == ["300", "450"]


def test_rgb_farben_stimmen(tmp_path: Path) -> None:
    pdf = _blanko_pdf(tmp_path / "rot.pdf", 1)
    dokument = pdfium.PdfDocument(str(pdf))
    try:
        bitmap = dokument[0].render(scale=1.0, fill_color=(255, 0, 0, 255))
        erste_zeile = _rgb_zeilen(bitmap)[0]
        bitmap.close()
    finally:
        dokument.close()
    assert erste_zeile[:3] == b"\xff\x00\x00"
