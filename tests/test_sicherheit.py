"""Tests für Dateinamen und Quelltextprüfung (Requirements 4.3, 5.1, 5.2, 15.1 bis 15.5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from serienbrief_tk.latex import lese_vorlage
from serienbrief_tk.sicherheit import pruefe_nachbardateien, pruefe_quelltext, reduziere_dateiname

from .conftest import BEISPIEL_TEX


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [
        ("foto.png", "foto.png"),
        ("C:\\Users\\x\\foto.png", "foto.png"),
        ("a/b/c.txt", "c.txt"),
        ("  name.tex ", "name.tex"),
    ],
)
def test_reduziere_dateiname_behaelt_letzten_teil(eingabe: str, erwartet: str) -> None:
    assert reduziere_dateiname(eingabe) == erwartet


@pytest.mark.parametrize("eingabe", ["", "   ", "..", "a/../b", "/", "\\"])
def test_reduziere_dateiname_lehnt_ungueltige_ab(eingabe: str) -> None:
    with pytest.raises(ValueError):
        reduziere_dateiname(eingabe)


@pytest.mark.parametrize(
    "quelle",
    [
        r"\write18{ls}",
        r"\write 18{ls}",
        "\\write\n18{ls}",
        "\\write\t  18 {x}",
    ],
)
def test_write18_ist_verboten(quelle: str) -> None:
    befehle = [v.befehl for v in pruefe_quelltext(quelle)]
    assert befehle == ["\\write18"]


def test_write18_im_kommentar_ist_erlaubt() -> None:
    assert pruefe_quelltext("% \\write18{ls}\nText") == []


@pytest.mark.parametrize(
    ("quelle", "befehl"),
    [
        (r"\input{../geheim}", "\\input"),
        (r"\include{/etc/passwd}", "\\include"),
        (r"\includegraphics[width=1cm]{C:/x.png}", "\\includegraphics"),
        (r"\openin1=~/x", "\\openin"),
        (r"\openout3={..\x}", "\\openout"),
        (r"\input ..\geheim", "\\input"),
        (r"\input \\server\share\x", "\\input"),
        (r"\verbatiminput{../geheim}", "\\verbatiminput"),
        (r"\lstinputlisting[language=TeX]{/etc/passwd}", "\\lstinputlisting"),
        (r"\InputIfFileExists{..\geheim}{}{}", "\\InputIfFileExists"),
        (r"\usepackage{../geheim}", "\\usepackage"),
        (r"\documentclass[12pt]{/etc/x}", "\\documentclass"),
        (r"\RequirePackage{~/x}", "\\RequirePackage"),
    ],
)
def test_unzulaessige_pfade_werden_abgelehnt(quelle: str, befehl: str) -> None:
    verstoesse = pruefe_quelltext(quelle)
    assert verstoesse
    assert verstoesse[0].befehl == befehl
    assert verstoesse[0].grund


def test_relative_pfade_sind_erlaubt() -> None:
    quelle = r"\includegraphics{bilder/foto.png}\input{kapitel1}"
    assert pruefe_quelltext(quelle) == []


def test_pfad_im_kommentar_ist_erlaubt() -> None:
    assert pruefe_quelltext(r"%\input{../x}") == []


def test_kassenvorlage_besteht_die_pruefung() -> None:
    assert pruefe_quelltext(lese_vorlage(BEISPIEL_TEX)) == []


def test_datei_mit_write18_wird_abgelehnt(tmp_path: Path) -> None:
    pfad = tmp_path / "boese.tex"
    pfad.write_text("\\write18{calc}\n", encoding="utf-8")
    assert pruefe_quelltext(lese_vorlage(pfad))


@pytest.mark.parametrize("endung", [".sty", ".cls"])
def test_nachbardatei_mit_write18_wird_abgelehnt(tmp_path: Path, endung: str) -> None:
    pfad = tmp_path / f"boese{endung}"
    pfad.write_text("\\write18{calc}\n", encoding="utf-8")
    meldungen = pruefe_nachbardateien([pfad])
    assert meldungen
    assert "\\write18" in meldungen[0]


def test_nachbardatei_mit_unzulaessigem_pfad_in_cls_wird_abgelehnt(tmp_path: Path) -> None:
    pfad = tmp_path / "vorlage.cls"
    pfad.write_text("\\input{../geheim}\n", encoding="utf-8")
    meldungen = pruefe_nachbardateien([pfad])
    assert meldungen
    assert "\\input" in meldungen[0]

# Feature: serienbrief-tk, Property 10: Quelltextprüfung erkennt \write18 außerhalb von Kommentaren
@settings(max_examples=100, deadline=None)
@given(st.sampled_from(["\\write18{x}", "\\write\n18{x}", "\\write   18"]), st.text(alphabet="abc ", max_size=10))
def test_property_write18_wird_erkannt(befehl: str, umgebung: str) -> None:
    assert any(v.befehl == "\\write18" for v in pruefe_quelltext(umgebung + befehl))
    assert not pruefe_quelltext("% " + befehl + "\n" + umgebung)


# Feature: serienbrief-tk, Property 11: Pfadprüfung lehnt unzulässige Pfade ab
@settings(max_examples=100, deadline=None)
@given(st.sampled_from(["../x", "/etc/x", "\\\\srv\\x", "C:/x", "~/x", "a/../b"]), st.sampled_from(["input", "include", "includegraphics"]))
def test_property_unzulaessige_pfade_werden_abgelehnt(pfad: str, befehl: str) -> None:
    assert pruefe_quelltext(f"\\{befehl}{{{pfad}}}")
