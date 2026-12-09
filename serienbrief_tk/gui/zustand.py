"""Zustand der Oberfläche und die Freigabe der Schritte. Ohne Tkinter testbar (Requirement 1)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from ..excel import Tabelle
from ..platzhalter import Kandidat
from ..pruefung import Auswahl, Pruefbericht
from ..zuordnung import Entscheidung, pruefe_vollstaendig

@dataclass
class Zustand:
    vorlage_pfad: Path | None = None
    nachbarn: list[Path] = field(default_factory=list)
    vorlage_text: str | None = None
    kandidaten: list[Kandidat] = field(default_factory=list)
    excel_pfad: Path | None = None
    blatt: str | None = None
    kopfzeile: int = 1
    tabelle: Tabelle | None = None
    entscheidungen: dict[str, Entscheidung] = field(default_factory=dict)
    auswahl: Auswahl | None = None
    ausgabemodus: str = "ein_pdf"  # "ein_pdf" oder "zip"
    dateinamenmuster: str = ""
    ausgabeordner: Path | None = None
    pruefbericht: Pruefbericht | None = None

    def markiere(self, name: str, markiert: bool) -> None:
        """Setzt die Vorausmarkierung eines Kandidaten. Der Prüfbericht wird ungültig."""
        self.kandidaten = [
            replace(k, markiert=markiert) if k.name == name else k for k in self.kandidaten
        ]
        self.pruefbericht = None

    def setze_entscheidung(self, entscheidung: Entscheidung) -> None:
        self.entscheidungen[entscheidung.name] = entscheidung
        self.pruefbericht = None

    def entferne_ungueltige_entscheidungen(self) -> None:
        """Entfernt Zuordnungen auf Spalten, die in der aktuellen Tabelle fehlen (P1.4).

        Die betroffenen Platzhalter gelten danach wieder als unvollständig.
        """
        if self.tabelle is None:
            return
        vorhanden = set(self.tabelle.spalten)
        for name, entscheidung in list(self.entscheidungen.items()):
            if entscheidung.art == "spalte" and entscheidung.spalte not in vorhanden:
                del self.entscheidungen[name]

    def veraendere_excel(self) -> None:
        """Nach Änderung an Excel, Blatt oder Kopfzeile sind Auswahl und Prüfbericht ungültig."""
        self.auswahl = None
        self.pruefbericht = None

def freigegebene_schritte(zustand: Zustand) -> set[int]:
    """Welche Schritte geöffnet werden dürfen."""
    freigegeben = {1}
    if zustand.vorlage_text is not None:
        freigegeben.add(2)
    if zustand.tabelle is not None:
        freigegeben.add(3)
    if zustand.tabelle is not None and zustand.kandidaten:
        freigegeben.add(4)
    if zustand.tabelle is not None and not pruefe_vollstaendig(zustand.kandidaten, zustand.entscheidungen):
        freigegeben.add(5)
    if zustand.pruefbericht is not None and zustand.pruefbericht.darf_laufen:
        freigegeben.add(6)
    return freigegeben
