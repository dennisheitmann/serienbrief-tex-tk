"""Tests für Zuordnung, Werteformate, Auswahl, Prüfbericht und Dateinamen (Requirements 9 bis 12)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from serienbrief_tk.benennung import (
    MAX_LAENGE,
    bereinige_name,
    eindeutige_namen,
    fuelle_muster,
    muster_spalten,
)
from serienbrief_tk.excel import Datensatz, Tabelle
from serienbrief_tk.platzhalter import Fundstelle, Kandidat
from serienbrief_tk.pruefung import Auswahl, erstelle_pruefbericht, waehle_datensaetze
from serienbrief_tk.zuordnung import (
    Entscheidung,
    ersatztext,
    formatiere,
    pruefe_vollstaendig,
)


def _kandidat(name: str, markiert: bool = True) -> Kandidat:
    return Kandidat(
        name=name,
        fundstellen=[Fundstelle(start=0, ende=1, form="rund", zeile=1)],
        markiert=markiert,
    )


def _tabelle(*zeilen: dict, spalten: list[str] | None = None) -> Tabelle:
    spalten = spalten or list(zeilen[0].keys())
    return Tabelle(
        blatt="Tabelle1",
        kopfzeile=1,
        spalten=spalten,
        datensaetze=[Datensatz(excel_zeile=i + 2, werte=z) for i, z in enumerate(zeilen)],
    )


# --- Zuordnung und Formate ---------------------------------------------------


def test_markierter_platzhalter_ohne_entscheidung_fehlt() -> None:
    kandidaten = [_kandidat("A"), _kandidat("B", markiert=False)]
    assert pruefe_vollstaendig(kandidaten, {}) == ["A"]
    assert pruefe_vollstaendig(kandidaten, {"A": Entscheidung("A", "entfernen")}) == []


def test_entscheidung_ohne_spalte_ist_ungueltig() -> None:
    with pytest.raises(ValueError):
        Entscheidung("A", "spalte", spalte=None)


@pytest.mark.parametrize(
    ("wert", "format", "erwartet"),
    [
        (1234.5, "zahl", "1.234,50"),
        (0, "zahl", "0,00"),
        (-1234.567, "zahl", "-1.234,57"),
        (0.005, "zahl", "0,01"),
        (-0.001, "zahl", "0,00"),
        (12, "waehrung", "12,00 €"),
        (Decimal("999.999"), "waehrung", "1.000,00 €"),
        (date(1960, 3, 7), "datum", "07.03.1960"),
        (datetime(1960, 3, 7, 0, 0), "datum", "07.03.1960"),
        ("07.03.1960", "datum", "07.03.1960"),
        ("Basel", "unformatiert", "Basel"),
        (12.0, "unformatiert", "12"),
    ],
)
def test_formate(wert, format: str, erwartet: str) -> None:
    ergebnis = formatiere(wert, format)
    assert ergebnis.text == erwartet
    assert ergebnis.warnung is None


@pytest.mark.parametrize(
    ("wert", "format", "text"),
    [
        ("abc", "zahl", "abc"),
        (True, "zahl", "True"),
        ("nicht ein Datum", "datum", "nicht ein Datum"),
        (date(1960, 3, 7), "zahl", "07.03.1960"),
    ],
)
def test_nicht_umsetzbarer_wert_bleibt_unformatiert_mit_warnung(wert, format: str, text: str) -> None:
    ergebnis = formatiere(wert, format)
    assert ergebnis.text == text
    assert ergebnis.warnung


@pytest.mark.parametrize("wert", [None, "", "   "])
def test_leerer_wert_gibt_warnung(wert) -> None:
    ergebnis = formatiere(wert, "unformatiert")
    assert ergebnis.text == ""
    assert ergebnis.warnung == "Leerer Wert"


def test_ersatztext_maskiert_und_ersetzt_zeilenumbruch() -> None:
    entscheidung = Entscheidung("NAME", "spalte", spalte="NAME")
    datensatz = Datensatz(2, {"NAME": "Müller & Söhne\nGmbH"})
    assert ersatztext(entscheidung, datensatz) == r"Müller \& Söhne GmbH"


def test_ersatztext_entfernen_ist_none() -> None:
    assert ersatztext(Entscheidung("X", "entfernen"), Datensatz(2, {})) is None


def test_ersatztext_fehlende_spalte_ist_leer() -> None:
    entscheidung = Entscheidung("X", "spalte", spalte="FEHLT")
    assert ersatztext(entscheidung, Datensatz(2, {"A": 1})) == ""


@settings(max_examples=100, deadline=None)
@given(st.decimals(min_value=-10**9, max_value=10**9, places=2, allow_nan=False, allow_infinity=False))
def test_property_zahlenformat_ist_umkehrbar(zahl: Decimal) -> None:
    # Feature: serienbrief-tk, Property 15: Zahlenformat ist umkehrbar
    text = formatiere(zahl, "zahl").text
    zurueck = Decimal(text.replace(".", "").replace(",", "."))
    assert zurueck == zahl.quantize(Decimal("0.01"))


# --- Auswahl -----------------------------------------------------------------


def test_zeilen_auswahl_in_excel_reihenfolge() -> None:
    tabelle = _tabelle({"A": 1}, {"A": 2}, {"A": 3})
    gewaehlt = waehle_datensaetze(tabelle, Auswahl("zeilen", zeilen=(4, 2)))
    assert [d.excel_zeile for d in gewaehlt] == [2, 4]


def test_filter_ignoriert_gross_kleinschreibung_und_randleerzeichen() -> None:
    tabelle = _tabelle({"ORT": " Basel "}, {"ORT": "bern"}, {"ORT": "BASEL"})
    gewaehlt = waehle_datensaetze(tabelle, Auswahl("filter", filter_spalte="ORT", filter_wert="basel"))
    assert [d.excel_zeile for d in gewaehlt] == [2, 4]


def test_filter_vergleicht_datum_als_text() -> None:
    tabelle = _tabelle({"GEB": date(1960, 3, 7)}, {"GEB": date(1961, 1, 1)})
    gewaehlt = waehle_datensaetze(tabelle, Auswahl("filter", filter_spalte="GEB", filter_wert="07.03.1960"))
    assert [d.excel_zeile for d in gewaehlt] == [2]


def test_filter_ohne_treffer_ist_leer() -> None:
    tabelle = _tabelle({"ORT": "Basel"})
    assert waehle_datensaetze(tabelle, Auswahl("filter", filter_spalte="ORT", filter_wert="Nirgendwo")) == []


def test_zeilen_und_filter_schliessen_sich_aus() -> None:
    with pytest.raises(ValueError):
        Auswahl("zeilen", zeilen=(2,), filter_spalte="ORT")


# --- Prüfbericht -------------------------------------------------------------


def _bericht(tabelle, kandidaten, entscheidungen, auswahl, modus="pdf", muster=None):
    return erstelle_pruefbericht(
        tabelle=tabelle,
        kandidaten=kandidaten,
        entscheidungen=entscheidungen,
        auswahl=auswahl,
        modus=modus,
        dateinamenmuster=muster,
    )


def test_sperre_bei_fehlender_entscheidung() -> None:
    tabelle = _tabelle({"A": "x"})
    bericht = _bericht(tabelle, [_kandidat("NAME")], {}, Auswahl("zeilen", zeilen=(2,)))
    assert not bericht.darf_laufen
    assert "NAME" in bericht.sperren[0].text


def test_sperre_bei_leerer_auswahl_und_filter_ohne_treffer() -> None:
    tabelle = _tabelle({"A": "x"})
    leer = _bericht(tabelle, [], {}, Auswahl("zeilen", zeilen=()))
    assert leer.sperren[0].text == "Keine Datensätze ausgewählt"
    filter_ = _bericht(tabelle, [], {}, Auswahl("filter", filter_spalte="A", filter_wert="y"))
    assert filter_.sperren[0].text == "Filter ohne Treffer"


def test_sperre_bei_unbekanntem_dateinamenmuster_nennt_spalte() -> None:
    tabelle = _tabelle({"NAME": "x"})
    bericht = _bericht(
        tabelle, [], {}, Auswahl("zeilen", zeilen=(2,)), modus="zip", muster="{NAME}_{FEHLT}"
    )
    assert any("FEHLT" in s.text and s.spalte == "FEHLT" for s in bericht.sperren)


def test_sperre_bei_fehlendem_muster_im_zip() -> None:
    tabelle = _tabelle({"NAME": "x"})
    bericht = _bericht(tabelle, [], {}, Auswahl("zeilen", zeilen=(2,)), modus="zip", muster="")
    assert not bericht.darf_laufen


def test_warnung_fehlende_spalte_laesst_lauf_zu() -> None:
    tabelle = _tabelle({"NAME": "x"})
    kandidaten = [_kandidat("ORT")]
    entscheidungen = {"ORT": Entscheidung("ORT", "spalte", spalte="FEHLT")}
    bericht = _bericht(tabelle, kandidaten, entscheidungen, Auswahl("zeilen", zeilen=(2,)))
    assert bericht.darf_laufen
    assert any("FEHLT" in w.text for w in bericht.warnungen)


def test_warnung_leerer_wert_mit_zeile_und_spalte() -> None:
    tabelle = _tabelle({"NAME": "x"}, {"NAME": None})
    entscheidungen = {"NAME": Entscheidung("NAME", "spalte", spalte="NAME")}
    bericht = _bericht(tabelle, [_kandidat("NAME")], entscheidungen, Auswahl("zeilen", zeilen=(2, 3)))
    assert bericht.darf_laufen
    leere = [w for w in bericht.warnungen if w.text == "Leerer Wert"]
    assert [(w.excel_zeile, w.spalte) for w in leere] == [(3, "NAME")]


def test_warnung_nicht_umsetzbarer_wert() -> None:
    tabelle = _tabelle({"BETRAG": "viel"})
    entscheidungen = {"B": Entscheidung("B", "spalte", spalte="BETRAG", format="zahl")}
    bericht = _bericht(tabelle, [_kandidat("B")], entscheidungen, Auswahl("zeilen", zeilen=(2,)))
    assert bericht.darf_laufen
    assert any(w.excel_zeile == 2 and w.spalte == "BETRAG" for w in bericht.warnungen)


def test_dublette_mit_identischen_werten_in_allen_zugeordneten_spalten() -> None:
    tabelle = _tabelle({"A": "x", "B": "y"}, {"A": "x", "B": "y"})
    entscheidungen = {
        "A": Entscheidung("A", "spalte", spalte="A"),
        "B": Entscheidung("B", "spalte", spalte="B"),
    }
    kandidaten = [_kandidat("A"), _kandidat("B")]
    bericht = _bericht(tabelle, kandidaten, entscheidungen, Auswahl("zeilen", zeilen=(2, 3)))
    dubletten = [w for w in bericht.warnungen if w.text.startswith("Dublette")]
    assert [w.excel_zeile for w in dubletten] == [3]


def test_keine_dublette_wenn_nur_eine_spalte_gleich_ist() -> None:
    tabelle = _tabelle({"A": "x", "B": "y"}, {"A": "x", "B": "z"})
    entscheidungen = {
        "A": Entscheidung("A", "spalte", spalte="A"),
        "B": Entscheidung("B", "spalte", spalte="B"),
    }
    kandidaten = [_kandidat("A"), _kandidat("B")]
    bericht = _bericht(tabelle, kandidaten, entscheidungen, Auswahl("zeilen", zeilen=(2, 3)))
    assert not [w for w in bericht.warnungen if w.text.startswith("Dublette")]


@settings(max_examples=100, deadline=None)
@given(st.booleans(), st.booleans())
def test_property_lauf_gate_bei_fehlenden_entscheidungen(markiert: bool, entschieden: bool) -> None:
    # Feature: serienbrief-tk, Property 7: Lauf-Sperre bei fehlenden Entscheidungen
    tabelle = _tabelle({"A": "x"})
    kandidaten = [_kandidat("NAME", markiert=markiert)]
    entscheidungen = {"NAME": Entscheidung("NAME", "entfernen")} if entschieden else {}
    bericht = _bericht(tabelle, kandidaten, entscheidungen, Auswahl("zeilen", zeilen=(2,)))
    sperre = markiert and not entschieden
    assert bericht.darf_laufen == (not sperre)


# --- Dateinamen --------------------------------------------------------------


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [
        ("Name: Muster?", "Name_ Muster_"),
        ("  .punkt.  ", "punkt"),
        ("", "brief"),
        ("   ", "brief"),
        ("CON", "_CON"),
        ("lpt1.txt", "_lpt1.txt"),
        ("COM9", "_COM9"),
        ("CONSOLE", "CONSOLE"),
        ("a\tb", "a_b"),
    ],
)
def test_bereinige_name(eingabe: str, erwartet: str) -> None:
    assert bereinige_name(eingabe) == erwartet


def test_muster_spalten_und_fuellen_ohne_maskierung() -> None:
    muster = "{NAME}_{ORT}"
    assert muster_spalten(muster) == ["NAME", "ORT"]
    assert fuelle_muster(muster, {"NAME": "A & B", "ORT": "Basel"}) == "A & B_Basel"


def test_eindeutige_namen_mit_zaehler_und_gross_kleinschreibung() -> None:
    assert eindeutige_namen(["Anna", "anna", "ANNA"]) == ["Anna", "anna_2", "ANNA_3"]


def test_eindeutige_namen_kuerzt_auf_120_zeichen() -> None:
    lang = "x" * 200
    namen = eindeutige_namen([lang, lang])
    assert len(namen[0]) == MAX_LAENGE
    assert len(namen[1]) <= MAX_LAENGE
    assert namen[1].endswith("_2")



# Feature: serienbrief-tk, Property 9: Dateinamen sind gültig und eindeutig
@settings(max_examples=100, deadline=None)
@given(
    st.lists(
        st.lists(st.sampled_from(list('ab. <>:"/\\|?*') + ["CON", "NUL", "x" * 30]), max_size=12).map("".join),
        min_size=1,
        max_size=5,
    )
)
def test_property_dateinamen_gueltig_und_eindeutig(roh: list[str]) -> None:
    namen = eindeutige_namen(roh)
    assert len({n.casefold() for n in namen}) == len(namen)
    for name in namen:
        assert 0 < len(name) <= MAX_LAENGE
        assert not any(z in name for z in '<>:"/\\|?*')
        assert name == name.strip(" .")

# Feature: serienbrief-tk, Property 8: Auswahl ist exklusiv und korrekt
@settings(max_examples=100, deadline=None)
@given(st.lists(st.integers(min_value=2, max_value=50), max_size=5), st.text(alphabet="ab", min_size=1, max_size=3))
def test_property_auswahl_ist_exklusiv(zeilen: list[int], wert: str) -> None:
    # Feature: serienbrief-tk, Property 8: Auswahl ist exklusiv und korrekt
    with pytest.raises(ValueError):
        Auswahl("zeilen", zeilen=tuple(zeilen), filter_spalte="A")
    filter_auswahl = Auswahl("filter", filter_spalte="A", filter_wert=wert)
    assert filter_auswahl.zeilen == ()
    tabelle = _tabelle(*[{"A": wert}, {"A": "zz"}])
    alle = [d.excel_zeile for d in waehle_datensaetze(tabelle, filter_auswahl)]
    assert alle == [2]
