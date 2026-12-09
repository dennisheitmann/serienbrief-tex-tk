"""pdflatex suchen und die Einstellungsdatei lesen und schreiben (Requirement 14)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

PROGRAMMNAMEN = ("pdflatex.exe", "pdflatex")


@dataclass(frozen=True)
class Suchergebnis:
    pfad: Path | None
    hinweise: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Einstellungen:
    pdflatex_pfad: str | None = None


def pfad_akzeptieren(pfad: str | Path) -> bool:
    """Akzeptiert nur eine vorhandene Datei namens pdflatex oder pdflatex.exe (Requirement 14.4)."""
    pfad = Path(pfad)
    return pfad.name.lower() in PROGRAMMNAMEN and pfad.is_file()


def _miktex_orte(umgebung: Mapping[str, str]) -> list[Path]:
    orte = []
    for schluessel in ("LOCALAPPDATA", "ProgramFiles"):
        basis = umgebung.get(schluessel)
        if basis:
            if schluessel == "LOCALAPPDATA":
                orte.append(Path(basis) / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64")
            else:
                orte.append(Path(basis) / "MiKTeX" / "miktex" / "bin" / "x64")
    return orte


def finde_pdflatex(
    umgebung: Mapping[str, str], gespeicherter_pfad: str | None = None
) -> Suchergebnis:
    """Sucht pdflatex in dieser Reihenfolge:

    1. PDFLATEX_PFAD (nur, wenn es eine vorhandene Datei ist, sonst Hinweis)
    2. Gespeicherter Pfad aus der Einstellungsdatei (vom Nutzer bewusst gesetzt)
    3. PATH
    4. MiKTeX unter %LOCALAPPDATA% und %ProgramFiles%

    Die Umgebung wird übergeben, damit Tests sie ersetzen können.
    """
    hinweise: list[str] = []

    angegeben = umgebung.get("PDFLATEX_PFAD", "").strip()
    if angegeben:
        if pfad_akzeptieren(angegeben):
            return Suchergebnis(Path(angegeben), hinweise)
        hinweise.append(f"PDFLATEX_PFAD zeigt auf keine gültige pdflatex-Datei: {angegeben}")

    if gespeicherter_pfad and pfad_akzeptieren(gespeicherter_pfad):
        return Suchergebnis(Path(gespeicherter_pfad), hinweise)
    if gespeicherter_pfad:
        hinweise.append("Der gespeicherte pdflatex-Pfad existiert nicht mehr.")

    for verzeichnis in umgebung.get("PATH", "").split(os.pathsep):
        if not verzeichnis.strip():
            continue
        for name in PROGRAMMNAMEN:
            kandidat = Path(verzeichnis.strip()) / name
            if kandidat.is_file():
                return Suchergebnis(kandidat, hinweise)

    for ordner in _miktex_orte(umgebung):
        for name in PROGRAMMNAMEN:
            kandidat = ordner / name
            if kandidat.is_file():
                return Suchergebnis(kandidat, hinweise)

    hinweise.append("pdflatex wurde nicht gefunden. Bitte MiKTeX installieren oder den Pfad angeben.")
    return Suchergebnis(None, hinweise)


def standardpfad(umgebung: Mapping[str, str]) -> Path:
    """`%APPDATA%\\serienbrief-tk\\einstellungen.json`."""
    basis = umgebung.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(basis) / "serienbrief-tk" / "einstellungen.json"


def lade(pfad: Path) -> tuple[Einstellungen, str | None]:
    """Liest die Einstellungen. Fehlende oder defekte Datei: leere Einstellungen und ein Hinweis."""
    pfad = Path(pfad)
    if not pfad.exists():
        return Einstellungen(), None
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            raise ValueError("Die Datei enthält kein JSON-Objekt.")
        wert = daten.get("pdflatex_pfad")
        if wert is not None and not isinstance(wert, str):
            raise ValueError("pdflatex_pfad ist kein Text.")
        return Einstellungen(pdflatex_pfad=wert), None
    except (OSError, ValueError) as fehler:
        return Einstellungen(), f"Die Einstellungen konnten nicht gelesen werden ({fehler}). Es gelten die Standardwerte."


def speichere(einstellungen: Einstellungen, pfad: Path) -> str | None:
    """Schreibt die Einstellungen. Gibt None bei Erfolg, sonst eine Meldung für den Nutzer zurück (P1.8)."""
    pfad = Path(pfad)
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(
            json.dumps({"pdflatex_pfad": einstellungen.pdflatex_pfad}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError as fehler:
        return f"Die Einstellungen konnten nicht gespeichert werden ({fehler})."
    return None
