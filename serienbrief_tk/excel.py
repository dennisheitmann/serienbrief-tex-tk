"""Excel-Datei lesend öffnen. Die Datei wird nie verändert (Requirement 2.8)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl


class ExcelFehler(Exception):
    """Basisklasse. Die Meldung ist für den Nutzer gedacht."""


class ExcelNichtLesbar(ExcelFehler):
    def __init__(self, pfad: Path, grund: str = "") -> None:
        self.pfad = Path(pfad)
        meldung = f"Die Datei {self.pfad.name} kann nicht als Excel-Datei (.xlsx) gelesen werden."
        if grund:
            meldung += f" ({grund})"
        super().__init__(meldung)


class ExcelGesperrt(ExcelFehler):
    def __init__(self, pfad: Path) -> None:
        super().__init__(
            f"Die Datei {Path(pfad).name} ist gesperrt. Bitte die Datei in Excel schließen und erneut versuchen."
        )


class KeineDatensaetze(ExcelFehler):
    def __init__(self, blatt: str) -> None:
        super().__init__("Keine Datensätze gefunden")


class DoppelteSpalten(ExcelFehler):
    def __init__(self, namen: list[str]) -> None:
        self.namen = list(namen)
        super().__init__(
            "Doppelte Spaltennamen: " + ", ".join(f"„{n}“" for n in self.namen)
        )


@dataclass(frozen=True)
class Datensatz:
    excel_zeile: int
    werte: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Tabelle:
    blatt: str
    kopfzeile: int
    spalten: list[str]
    datensaetze: list[Datensatz]


def _oeffne(pfad: Path):
    try:
        return openpyxl.load_workbook(pfad, read_only=True, data_only=True)
    except PermissionError as fehler:
        raise ExcelGesperrt(pfad) from fehler
    except OSError as fehler:
        raise ExcelNichtLesbar(pfad, str(fehler)) from fehler
    except Exception as fehler:  # openpyxl wirft je nach Defekt unterschiedliche Typen
        raise ExcelNichtLesbar(pfad, type(fehler).__name__) from fehler


def lese_blaetter(pfad: Path) -> list[str]:
    """Namen aller Tabellenblätter in Reihenfolge der Datei."""
    pfad = Path(pfad)
    arbeitsmappe = _oeffne(pfad)
    try:
        return list(arbeitsmappe.sheetnames)
    finally:
        arbeitsmappe.close()


def _ist_leer(wert: Any) -> bool:
    return wert is None or (isinstance(wert, str) and wert.strip() == "")


def _wert(wert: Any) -> Any:
    """Datumswerte ohne Uhrzeit als date, alles andere unverändert."""
    if isinstance(wert, datetime) and wert.time() == datetime.min.time():
        return wert.date()
    return wert


def _spaltennamen(kopfzeilen_werte: tuple) -> list[str]:
    namen = []
    for index, zelle in enumerate(kopfzeilen_werte):
        if _ist_leer(zelle):
            namen.append(f"Spalte {index + 1}")
        else:
            namen.append(str(zelle).strip())
    return namen


def doppelte_spalten(spalten: list[str]) -> list[str]:
    """Namen, die mehr als einmal vorkommen, in Reihenfolge des ersten Auftretens."""
    zaehler = Counter(spalten)
    gesehen: list[str] = []
    for name in spalten:
        if zaehler[name] > 1 and name not in gesehen:
            gesehen.append(name)
    return gesehen


def lese_tabelle(pfad: Path, blatt: str, kopfzeile: int = 1) -> Tabelle:
    """Liest Spaltennamen aus der Kopfzeile und alle Datensätze darunter.

    Raises:
        ExcelGesperrt, ExcelNichtLesbar: Datei kann nicht geöffnet werden.
        KeineDatensaetze: Blatt enthält keine Zeile mit Inhalt unterhalb der Kopfzeile.
        DoppelteSpalten: zwei Spalten haben nach dem Bereinigen denselben Namen.
    """
    if kopfzeile < 1:
        raise ValueError("Die Kopfzeile ist eine Zeilennummer ab 1.")
    pfad = Path(pfad)
    arbeitsmappe = _oeffne(pfad)
    try:
        if blatt not in arbeitsmappe.sheetnames:
            raise ExcelNichtLesbar(pfad, f"Blatt „{blatt}“ fehlt")
        tabellenblatt = arbeitsmappe[blatt]
        spalten: list[str] | None = None
        datensaetze: list[Datensatz] = []
        for zeilennummer, zeile in enumerate(
            tabellenblatt.iter_rows(values_only=True), start=1
        ):
            if zeilennummer < kopfzeile:
                continue
            if zeilennummer == kopfzeile:
                spalten = _spaltennamen(zeile)
                continue
            if all(_ist_leer(zelle) for zelle in zeile):
                continue
            werte = {
                spalten[index]: _wert(zelle)
                for index, zelle in enumerate(zeile)
                if index < len(spalten)
            }
            datensaetze.append(Datensatz(excel_zeile=zeilennummer, werte=werte))
    except ExcelFehler:
        raise
    except PermissionError as fehler:
        raise ExcelGesperrt(pfad) from fehler
    except Exception as fehler:  # defekter Blattinhalt wirft je nach Defekt unterschiedliche Typen
        raise ExcelNichtLesbar(pfad, type(fehler).__name__) from fehler
    finally:
        arbeitsmappe.close()

    if spalten is None:
        raise KeineDatensaetze(blatt)
    doppelt = doppelte_spalten(spalten)
    if doppelt:
        raise DoppelteSpalten(doppelt)
    if not datensaetze:
        raise KeineDatensaetze(blatt)
    return Tabelle(blatt=blatt, kopfzeile=kopfzeile, spalten=spalten, datensaetze=datensaetze)
