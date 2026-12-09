"""Tests für Verweis-Hinweise, Nachbardatei-Prüfung und den zweiten pdflatex-Lauf."""

from __future__ import annotations

from pathlib import Path

from serienbrief_tk.excel import Datensatz
from serienbrief_tk.lauf import fuehre_lauf_aus, uebersetze
from serienbrief_tk.platzhalter import Fundstelle, Kandidat
from serienbrief_tk.sicherheit import pruefe_nachbardateien, pruefe_verweise
from serienbrief_tk.zuordnung import Entscheidung
from tests.conftest import FakeUebersetzer

REREF = "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right."


def _rerun_uebersetzer() -> FakeUebersetzer:
    """Meldet bei jedem Aufruf eine Rerun-Warnung und schreibt eine PDF-Datei."""
    return FakeUebersetzer(log=REREF)


# --- Verweise ----------------------------------------------------------------


def test_unterordner_verweis_gibt_hinweis() -> None:
    hinweise = pruefe_verweise(r"\includegraphics{bilder/foto.png}", ["foto.png"])
    assert len(hinweise) == 1
    assert "bilder/foto.png" in hinweise[0]


def test_fehlende_nachbardatei_gibt_hinweis() -> None:
    hinweise = pruefe_verweise(r"\includegraphics[scale=0.5]{logo.png}", [])
    assert hinweise == ["Die Datei „logo.png“ fehlt unter den Nachbardateien."]


def test_vorhandene_nachbardateien_ohne_hinweis() -> None:
    text = r"\includegraphics{foto} \input{kapitel}"
    assert pruefe_verweise(text, ["foto.png", "kapitel.tex"]) == []


def test_verweis_im_kommentar_wird_ignoriert() -> None:
    assert pruefe_verweise(r"% \includegraphics{bilder/x.png}", []) == []


# --- Nachbardateien ----------------------------------------------------------


def test_nachbar_tex_mit_write18_wird_abgelehnt(tmp_path: Path) -> None:
    datei = tmp_path / "zusatz.tex"
    datei.write_text("\\write18{rm -rf}", encoding="utf-8")
    meldungen = pruefe_nachbardateien([datei])
    assert len(meldungen) == 1
    assert "zusatz.tex" in meldungen[0]


def test_nachbar_bild_wird_nicht_geprueft(tmp_path: Path) -> None:
    bild = tmp_path / "bild.png"
    bild.write_bytes(b"\x89PNG \\write18")
    assert pruefe_nachbardateien([bild]) == []


def test_lauf_mit_abgelehnter_nachbardatei_schlaegt_alle_briefe_fehl(tmp_path: Path) -> None:
    datei = tmp_path / "zusatz.tex"
    datei.write_text("\\input{../geheim}", encoding="utf-8")
    uebersetzer = _rerun_uebersetzer()
    kandidat = Kandidat("NAME", [Fundstelle(0, 1, "rund", 1)], True)
    ergebnis = fuehre_lauf_aus(
        vorlage="(NAME)",
        nachbarn=[datei],
        kandidaten=[kandidat],
        entscheidungen={"NAME": Entscheidung("NAME", "entfernen")},
        datensaetze=[Datensatz(2, {}), Datensatz(3, {})],
        dateinamen=["a", "b"],
        hinweise_je_zeile={},
        uebersetzer=uebersetzer,
        basis=tmp_path / "temp",
    )
    assert [b.status for b in ergebnis.briefe] == ["fehlgeschlagen", "fehlgeschlagen"]
    assert len(uebersetzer.aufrufe) == 0


# --- zweiter Lauf ------------------------------------------------------------


def test_rerun_ohne_option_gibt_hinweis_und_einen_aufruf(tmp_path: Path) -> None:
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    uebersetzer = _rerun_uebersetzer()
    ergebnis = uebersetze(tex, uebersetzer)
    assert ergebnis.erfolgreich
    assert len(uebersetzer.aufrufe) == 1
    assert any("Verweise" in h for h in ergebnis.hinweise)


def test_rerun_mit_option_startet_zweiten_lauf(tmp_path: Path) -> None:
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    uebersetzer = _rerun_uebersetzer()
    ergebnis = uebersetze(tex, uebersetzer, zweiter_lauf=True)
    assert ergebnis.erfolgreich
    assert len(uebersetzer.aufrufe) == 2
    assert ergebnis.hinweise == []


def test_rerun_hinweis_landet_im_protokollstatus(tmp_path: Path) -> None:
    kandidat = Kandidat("NAME", [Fundstelle(0, 1, "rund", 1)], True)
    ergebnis = fuehre_lauf_aus(
        vorlage="(NAME)",
        nachbarn=[],
        kandidaten=[kandidat],
        entscheidungen={"NAME": Entscheidung("NAME", "entfernen")},
        datensaetze=[Datensatz(2, {})],
        dateinamen=["a"],
        hinweise_je_zeile={},
        uebersetzer=_rerun_uebersetzer(),
        basis=tmp_path / "temp",
    )
    assert ergebnis.briefe[0].status == "erfolgreich mit Warnung"
