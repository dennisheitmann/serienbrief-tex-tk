"""Erzeugt input/testdaten.xlsx mit fiktiven Datensaetzen fuer die Tests.

Aufruf (im Ordner tk/):
    python tests/erzeuge_testdaten.py
"""

from __future__ import annotations

from pathlib import Path

import openpyxl

ZIEL = Path(__file__).resolve().parents[1] / "input" / "testdaten.xlsx"
ANZAHL = 79
KOPF = ["VORNAME", "NACHNAME", "STRASSE", "PLZ", "WOHNORT"]


def main() -> None:
    mappe = openpyxl.Workbook()
    blatt = mappe.active
    blatt.title = "Tabelle1"
    blatt.append(KOPF)
    for n in range(1, ANZAHL + 1):
        blatt.append(["Test", f"Person {n:03d}", "Musterweg 1", "12345", "Musterstadt"])
    ZIEL.parent.mkdir(exist_ok=True)
    mappe.save(ZIEL)
    print(f"Geschrieben: {ZIEL} ({ANZAHL} Datensaetze)")


if __name__ == "__main__":
    main()