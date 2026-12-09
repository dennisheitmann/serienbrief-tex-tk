"""Platzhalter den Excel-Spalten zuordnen und die Werte formatieren (Requirement 9)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Iterable, Mapping

from .excel import Datensatz
from .latex import maskiere
from .platzhalter import Kandidat

FORMATE = ("unformatiert", "datum", "zahl", "waehrung")

_DATUM_TEXT = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
_ZEILENUMBRUCH = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Entscheidung:
    name: str
    art: str  # "spalte" oder "entfernen"
    spalte: str | None = None
    format: str = "unformatiert"

    def __post_init__(self) -> None:
        if self.art not in ("spalte", "entfernen"):
            raise ValueError(f"Unbekannte Entscheidung: {self.art!r}")
        if self.art == "spalte" and not self.spalte:
            raise ValueError("Eine Spaltenzuordnung braucht einen Spaltennamen.")
        if self.format not in FORMATE:
            raise ValueError(f"Unbekanntes Werteformat: {self.format!r}")


@dataclass(frozen=True)
class Formatergebnis:
    text: str
    warnung: str | None = None


def pruefe_vollstaendig(
    kandidaten: Iterable[Kandidat], entscheidungen: Mapping[str, Entscheidung]
) -> list[str]:
    """Namen der markierten Platzhalter ohne Entscheidung (Requirement 9.1 und 9.2)."""
    return [
        k.name
        for k in kandidaten
        if k.markiert and k.name not in entscheidungen
    ]


def anzeigetext(wert: Any) -> str:
    """Text eines Excel-Werts für Vergleich, Dateinamen und Protokoll. Datum als dd.mm.yyyy."""
    if wert is None:
        return ""
    if isinstance(wert, datetime):
        wert = wert.date()
    if isinstance(wert, date):
        return wert.strftime("%d.%m.%Y")
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    return str(wert).strip()


def _zahl(wert: Any) -> Decimal | None:
    if isinstance(wert, bool):
        return None
    if isinstance(wert, int):
        return Decimal(wert)
    if isinstance(wert, float):
        if not math.isfinite(wert):
            return None
        return Decimal(str(wert))
    if isinstance(wert, Decimal):
        return wert
    return None


def _deutsche_zahl(zahl: Decimal) -> str:
    gerundet = zahl.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if gerundet == 0:
        gerundet = Decimal("0.00")
    text = f"{abs(gerundet):,.2f}".translate(str.maketrans(",.", ".,"))
    return ("-" if gerundet < 0 else "") + text


def _datum(wert: Any) -> date | None:
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    if isinstance(wert, str):
        treffer = _DATUM_TEXT.match(wert.strip())
        if treffer:
            try:
                return datetime.strptime(wert.strip(), "%d.%m.%Y").date()
            except ValueError:
                return None
    return None


def formatiere(wert: Any, format: str) -> Formatergebnis:
    """Wert nach Werteformat ausgeben (Requirement 9.3 bis 9.7).

    Leere Werte ergeben leeren Text und eine Warnung. Ein Wert, der sich nicht umsetzen lässt,
    erscheint unformatiert und erzeugt ebenfalls eine Warnung.
    """
    if wert is None or (isinstance(wert, str) and wert.strip() == ""):
        return Formatergebnis("", "Leerer Wert")
    if format == "unformatiert":
        return Formatergebnis(anzeigetext(wert))
    if format == "datum":
        datum = _datum(wert)
        if datum is None:
            return Formatergebnis(anzeigetext(wert), "Wert ist kein Datum, unformatiert ausgegeben")
        return Formatergebnis(datum.strftime("%d.%m.%Y"))
    zahl = _zahl(wert)
    if zahl is None:
        return Formatergebnis(anzeigetext(wert), "Wert ist keine Zahl, unformatiert ausgegeben")
    text = _deutsche_zahl(zahl)
    if format == "waehrung":
        text += " €"
    return Formatergebnis(text)


def ersatztext(entscheidung: Entscheidung, datensatz: Datensatz) -> str | None:
    """Fertiger Ersatztext für eine Fundstelle. `None` bedeutet: Platzhalter entfernen.

    Reihenfolge: Formatieren, Zeilenumbrüche durch Leerzeichen ersetzen, maskieren (Requirement 8).
    Fehlt die Spalte im Datensatz, ergibt sich ein leerer Text.
    """
    if entscheidung.art == "entfernen":
        return None
    wert = datensatz.werte.get(entscheidung.spalte or "")
    text = formatiere(wert, entscheidung.format).text
    text = _ZEILENUMBRUCH.sub(" ", text)
    return maskiere(text)
