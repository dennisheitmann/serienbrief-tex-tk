"""Tests für Freigabe der Schritte und das Hauptfenster (Requirement 1, 21.1)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from serienbrief_tk.excel import Datensatz, Tabelle
from serienbrief_tk.gui.zustand import Zustand, freigegebene_schritte
from serienbrief_tk.platzhalter import Fundstelle, Kandidat
from serienbrief_tk.pruefung import Auswahl, Pruefbericht
from serienbrief_tk.zuordnung import Entscheidung


def _tabelle() -> Tabelle:
    return Tabelle("Tabelle1", 1, ["NAME"], [Datensatz(2, {"NAME": "x"})])


def _kandidat(name: str = "NAME") -> Kandidat:
    return Kandidat(name, [Fundstelle(0, 1, "rund", 1)], True)


# --- Freigabelogik (ohne Fenster) --------------------------------------------


def test_nur_vorlage_ist_am_anfang_freigegeben() -> None:
    assert freigegebene_schritte(Zustand()) == {1}


def test_excel_nach_vorlage() -> None:
    zustand = Zustand(vorlage_text="(NAME)")
    assert freigegebene_schritte(zustand) == {1, 2}


def test_zuordnung_und_pruefung_nach_excel() -> None:
    zustand = Zustand(vorlage_text="(NAME)", tabelle=_tabelle(), kandidaten=[_kandidat()])
    assert {1, 2, 3, 4} <= freigegebene_schritte(zustand)


def test_vorschau_erst_mit_vollstaendiger_zuordnung() -> None:
    zustand = Zustand(vorlage_text="(NAME)", tabelle=_tabelle(), kandidaten=[_kandidat()])
    assert 5 not in freigegebene_schritte(zustand)
    zustand.entscheidungen["NAME"] = Entscheidung("NAME", "entfernen")
    assert 5 in freigegebene_schritte(zustand)


def test_lauf_braucht_nur_pruefbericht_ohne_sperre(tmp_path: Path) -> None:
    zustand = Zustand(
        vorlage_text="x",
        tabelle=_tabelle(),
        kandidaten=[],
        entscheidungen={},
        auswahl=Auswahl("zeilen", zeilen=(2,)),
        pruefbericht=Pruefbericht(),
    )
    assert 6 in freigegebene_schritte(zustand)
    zustand.pruefbericht = None
    assert 6 not in freigegebene_schritte(zustand)


def test_sperre_im_pruefbericht_verhindert_lauf(tmp_path: Path) -> None:
    from serienbrief_tk.pruefung import Meldung

    zustand = Zustand(
        vorlage_text="x",
        tabelle=_tabelle(),
        ausgabeordner=tmp_path,
        pruefbericht=Pruefbericht(sperren=[Meldung("sperre", "Filter ohne Treffer")]),
    )
    assert 6 not in freigegebene_schritte(zustand)


def test_markierungsaenderung_macht_pruefbericht_ungueltig() -> None:
    zustand = Zustand(vorlage_text="(NAME)", tabelle=_tabelle(), kandidaten=[_kandidat()], pruefbericht=Pruefbericht())
    zustand.markiere("NAME", False)
    assert zustand.pruefbericht is None
    assert zustand.kandidaten[0].markiert is False


def test_entscheidung_macht_pruefbericht_ungueltig() -> None:
    zustand = Zustand(pruefbericht=Pruefbericht())
    zustand.setze_entscheidung(Entscheidung("NAME", "entfernen"))
    assert zustand.pruefbericht is None


def test_entscheidung_auf_fehlende_spalte_wird_entfernt() -> None:
    zustand = Zustand(tabelle=_tabelle())
    zustand.entscheidungen["A"] = Entscheidung("A", "spalte", spalte="NAME")
    zustand.entscheidungen["B"] = Entscheidung("B", "spalte", spalte="ALT")
    zustand.entscheidungen["C"] = Entscheidung("C", "entfernen")
    zustand.entferne_ungueltige_entscheidungen()
    assert set(zustand.entscheidungen) == {"A", "C"}


def test_ohne_tabelle_bleiben_entscheidungen_erhalten() -> None:
    zustand = Zustand()
    zustand.entscheidungen["A"] = Entscheidung("A", "spalte", spalte="ALT")
    zustand.entferne_ungueltige_entscheidungen()
    assert "A" in zustand.entscheidungen


# --- Fenster -----------------------------------------------------------------
# Hinweis: Mehrere Tk-Wurzeln in einem Prozess schlagen unter pytest fehl (Tcl-Init nach destroy).
# Deshalb prüft ein Test alle Fensterfunktionen mit einer einzigen Instanz.


@pytest.mark.gui
def test_hauptfenster_sperrt_und_schaltet_frei(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from serienbrief_tk.gui.fenster import Hauptfenster

    vorlage = tmp_path / "v.tex"
    vorlage.write_text("Hallo (NAME)", encoding="utf-8")
    fenster = Hauptfenster(umgebung={"PATH": ""}, einstellungen_pfad=tmp_path / "e.json")
    try:
        fenster.update()
        assert len(fenster.frames) == 6
        assert set(fenster.frames) == {1, 2, 3, 4, 5, 6}
        zustaende = {nr: str(fenster._notebook.tab(rahmen, "state")) for nr, rahmen in fenster.frames.items()}
        assert zustaende[1] == "normal"
        assert all(zustaende[nr] == "disabled" for nr in range(2, 7))

        fenster.frames[1].lade_vorlage(vorlage)
        fenster.update()
        assert str(fenster._notebook.tab(fenster.frames[2], "state")) == "normal"
        assert [k.name for k in fenster.zustand.kandidaten] == ["NAME"]

        # Fehlerpfad des Laufs (P1.1): Ein Fehler im Lauf sperrt den Button nicht.
        from serienbrief_tk import lauf as lauf_modul
        from serienbrief_tk.einstellungen import Suchergebnis
        from serienbrief_tk.excel import Datensatz, Tabelle
        from serienbrief_tk.gui import schritte
        from serienbrief_tk.pruefung import Auswahl, Pruefbericht

        fenster.zustand.tabelle = Tabelle("Tabelle1", 1, ["NAME"], [Datensatz(2, {"NAME": "x"})])
        fenster.zustand.auswahl = Auswahl("zeilen", zeilen=(2,))
        fenster.zustand.pruefbericht = Pruefbericht()
        fenster.zustand.ausgabeordner = tmp_path / "ausgabe"
        lauf_rahmen = fenster.frames[6]
        lauf_rahmen.ordner.insert(0, str(tmp_path / "ausgabe"))
        monkeypatch.setattr(fenster, "pdflatex_suche", lambda: Suchergebnis(tmp_path / "pdflatex.exe"))

        def fehler_im_lauf(**_kwargs):
            raise RuntimeError("simulierter Fehler")

        meldungen: list[str] = []
        monkeypatch.setattr(lauf_modul, "fuehre_lauf_aus", fehler_im_lauf)
        monkeypatch.setattr(schritte.messagebox, "showerror", lambda titel, text: meldungen.append(titel))
        lauf_rahmen._starte()
        # Der Lauf läuft im Hintergrund. Die Nachrichten werden im Hauptthread abgeholt (P-Hintergrundlauf).
        import time

        for _ in range(100):
            lauf_rahmen._pruefe_nachrichten()
            if not lauf_rahmen._laeuft:
                break
            fenster.update()
            time.sleep(0.05)
        assert meldungen == ["Lauf abgebrochen"]
        assert str(lauf_rahmen.start.cget("state")) == "normal"

        # Reitersperre während des Laufs (P1.3): alle Reiter gesperrt, danach wieder freigegeben.
        fenster.sperre_alle_reiter()
        fenster.update()
        # Während des Laufs bleibt nur der Lauf-Reiter offen (Änderung nach Rückmeldung).
        assert str(fenster._notebook.tab(fenster.frames[6], "state")) == "normal"
        assert all(str(fenster._notebook.tab(fenster.frames[nr], "state")) == "disabled" for nr in range(1, 6))
        fenster.gib_reiter_frei()
        fenster.update()
        assert str(fenster._notebook.tab(fenster.frames[1], "state")) == "normal"
        assert str(fenster._notebook.tab(fenster.frames[2], "state")) == "normal"

        # Excel-Wechsel verwirft Zuordnungen auf fehlende Spalten (P1.4), über die Oberfläche.
        fenster.zustand.entscheidungen["ORT"] = Entscheidung("ORT", "spalte", spalte="ALT")
        fenster.zustand.entscheidungen["NAME"] = Entscheidung("NAME", "spalte", spalte="NAME")
        neue_tabelle = Tabelle("Tabelle1", 1, ["NAME"], [Datensatz(2, {"NAME": "x"})])
        monkeypatch.setattr(schritte.excel, "lese_tabelle", lambda *_a, **_k: neue_tabelle)
        fenster.zustand.excel_pfad = tmp_path / "neu.xlsx"
        excel_rahmen = fenster.frames[2]
        excel_rahmen.blatt.set("Tabelle1")
        excel_rahmen._lese()
        assert "ORT" not in fenster.zustand.entscheidungen
        assert "NAME" in fenster.zustand.entscheidungen

        # Excel-Fehler setzt keinen Pfad (P1.5).
        defekt = tmp_path / "defekt.xlsx"
        defekt.write_text("kein Excel", encoding="utf-8")
        monkeypatch.setattr(schritte.filedialog, "askopenfilename", lambda **_k: str(defekt))
        fenster.frames[2]._waehle()
        assert fenster.zustand.excel_pfad is None

        # Defekte Einstellungsdatei: der Hinweis erscheint im Suchergebnis (P1.8).
        # Aufruf über die Klasse, weil die Instanz oben durch einen Stub ersetzt wurde.
        defekte_einstellungen = tmp_path / "defekt.json"
        defekte_einstellungen.write_text("{kaputt", encoding="utf-8")
        fenster._einstellungen_pfad = defekte_einstellungen
        fenster._pdflatex = None  # Zwischenspeicher leeren, sonst liefert die Suche den alten Stand (P4.7)
        suche = Hauptfenster.pdflatex_suche(fenster)
        assert any("Standardwerte" in h for h in suche.hinweise)

        # Fehlender Datensatz in der Vorschau erzeugt eine Meldung statt eines Absturzes (P1.7).
        # Der defekte Excel-Versuch oben hat die Tabelle geleert (P1.5). Für die Vorschau wird sie neu gesetzt.
        fenster.zustand.tabelle = Tabelle("Tabelle1", 1, ["NAME"], [Datensatz(2, {"NAME": "x"})])
        vorschau_rahmen = fenster.frames[5]
        vorschau_rahmen.zeile.set("99: nicht vorhanden")
        vorschau_rahmen._erzeuge()
        assert "nicht mehr vorhanden" in str(vorschau_rahmen.meldung.cget("text"))

        # Zwischenspeicher der pdflatex-Suche (P4.7): Die Suche läuft nur einmal, bis ein Pfad gespeichert wird.
        from serienbrief_tk import einstellungen as einst_modul

        zaehler = {"n": 0}
        echte_suche = einst_modul.finde_pdflatex

        def zaehle(umgebung, pfad=None):
            zaehler["n"] += 1
            return echte_suche(umgebung, pfad)

        monkeypatch.setattr(einst_modul, "finde_pdflatex", zaehle)
        fenster._pdflatex = None
        Hauptfenster.pdflatex_suche(fenster)
        Hauptfenster.pdflatex_suche(fenster)
        assert zaehler["n"] == 1
        fenster.speichere_pdflatex(str(tmp_path / "pdflatex.exe"))
        Hauptfenster.pdflatex_suche(fenster)
        assert zaehler["n"] == 2

        # Arbeitsordner der Vorschau wird beim Schließen gelöscht (P4.5).
        vorschau_rahmen._arbeitsordner = tempfile.TemporaryDirectory(prefix="vorschau_test_", dir=tmp_path)
        ordner_name = vorschau_rahmen._arbeitsordner.name
        assert Path(ordner_name).is_dir()
        vorschau_rahmen._raeume_auf()
        assert not Path(ordner_name).exists()
    finally:
        fenster.destroy()