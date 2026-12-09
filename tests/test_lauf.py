"""Tests für Übersetzung, Aufruf von pdflatex und den Lauf (Requirements 4.4, 4.5, 5.3, 5.5, 16)."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pypdf import PdfReader

from serienbrief_tk.einstellungen import finde_pdflatex
from serienbrief_tk.excel import Datensatz, lese_blaetter, lese_tabelle
from serienbrief_tk.latex import lese_vorlage
from serienbrief_tk.lauf import (
    Lauf,
    baue_tex,
    erzeuge_pdflatex_uebersetzer,
    fuehre_lauf_aus,
    uebersetze,
)
from serienbrief_tk.platzhalter import Fundstelle, Kandidat
from serienbrief_tk.protokoll import schreibe_protokoll
from serienbrief_tk.zuordnung import Entscheidung

from .conftest import BEISPIEL_TEX, BEISPIEL_XLSX

ATTRAPPE = Path(__file__).resolve().parent / "attrappe_pdflatex.py"


def _kandidat(name: str, markiert: bool = True) -> Kandidat:
    return Kandidat(name, [Fundstelle(0, 1, "dollar", 1)], markiert)


def _datensatz(zeile: int, **werte) -> Datensatz:
    return Datensatz(excel_zeile=zeile, werte=werte)


# --- uebersetze --------------------------------------------------------------


class _Attrappe:
    def __init__(self, lauf: Lauf, erzeuge_pdf: bool = True) -> None:
        self.lauf = lauf
        self.erzeuge_pdf = erzeuge_pdf

    def __call__(self, tex: Path, arbeitsordner: Path, timeout: float) -> Lauf:
        if self.erzeuge_pdf and self.lauf.exit_code == 0:
            (arbeitsordner / f"{tex.stem}.pdf").write_bytes(b"%PDF")
        return self.lauf


def test_uebersetze_erfolg(tmp_path: Path) -> None:
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    ergebnis = uebersetze(tex, _Attrappe(Lauf(0, False, "ok")))
    assert ergebnis.erfolgreich
    assert ergebnis.pdf == tmp_path / "brief.pdf"


def test_exit_code_null_ohne_pdf_ist_fehler(tmp_path: Path) -> None:
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    ergebnis = uebersetze(tex, _Attrappe(Lauf(0, False, "ok"), erzeuge_pdf=False))
    assert not ergebnis.erfolgreich
    assert ergebnis.grund == "Keine PDF-Datei erzeugt"


def test_fehlerhafter_exit_code_mit_log_auszug(tmp_path: Path) -> None:
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    log = "\n".join(f"Zeile {i}" for i in range(50))
    ergebnis = uebersetze(tex, _Attrappe(Lauf(1, False, log)))
    assert not ergebnis.erfolgreich
    assert "Exit-Code 1" in ergebnis.grund
    assert "Zeile 49" in ergebnis.log_auszug
    assert "Zeile 0\n" not in ergebnis.log_auszug


def test_zeitlimit_ist_fehler(tmp_path: Path) -> None:
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    ergebnis = uebersetze(tex, _Attrappe(Lauf(None, True, "")), timeout=5)
    assert not ergebnis.erfolgreich
    assert "Zeitlimit" in ergebnis.grund


# --- echter Aufruf mit Python-Attrappe ---------------------------------------


def _uebersetzer_mit_attrappe():
    return erzeuge_pdflatex_uebersetzer([sys.executable, str(ATTRAPPE)])


def test_aufruf_argumente_startverzeichnis_stdin_und_log(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ATTRAPPE_MODUS", "erfolg")
    tex = tmp_path / "brief_2.tex"
    tex.write_text("x", encoding="utf-8")
    lauf = _uebersetzer_mit_attrappe()(tex, tmp_path, 60)
    assert lauf.exit_code == 0
    aufruf = json.loads((tmp_path / "aufruf.json").read_text(encoding="utf-8"))
    assert aufruf["argv"] == [
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-no-shell-escape",
        "brief_2.tex",
    ]
    assert Path(aufruf["cwd"]) == tmp_path
    assert aufruf["stdin"] == ""
    assert "LOG-AUSGABE" in (tmp_path / "brief_2.pdflatex.log").read_text(encoding="utf-8")
    assert "LOG-AUSGABE" in lauf.log


def test_aufruf_ohne_shell_und_mit_fehlerexitcode(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ATTRAPPE_MODUS", "fehler")
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    lauf = _uebersetzer_mit_attrappe()(tex, tmp_path, 60)
    assert lauf.exit_code == 1
    assert not lauf.zeitueberschritten
    assert "Attrappe: Fehler" in lauf.log


def test_zeitlimit_beendet_den_prozess(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ATTRAPPE_MODUS", "schlafen")
    tex = tmp_path / "brief.tex"
    tex.write_text("x", encoding="utf-8")
    lauf = _uebersetzer_mit_attrappe()(tex, tmp_path, 1.0)
    assert lauf.zeitueberschritten
    assert lauf.exit_code is None


# --- Lauf über Datensätze ----------------------------------------------------


def _lauf(tmp_path: Path, uebersetzer, *, vorlage: str, datensaetze, kandidaten=None,
          entscheidungen=None, dateinamen=None, hinweise=None, nachbarn=(), ausgabe=None,
          basis=None):
    return fuehre_lauf_aus(
        vorlage=vorlage,
        nachbarn=list(nachbarn),
        kandidaten=kandidaten if kandidaten is not None else [_kandidat("NAME")],
        entscheidungen=entscheidungen if entscheidungen is not None else {"NAME": Entscheidung("NAME", "spalte", spalte="NAME")},
        datensaetze=datensaetze,
        dateinamen=dateinamen or [f"brief{d.excel_zeile}" for d in datensaetze],
        hinweise_je_zeile=hinweise or {},
        uebersetzer=uebersetzer,
        ausgabe=ausgabe,
        basis=basis or tmp_path / "temp",
    )


def test_lauf_ersetzt_und_schreibt_tex_mit_maskierung(tmp_path: Path, fake_uebersetzer) -> None:
    ergebnis = _lauf(
        tmp_path,
        fake_uebersetzer,
        vorlage="Hallo (NAME)",
        datensaetze=[_datensatz(2, NAME="Müller & Co")],
    )
    assert ergebnis.briefe[0].status == "erfolgreich"
    assert ergebnis.briefe[0].ausgabedatei == "brief2.pdf"
    assert fake_uebersetzer.aufrufe


def test_lauf_gemischte_ergebnisse_stoppt_nicht(tmp_path: Path, fake_uebersetzer) -> None:
    fake_uebersetzer.ergebnisse = ["erfolg", "fehler", "zeit", "erfolg"]
    datensaetze = [_datensatz(z, NAME=f"N{z}") for z in (2, 3, 4, 5)]
    ergebnis = _lauf(tmp_path, fake_uebersetzer, vorlage="(NAME)", datensaetze=datensaetze)
    status = [b.status for b in ergebnis.briefe]
    assert status == ["erfolgreich", "fehlgeschlagen", "fehlgeschlagen", "erfolgreich"]
    assert "Zeitlimit" in ergebnis.briefe[2].hinweise[0]


def test_quelltextverstoss_wird_ohne_pdflatex_abgelehnt(tmp_path: Path, fake_uebersetzer) -> None:
    ergebnis = _lauf(
        tmp_path,
        fake_uebersetzer,
        vorlage="\\write18{rm} (NAME)",
        datensaetze=[_datensatz(2, NAME="x")],
    )
    assert ergebnis.briefe[0].status == "fehlgeschlagen"
    assert "Quelltext abgelehnt" in ergebnis.briefe[0].hinweise[0]
    assert fake_uebersetzer.aufrufe == []


def test_doppelte_nachbarnamen_sperren_den_lauf_end_to_end(tmp_path: Path, fake_uebersetzer) -> None:
    erster = tmp_path / "a" / "logo.png"
    zweiter = tmp_path / "b" / "logo.png"
    erster.parent.mkdir()
    zweiter.parent.mkdir()
    erster.write_bytes(b"x")
    zweiter.write_bytes(b"y")
    ergebnis = fuehre_lauf_aus(
        vorlage="(NAME)",
        nachbarn=[erster, zweiter],
        kandidaten=[_kandidat("NAME")],
        entscheidungen={"NAME": Entscheidung("NAME", "entfernen")},
        datensaetze=[_datensatz(2), _datensatz(3)],
        dateinamen=["a", "b"],
        hinweise_je_zeile={},
        uebersetzer=fake_uebersetzer,
        basis=tmp_path / "temp",
    )
    assert [b.status for b in ergebnis.briefe] == ["fehlgeschlagen", "fehlgeschlagen"]
    assert fake_uebersetzer.aufrufe == []


def test_baue_tex_lehnt_quelltextverstoss_ab_ohne_datei(tmp_path: Path) -> None:
    kandidat = _kandidat("NAME")
    entscheidung = {"NAME": Entscheidung("NAME", "entfernen")}
    tex, grund = baue_tex(
        vorlage="\\write18{rm} (NAME)",
        kandidaten=[kandidat],
        entscheidungen=entscheidung,
        datensatz=_datensatz(2, NAME="x"),
        arbeitsordner=tmp_path,
        dateiname="brief.tex",
    )
    assert tex is None
    assert grund is not None and "Quelltext abgelehnt" in grund
    assert not (tmp_path / "brief.tex").exists()


def test_baue_tex_schreibt_saubere_vorlage(tmp_path: Path) -> None:
    kandidat = _kandidat("NAME")
    entscheidung = {"NAME": Entscheidung("NAME", "spalte", spalte="NAME")}
    tex, grund = baue_tex(
        vorlage="Hallo (NAME)",
        kandidaten=[kandidat],
        entscheidungen=entscheidung,
        datensatz=_datensatz(2, NAME="Anna"),
        arbeitsordner=tmp_path,
        dateiname="brief.tex",
    )
    assert grund is None
    assert tex == tmp_path / "brief.tex"
    assert "Anna" in tex.read_text(encoding="utf-8")


def test_warnung_macht_status_erfolgreich_mit_warnung(tmp_path: Path, fake_uebersetzer) -> None:
    ergebnis = _lauf(
        tmp_path,
        fake_uebersetzer,
        vorlage="(NAME)",
        datensaetze=[_datensatz(2, NAME="x")],
        hinweise={2: ["Leerer Wert"]},
    )
    assert ergebnis.briefe[0].status == "erfolgreich mit Warnung"
    assert ergebnis.briefe[0].hinweise == ["Leerer Wert"]


def test_arbeitsordner_wird_immer_geloescht(tmp_path: Path, fake_uebersetzer) -> None:
    basis = tmp_path / "temp"
    fake_uebersetzer.ergebnisse = ["fehler"]
    _lauf(tmp_path, fake_uebersetzer, vorlage="(NAME)", datensaetze=[_datensatz(2, NAME="x")], basis=basis)
    assert basis.is_dir()
    assert list(basis.iterdir()) == []


def test_ausgabe_erhaelt_nur_erfolgreiche_pdfs_vor_dem_aufraeumen(tmp_path: Path, fake_uebersetzer) -> None:
    fake_uebersetzer.ergebnisse = ["erfolg", "fehler"]
    gesehen = []

    def ausgabe(pdfs):
        gesehen.extend(p for p in pdfs)
        assert all(p.pfad.exists() for p in pdfs)

    _lauf(
        tmp_path,
        fake_uebersetzer,
        vorlage="(NAME)",
        datensaetze=[_datensatz(2, NAME="a"), _datensatz(3, NAME="b")],
        ausgabe=ausgabe,
    )
    assert [p.excel_zeile for p in gesehen] == [2]


def test_ausgabefehler_wird_gemeldet_briefe_bleiben(tmp_path: Path, fake_uebersetzer) -> None:
    def ausgabe(pdfs):
        raise RuntimeError("Ziel gesperrt")

    ergebnis = _lauf(tmp_path, fake_uebersetzer, vorlage="(NAME)", datensaetze=[_datensatz(2, NAME="a")], ausgabe=ausgabe)
    assert ergebnis.ausgabefehler == "Ziel gesperrt"
    assert ergebnis.briefe[0].status == "erfolgreich"


def test_fortschritt_wird_gemeldet(tmp_path: Path, fake_uebersetzer) -> None:
    schritte: list[tuple[int, int]] = []
    fuehre_lauf_aus(
        vorlage="(NAME)",
        nachbarn=[],
        kandidaten=[_kandidat("NAME")],
        entscheidungen={"NAME": Entscheidung("NAME", "entfernen")},
        datensaetze=[_datensatz(2), _datensatz(3)],
        dateinamen=["a", "b"],
        hinweise_je_zeile={},
        uebersetzer=fake_uebersetzer,
        fortschritt=lambda n, g: schritte.append((n, g)),
        basis=tmp_path / "temp",
    )
    assert schritte[0] == (1, 2)
    assert schritte[-1] == (2, 2)


def test_nachbarn_werden_flach_kopiert_und_originale_bleiben(tmp_path: Path, fake_uebersetzer, sha256_von) -> None:
    bild = tmp_path / "quelle" / "bild.png"
    bild.parent.mkdir()
    bild.write_bytes(b"\x89PNG original")
    vorher = sha256_von(bild)
    kopien: list[Path] = []

    def pruefe(tex: Path, arbeitsordner: Path, timeout: float) -> Lauf:
        kopien.append(arbeitsordner / "bild.png")
        assert (arbeitsordner / "bild.png").exists()
        return fake_uebersetzer(tex, arbeitsordner, timeout)

    fuehre_lauf_aus(
        vorlage="(NAME)",
        nachbarn=[bild],
        kandidaten=[_kandidat("NAME")],
        entscheidungen={"NAME": Entscheidung("NAME", "entfernen")},
        datensaetze=[_datensatz(2)],
        dateinamen=["a"],
        hinweise_je_zeile={},
        uebersetzer=pruefe,
        basis=tmp_path / "temp",
    )
    assert kopien and not kopien[0].exists()
    assert sha256_von(bild) == vorher


# Feature: serienbrief-tk, Property 16: Fehlschlag eines Briefs wirkt nur lokal
@settings(max_examples=100, deadline=None)
@given(st.lists(st.sampled_from(["erfolg", "fehler"]), min_size=1, max_size=6))
def test_property_fehlschlag_wirkt_nur_lokal(tmp_path_factory, muster: list[str]) -> None:
    ordner = tmp_path_factory.mktemp("prop")
    from .conftest import FakeUebersetzer

    uebersetzer = FakeUebersetzer(ergebnisse=muster)
    datensaetze = [_datensatz(z + 2, NAME=f"N{z}") for z in range(len(muster))]
    ergebnis = _lauf(ordner, uebersetzer, vorlage="(NAME)", datensaetze=datensaetze)
    erwartet = ["erfolgreich" if m == "erfolg" else "fehlgeschlagen" for m in muster]
    assert [b.status for b in ergebnis.briefe] == erwartet
    assert len(uebersetzer.aufrufe) == len(muster)


# --- End-to-End mit echtem pdflatex ------------------------------------------


@pytest.mark.latex
def test_ende_zu_ende_mit_pdflatex(tmp_path: Path, sha256_von) -> None:
    pdflatex = finde_pdflatex(dict(os.environ)).pfad
    if pdflatex is None:
        pytest.skip("pdflatex nicht gefunden")
    if not BEISPIEL_XLSX.exists() or not BEISPIEL_TEX.exists():
        pytest.skip("Beispieldateien fehlen")

    vorher_xlsx = sha256_von(BEISPIEL_XLSX)
    vorher_tex = sha256_von(BEISPIEL_TEX)

    # Kopie der Excel-Datei. Das Original bleibt unberührt.
    kopie = tmp_path / "daten.xlsx"
    shutil.copyfile(BEISPIEL_XLSX, kopie)

    tabelle = lese_tabelle(kopie, lese_blaetter(kopie)[0], kopfzeile=1)
    vorlage = lese_vorlage(BEISPIEL_TEX)
    from serienbrief_tk.platzhalter import finde_kandidaten

    kandidaten = finde_kandidaten(vorlage)
    entscheidungen = {}
    for kandidat in kandidaten:
        if not kandidat.markiert:
            continue
        spalte = {"VORNAME": "VORNAME", "NAME": "NACHNAME", "STRASSE": "STRASSE", "PLZ": "PLZ", "STADT": "WOHNORT"}.get(kandidat.name)
        if spalte and spalte in tabelle.spalten:
            entscheidungen[kandidat.name] = Entscheidung(kandidat.name, "spalte", spalte=spalte)
        else:
            entscheidungen[kandidat.name] = Entscheidung(kandidat.name, "entfernen")

    datensaetze = tabelle.datensaetze[:2]
    nachbarn: list[Path] = []
    ausgabe_ordner = tmp_path / "ausgabe"
    ausgabe_ordner.mkdir()
    ergebnis = fuehre_lauf_aus(
        vorlage=vorlage,
        nachbarn=nachbarn,
        kandidaten=kandidaten,
        entscheidungen=entscheidungen,
        datensaetze=datensaetze,
        dateinamen=[f"Brief_{d.excel_zeile}" for d in datensaetze],
        hinweise_je_zeile={},
        uebersetzer=erzeuge_pdflatex_uebersetzer([str(pdflatex)]),
        basis=tmp_path / "temp",
        ausgabe=lambda pdfs: _zusammenfuehren(pdfs, ausgabe_ordner / "gesamt.pdf"),
    )
    protokoll = schreibe_protokoll(ergebnis.briefe, ausgabe_ordner)

    assert [b.status for b in ergebnis.briefe] == ["erfolgreich", "erfolgreich"], ergebnis.briefe
    assert len(PdfReader(str(ausgabe_ordner / "gesamt.pdf")).pages) >= 2
    import csv

    with protokoll.open(encoding="utf-8-sig", newline="") as datei:
        assert len(list(csv.reader(datei, delimiter=";"))) == 3
    assert sha256_von(BEISPIEL_XLSX) == vorher_xlsx
    assert sha256_von(BEISPIEL_TEX) == vorher_tex


def _zusammenfuehren(pdfs, ziel: Path) -> None:
    from serienbrief_tk.ausgabe import fuehre_pdf_zusammen

    fuehre_pdf_zusammen([p.pfad for p in pdfs], ziel)

# Feature: serienbrief-tk, Property 14: Originale bleiben unverändert
@settings(max_examples=100, deadline=None)
@given(st.binary(min_size=0, max_size=200), st.sampled_from(["erfolg", "fehler"]))
def test_property_originale_bleiben_unveraendert(tmp_path_factory, inhalt: bytes, modus: str) -> None:
    import hashlib

    from .conftest import FakeUebersetzer

    ordner = tmp_path_factory.mktemp("orig")
    vorlage_datei = ordner / "vorlage.tex"
    nachbar = ordner / "bild.png"
    vorlage_datei.write_text("(NAME)", encoding="utf-8")
    nachbar.write_bytes(inhalt)
    vorher = (hashlib.sha256(nachbar.read_bytes()).hexdigest(), vorlage_datei.read_text(encoding="utf-8"))
    _lauf(ordner, FakeUebersetzer(ergebnisse=[modus]), vorlage="(NAME)", datensaetze=[_datensatz(2, NAME="x")], nachbarn=[nachbar])
    nachher = (hashlib.sha256(nachbar.read_bytes()).hexdigest(), vorlage_datei.read_text(encoding="utf-8"))
    assert vorher == nachher

