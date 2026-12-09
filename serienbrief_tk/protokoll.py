"""Protokoll des Laufs als CSV (Requirement 18)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .atomar import atomar

STATUS_WERTE = ("erfolgreich", "erfolgreich mit Warnung", "fehlgeschlagen")
KOPFZEILE = ["Excel-Zeile", "Ausgabedatei", "Status", "Hinweis"]


@dataclass(frozen=True)
class BriefStatus:
    excel_zeile: int
    ausgabedatei: str | None
    status: str
    hinweise: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in STATUS_WERTE:
            raise ValueError(f"Unbekannter Status: {self.status!r}")


# Zeichen, mit denen Tabellenprogramme eine Zelle als Formel auswerten (CSV-Injection).
_FORMEL_PRAEFIXE = ("=", "+", "-", "@", "\t", "\r")


def _neutralisiere(zelle: str) -> str:
    """Stellt einen Apostroph vor Zellen, die als Formel gelesen werden könnten."""
    if zelle.startswith(_FORMEL_PRAEFIXE):
        return "'" + zelle
    return zelle


def protokolldateiname(jetzt: datetime) -> str:
    return f"protokoll_{jetzt:%Y%m%d_%H%M%S}.csv"


def schreibe_protokoll(
    ergebnisse: list[BriefStatus], ordner: Path, jetzt: datetime | None = None
) -> Path:
    """Schreibt die CSV mit UTF-8-BOM und Semikolon. Feldtrennung übernimmt das csv-Modul."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / protokolldateiname(jetzt or datetime.now())
    def schreibe(temp: Path) -> None:
        with temp.open("w", encoding="utf-8-sig", newline="") as datei:
            schreiber = csv.writer(datei, delimiter=";")
            schreiber.writerow(KOPFZEILE)
            for eintrag in ergebnisse:
                schreiber.writerow(
                    [
                        eintrag.excel_zeile,
                        _neutralisiere(eintrag.ausgabedatei or ""),
                        eintrag.status,
                        _neutralisiere("; ".join(eintrag.hinweise)),
                    ]
                )

    atomar(pfad, schreibe)
    return pfad
