"""Datensätze auswählen und den Prüfbericht vor dem Lauf erstellen (Requirements 10, 11, 12)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Mapping

from .benennung import muster_spalten
from .excel import Datensatz, Tabelle
from .platzhalter import Kandidat
from .zuordnung import Entscheidung, anzeigetext, formatiere, pruefe_vollstaendig


@dataclass(frozen=True)
class Auswahl:
    """Entweder Zeilen oder ein Filter. Beides zugleich ist nicht zulässig (Requirement 10.2)."""

    modus: str  # "zeilen" oder "filter"
    zeilen: tuple[int, ...] = ()
    filter_spalte: str | None = None
    filter_wert: str | None = None

    def __post_init__(self) -> None:
        if self.modus not in ("zeilen", "filter"):
            raise ValueError(f"Unbekannter Auswahlmodus: {self.modus!r}")
        if self.modus == "zeilen" and self.filter_spalte is not None:
            raise ValueError("Mehrfachauswahl und Filter schließen sich aus.")


@dataclass(frozen=True)
class Meldung:
    art: str  # "sperre" oder "warnung"
    text: str
    excel_zeile: int | None = None
    spalte: str | None = None


@dataclass(frozen=True)
class Pruefbericht:
    sperren: list[Meldung] = field(default_factory=list)
    warnungen: list[Meldung] = field(default_factory=list)

    @property
    def darf_laufen(self) -> bool:
        return not self.sperren


def waehle_datensaetze(tabelle: Tabelle, auswahl: Auswahl) -> list[Datensatz]:
    """Ausgewählte Datensätze in Reihenfolge der Excel-Datei."""
    if auswahl.modus == "zeilen":
        gewaehlt = set(auswahl.zeilen)
        return [d for d in tabelle.datensaetze if d.excel_zeile in gewaehlt]
    if auswahl.filter_spalte is None or auswahl.filter_spalte not in tabelle.spalten:
        return []
    ziel = (auswahl.filter_wert or "").strip().casefold()
    return [
        d
        for d in tabelle.datensaetze
        if anzeigetext(d.werte.get(auswahl.filter_spalte)).casefold() == ziel
    ]


def erstelle_pruefbericht(
    *,
    tabelle: Tabelle,
    kandidaten: list[Kandidat],
    entscheidungen: Mapping[str, Entscheidung],
    auswahl: Auswahl,
    modus: str,
    dateinamenmuster: str | None,
) -> Pruefbericht:
    """Sperren und Warnungen zum aktuellen Stand. Der Lauf ist frei, wenn keine Sperre besteht."""
    sperren: list[Meldung] = []
    warnungen: list[Meldung] = []

    for name in pruefe_vollstaendig(kandidaten, entscheidungen):
        sperren.append(Meldung("sperre", f"Platzhalter „{name}“ hat keine Zuordnung", spalte=None))

    ausgewaehlt = waehle_datensaetze(tabelle, auswahl)
    if not ausgewaehlt:
        if auswahl.modus == "filter":
            sperren.append(Meldung("sperre", "Filter ohne Treffer"))
        else:
            sperren.append(Meldung("sperre", "Keine Datensätze ausgewählt"))

    if modus == "zip":
        if not dateinamenmuster or not dateinamenmuster.strip():
            sperren.append(Meldung("sperre", "Für den ZIP-Modus fehlt ein Dateinamenmuster"))
        else:
            for spalte in muster_spalten(dateinamenmuster):
                if spalte not in tabelle.spalten:
                    sperren.append(
                        Meldung(
                            "sperre",
                            f"Dateinamenmuster: Spalte „{spalte}“ ist im Tabellenblatt nicht vorhanden",
                            spalte=spalte,
                        )
                    )

    # Warnungen je markierter Platzhalter mit Spaltenzuordnung.
    zugeordnet = {
        name: e
        for name, e in entscheidungen.items()
        if e.art == "spalte"
        and any(k.name == name and k.markiert for k in kandidaten)
    }
    fehlende_spalten = {e.spalte for e in zugeordnet.values() if e.spalte not in tabelle.spalten}
    for spalte in sorted(s for s in fehlende_spalten if s):
        warnungen.append(
            Meldung("warnung", f"Spalte „{spalte}“ fehlt im Tabellenblatt, der Platzhalter wird leer ersetzt", spalte=spalte)
        )

    for datensatz in ausgewaehlt:
        for entscheidung in zugeordnet.values():
            spalte = entscheidung.spalte
            if spalte not in tabelle.spalten:
                continue
            ergebnis = formatiere(datensatz.werte.get(spalte), entscheidung.format)
            if ergebnis.warnung == "Leerer Wert":
                warnungen.append(Meldung("warnung", "Leerer Wert", datensatz.excel_zeile, spalte))
            elif ergebnis.warnung:
                warnungen.append(Meldung("warnung", ergebnis.warnung, datensatz.excel_zeile, spalte))

    vorhanden = [e for e in zugeordnet.values() if e.spalte in tabelle.spalten]
    warnungen.extend(_dubletten(ausgewaehlt, vorhanden))
    return Pruefbericht(sperren=sperren, warnungen=warnungen)


def _dubletten(datensaetze: list[Datensatz], entscheidungen: list[Entscheidung]) -> list[Meldung]:
    """Dublette: zwei ausgewählte Datensätze mit gleichen Werten in allen zugeordneten Spalten.

    Die erste Fundstelle bleibt ohne Meldung. Die Datensätze werden nicht entfernt (Requirement 11.6).
    """
    spalten = sorted({e.spalte for e in entscheidungen if e.spalte})
    if not spalten:
        return []
    schluessel = [
        tuple(anzeigetext(d.werte.get(s)) for s in spalten) for d in datensaetze
    ]
    zaehler = Counter(schluessel)
    gesehen: Counter = Counter()
    meldungen = []
    for datensatz, schluessel_wert in zip(datensaetze, schluessel):
        gesehen[schluessel_wert] += 1
        if zaehler[schluessel_wert] > 1 and gesehen[schluessel_wert] > 1:
            meldungen.append(
                Meldung(
                    "warnung",
                    "Dublette: gleiche Werte wie in einem anderen ausgewählten Datensatz",
                    datensatz.excel_zeile,
                )
            )
    return meldungen
