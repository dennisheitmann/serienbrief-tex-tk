"""Dateinamen für die Briefe bilden (Requirement 12)."""

from __future__ import annotations

import re
from typing import Any, Mapping

from .zuordnung import anzeigetext

MAX_LAENGE = 120
_UNGUELTIGE_ZEICHEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_GERAETENAMEN = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {
    f"LPT{i}" for i in range(1, 10)
}
_PLATZHALTER = re.compile(r"\{([^{}]+)\}")


def bereinige_name(text: str) -> str:
    """Macht aus einem Text einen gültigen Windows-Dateinamen ohne Endung."""
    name = _UNGUELTIGE_ZEICHEN.sub("_", text).strip(" .")
    if not name:
        return "brief"
    basis = name.split(".")[0].upper()
    if basis in _GERAETENAMEN:
        name = "_" + name
    return name


def muster_spalten(muster: str) -> list[str]:
    """Spaltennamen im Muster `{Spaltenname}` in Reihenfolge des Auftretens."""
    return [treffer.strip() for treffer in _PLATZHALTER.findall(muster)]


def fuelle_muster(muster: str, werte: Mapping[str, Any]) -> str:
    """Ersetzt `{Spalte}` durch den Wert. Keine Maskierung (Requirement 12.3)."""
    return _PLATZHALTER.sub(
        lambda treffer: anzeigetext(werte.get(treffer.group(1).strip())), muster
    )


def eindeutige_namen(namen: list[str]) -> list[str]:
    """Bereinigt, kürzt auf höchstens 120 Zeichen und macht Dubletten eindeutig.

    Dubletten erhalten `_2`, `_3` und so weiter. Der Vergleich ignoriert Groß- und Kleinschreibung.
    Die Grenze gilt auch mit Zähler. Die Endung `.pdf` ist nicht eingerechnet.
    """
    belegt: set[str] = set()
    ergebnis: list[str] = []
    for roh in namen:
        basis = bereinige_name(roh)[:MAX_LAENGE].rstrip(" .") or "brief"
        kandidat = basis
        zaehler = 2
        while kandidat.casefold() in belegt:
            suffix = f"_{zaehler}"
            kandidat = basis[: MAX_LAENGE - len(suffix)].rstrip(" .") + suffix
            zaehler += 1
        belegt.add(kandidat.casefold())
        ergebnis.append(kandidat)
    return ergebnis
