"""Ausgabe als ein PDF oder als ZIP, Prüfung des Ausgabeordners (Requirement 17)."""

from __future__ import annotations

import uuid
import zipfile
from pathlib import Path
from typing import Callable

from pypdf import PdfWriter

from .atomar import atomar


class AusgabeFehler(Exception):
    """Der Ausgabeordner ist nicht nutzbar. Die Meldung ist für den Nutzer gedacht."""


def pruefe_ausgabeordner(ordner: Path) -> None:
    """Legt den Ordner an, falls nötig, und prüft mit einer Testdatei auf Schreibrechte."""
    ordner = Path(ordner)
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        probe = ordner / f".schreibtest_{uuid.uuid4().hex}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as fehler:
        raise AusgabeFehler(
            f"Der Ausgabeordner {ordner} ist nicht beschreibbar: {fehler}"
        ) from fehler


def pruefe_ziel(ziel: Path, rueckfrage: Callable[[Path], bool]) -> None:
    """Bei einer vorhandenen Zieldatei fragt der Aufrufer nach. Ohne Zustimmung bricht die Prüfung ab."""
    ziel = Path(ziel)
    if ziel.exists() and not rueckfrage(ziel):
        raise AusgabeFehler(f"Die Datei {ziel.name} wird nicht überschrieben.")


def fuehre_pdf_zusammen(pfade: list[Path], ziel: Path) -> None:
    """Hängt die PDFs hintereinander. Jeder Brief beginnt auf einer neuen Seite."""
    if not pfade:
        raise AusgabeFehler("Keine PDF-Datei zum Zusammenführen.")
    def schreibe(temp: Path) -> None:
        schreiber = PdfWriter()
        try:
            for pfad in pfade:
                schreiber.append(str(pfad))
            with temp.open("wb") as datei:
                schreiber.write(datei)
        finally:
            schreiber.close()

    atomar(Path(ziel), schreibe)


def schreibe_zip(pfade_mit_namen: list[tuple[str, Path]], ziel: Path) -> None:
    """Schreibt die PDFs in eine ZIP-Datei. Der Name im Archiv ist `<Name>.pdf`."""
    if not pfade_mit_namen:
        raise AusgabeFehler("Keine PDF-Datei für das ZIP.")
    def schreibe(temp: Path) -> None:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archiv:
            for name, pfad in pfade_mit_namen:
                archiv.write(pfad, arcname=f"{name}.pdf")

    atomar(Path(ziel), schreibe)
