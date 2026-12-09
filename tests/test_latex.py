"""Tests für Vorlage, Kommentare und Maskierung (Requirements 4.6, 6.2, 8.2, 8.3, 15.2)."""

from __future__ import annotations

import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from serienbrief_tk.latex import VorlageFehler, entferne_kommentare, lese_vorlage, maskiere

SONDERZEICHEN = "\\&%$#_{}~^"


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
        ("Müller & Söhne", r"Müller \& Söhne"),
        ("", ""),
    ],
)
def test_maskiere_einzelne_zeichen(eingabe: str, erwartet: str) -> None:
    assert maskiere(eingabe) == erwartet


def test_maskiere_fasst_eingesetzte_ersetzungen_nicht_erneut_an() -> None:
    # \textbackslash{} enthält selbst { und }. Diese Klammern dürfen nicht erneut maskiert werden.
    assert maskiere("\\") == r"\textbackslash{}"


def test_kommentar_wird_durch_leerzeichen_gleicher_laenge_ersetzt() -> None:
    text = "Text % Kommentar\nWeiter"
    ergebnis = entferne_kommentare(text)
    assert len(ergebnis) == len(text)
    assert ergebnis == "Text " + " " * len("% Kommentar") + "\nWeiter"


def test_maskiertes_prozentzeichen_beginnt_keinen_kommentar() -> None:
    text = r"50\% von (NAME)"
    assert entferne_kommentare(text) == text


def test_doppelter_backslash_vor_prozent_ist_kommentar() -> None:
    # `\\` ist ein Zeilenumbruch, das folgende % beginnt einen Kommentar.
    text = "a\\\\%b"
    ergebnis = entferne_kommentare(text)
    assert ergebnis == "a\\\\  "
    assert len(ergebnis) == len(text)


def test_zeilenumbruch_bleibt_erhalten_auch_mit_crlf() -> None:
    text = "x % a\r\ny %b\n"
    ergebnis = entferne_kommentare(text)
    assert ergebnis.count("\n") == 2
    assert ergebnis.count("\r") == 1
    assert len(ergebnis) == len(text)


def test_prozent_am_zeilenende_ohne_text() -> None:
    assert entferne_kommentare("a %\nb") == "a  \nb"


def test_vorlage_utf8_mit_bom(tmp_path) -> None:
    pfad = tmp_path / "v.tex"
    pfad.write_bytes("\ufeffGrüße".encode("utf-8"))
    assert lese_vorlage(pfad) == "Grüße"


def test_vorlage_nicht_utf8(tmp_path) -> None:
    pfad = tmp_path / "v.tex"
    pfad.write_bytes("Grüße".encode("latin-1"))
    with pytest.raises(VorlageFehler) as fehler:
        lese_vorlage(pfad)
    assert "UTF-8" in str(fehler.value)
    assert "v.tex" in str(fehler.value)


def _entmaskiere(text: str) -> str:
    """Kehrt maskiere() um. Jedes Token ist ein Sonderzeichen oder ein Zeichen ohne Sonderbedeutung."""
    tokens = re.findall(
        r"\\textbackslash\{\}|\\textasciitilde\{\}|\\textasciicircum\{\}|\\[&%$#_{}]|.",
        text,
        flags=re.DOTALL,
    )
    ergebnis = []
    for token in tokens:
        if token == r"\textbackslash{}":
            ergebnis.append("\\")
        elif token == r"\textasciitilde{}":
            ergebnis.append("~")
        elif token == r"\textasciicircum{}":
            ergebnis.append("^")
        elif len(token) == 2 and token[0] == "\\":
            ergebnis.append(token[1])
        else:
            ergebnis.append(token)
    return "".join(ergebnis)


@settings(max_examples=100, deadline=None)
@given(st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=60))
def test_property_maskierung_ist_umkehrbar(wert: str) -> None:
    # Feature: serienbrief-tk, Property 1: Maskierung ist umkehrbar
    assert _entmaskiere(maskiere(wert)) == wert


@settings(max_examples=100, deadline=None)
@given(st.text(alphabet=SONDERZEICHEN + "abc ", max_size=60))
def test_property_maskierter_wert_hat_keine_ungeschuetzten_sonderzeichen(wert: str) -> None:
    # Feature: serienbrief-tk, Property 2: Maskierte Werte enthalten keine ungeschützten Sonderzeichen
    ausgabe = maskiere(wert)
    rest = re.sub(
        r"\\textbackslash\{\}|\\textasciitilde\{\}|\\textasciicircum\{\}|\\[&%$#_{}]",
        "",
        ausgabe,
    )
    assert not any(zeichen in SONDERZEICHEN for zeichen in rest)
