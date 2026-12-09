"""Tests für Erkennung, Befehlsparameter und Ersetzung (Requirements 6, 7, 8)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from serienbrief_tk.latex import lese_vorlage, maskiere
from serienbrief_tk.platzhalter import (
    befehlsparameter_bereiche,
    ersetze,
    finde_kandidaten,
)

from .conftest import BEISPIEL_TEX

REFERENZ = Path(__file__).resolve().parent / "referenz" / "kandidaten.json"


def _namen(text: str) -> dict[str, list[str]]:
    return {k.name: [f.form for f in k.fundstellen] for k in finde_kandidaten(text)}


@pytest.mark.parametrize(
    ("text", "name", "form", "markiert"),
    [
        ("(NAME)", "NAME", "rund", True),
        ("$<$NAME$>$", "NAME", "dollar", True),
    ],
)
def test_jede_form_wird_erkannt(text: str, name: str, form: str, markiert: bool) -> None:
    kandidaten = finde_kandidaten(text)
    assert len(kandidaten) == 1
    assert kandidaten[0].name == name
    assert kandidaten[0].fundstellen[0].form == form
    assert kandidaten[0].markiert is markiert


def test_randleerzeichen_werden_entfernt() -> None:
    assert _namen("( NAME )") == {"NAME": ["rund"]}


def test_namen_sind_gross_und_kleinschreibung_abhaengig() -> None:
    assert set(_namen("(Name) (NAME)")) == {"Name", "NAME"}


def test_gleicher_name_in_verschiedenen_formen_ist_ein_kandidat() -> None:
    kandidaten = finde_kandidaten("(NAME) $<$NAME$>$")
    assert len(kandidaten) == 1
    assert [f.form for f in kandidaten[0].fundstellen] == ["rund", "dollar"]
    assert kandidaten[0].markiert is True


@pytest.mark.parametrize("text", ["{NAME}", r"\{NAME\}", "[NAME]", "<NAME>"])
def test_andere_klammerformen_sind_keine_kandidaten(text: str) -> None:
    assert finde_kandidaten(text) == []


def test_leere_klammern_sind_keine_kandidaten() -> None:
    assert finde_kandidaten("() [] {} <>") == []


def test_kandidaten_nach_name_sortiert() -> None:
    namen = [k.name for k in finde_kandidaten("(Zeta) (Alpha) (Mitte)")]
    assert namen == ["Alpha", "Mitte", "Zeta"]


def test_kommentare_werden_nicht_erkannt() -> None:
    assert _namen("% (NAME)\n(X)") == {"X": ["rund"]}


def test_nur_innerer_ausdruck_zaehlt() -> None:
    namen = _namen("(A $<$B$>$ C)")
    assert namen == {"B": ["dollar"]}


def test_rund_mit_befehl_im_inneren_bleibt_ein_kandidat() -> None:
    # Ohne Klammerform {…} im Inneren bleibt der äußere runde Ausdruck als Kandidat.
    assert _namen(r"(\textbf{NAME})") == {r"\textbf{NAME}": ["rund"]}


def test_newcommand_koerper_ist_normaler_text() -> None:
    assert _namen(r"\newcommand{\x}{(NAME)}") == {"NAME": ["rund"]}


@pytest.mark.parametrize(
    "vorlage",
    [
        r"\documentclass[12pt]{(NAME)}",
        r"\usepackage[(NAME)]{x}",
        r"\includegraphics[width=2cm]{(NAME)}",
        "\\input\n  {(NAME)}",
        r"\graphicspath{{(NAME)/}}",
        r"\bibliography{(NAME)}",
    ],
)
def test_befehlsparameter_sind_gesperrt(vorlage: str) -> None:
    assert finde_kandidaten(vorlage) == []


def test_befehlsparameter_bereich_umfasst_mehrere_klammern() -> None:
    text = r"\graphicspath{{./bilder/}}"
    assert befehlsparameter_bereiche(text) == [(0, len(text))]


def test_befehlsnamen_werden_nicht_als_praefix_erkannt() -> None:
    # \inputenc ist kein \input. Der Parameter bleibt Kandidat.
    assert _namen(r"\inputenc{(NAME)}") == {"NAME": ["rund"]}


def test_ersetze_mit_wert_und_entfernen() -> None:
    text = "Hallo (VORNAME) und $<$NACHNAME$>$ sowie {ORT}"
    ergebnis = ersetze(text, {"VORNAME": maskiere("A_b"), "NACHNAME": None})
    assert ergebnis == r"Hallo A\_b und  sowie {ORT}"


def test_ersetze_entfernen_mit_klammern() -> None:
    assert ersetze("x(NAME)y", {"NAME": None}) == "xy"


def test_ersetze_mehrfachvorkommen() -> None:
    assert ersetze("(A) (A) (A)", {"A": "1"}) == "1 1 1"


def test_eingesetzter_wert_wird_nicht_erneut_ersetzt() -> None:
    # Der Wert enthält eine Platzhalterform. Sie darf nicht noch einmal ersetzt werden.
    ergebnis = ersetze("(A) (B)", {"A": "(B)", "B": "X"})
    assert ergebnis == "(B) X"


def test_ersetze_laesst_kommentar_unveraendert() -> None:
    text = "% (NAME) bleibt\n(NAME)"
    assert ersetze(text, {"NAME": "Anna"}) == "% (NAME) bleibt\nAnna"


def test_ersetze_laesst_befehlsparameter_unveraendert() -> None:
    text = r"\includegraphics{(NAME)} (NAME)"
    assert ersetze(text, {"NAME": "Anna"}) == r"\includegraphics{(NAME)} Anna"


def test_zeilennummer_der_fundstelle() -> None:
    kandidat = finde_kandidaten("Zeile 1\nZeile 2 (NAME)")[0]
    assert kandidat.fundstellen[0].zeile == 2


def test_referenz_kassenvorlage() -> None:
    """Vergleicht die Kandidaten aus input/Kassenanschreiben_AH.tex mit der versionierten Referenz.

    Fehlt die Referenzdatei, schlägt der Test fehl. Sie wird nicht neu erzeugt.
    """
    assert REFERENZ.is_file(), f"Referenzdatei fehlt: {REFERENZ}. Sie gehört ins Repository."
    vorlage = lese_vorlage(BEISPIEL_TEX)
    ist = [
        {"name": k.name, "markiert": k.markiert, "formen": [f.form for f in k.fundstellen]}
        for k in finde_kandidaten(vorlage)
    ]
    soll = json.loads(REFERENZ.read_text(encoding="utf-8"))
    assert ist == soll


# Feature: serienbrief-tk, Property 5: Befehlsparameter sind unantastbar
@settings(max_examples=100, deadline=None)
@given(st.sampled_from(["documentclass", "usepackage", "includegraphics", "input", "include"]),
       st.text(alphabet="abc", min_size=1, max_size=5))
def test_property_befehlsparameter_unantastbar(befehl: str, name: str) -> None:
    text = f"\\{befehl}{{({name})}}"
    assert finde_kandidaten(text) == []


# Feature: serienbrief-tk, Property 6: Jede Fundstelle gehört zu genau einem Kandidaten
@settings(max_examples=100, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["rund", "dollar"]), st.text(alphabet="ABC", min_size=1, max_size=3)), min_size=1, max_size=6))
def test_property_jede_fundstelle_genau_ein_kandidat(teile: list[tuple[str, str]]) -> None:
    klammern = {"rund": ("(", ")"), "dollar": ("$<$", "$>$")}
    text = " ".join(f"{klammern[f][0]}{n}{klammern[f][1]}" for f, n in teile)
    kandidaten = finde_kandidaten(text)
    gesamt = sum(len(k.fundstellen) for k in kandidaten)
    assert gesamt == len(teile)
    for k in kandidaten:
        for stelle in k.fundstellen:
            assert text[stelle.start:].startswith(klammern[stelle.form][0])


# Feature: serienbrief-tk, Property 3: Eingesetzte Werte werden nicht erneut ersetzt
@settings(max_examples=100, deadline=None)
@given(st.text(alphabet="(){}[]<>ABC ", min_size=0, max_size=20))
def test_property_eingesetzte_werte_nicht_erneut(wert: str) -> None:
    ergebnis = ersetze("(X)", {"X": wert})
    assert ergebnis == wert

# Feature: serienbrief-tk, Property 4: Kommentare bleiben unverändert
@settings(max_examples=100, deadline=None)
@given(st.text(alphabet="(){}[]<>XY ", min_size=1, max_size=30))
def test_property_kommentare_bleiben_unveraendert(kommentar: str) -> None:
    text = "Anfang\n% " + kommentar + "\nEnde"
    ersatz = {name: "Q" for name in ["X", "Y", "XY", " X", "(X)"]}
    assert ersetze(text, ersatz) == text
