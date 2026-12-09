"""LaTeX-Vorlage lesen, Kommentare erkennen und Werte für den Quelltext maskieren."""

from __future__ import annotations

import re
from pathlib import Path

# Requirement 8.2. Die Tabelle wird Zeichen für Zeichen in einem Durchgang angewendet,
# deshalb entstehen aus \textbackslash{} keine weiteren Ersetzungen.
_MASKE = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


# Befehle, deren Argument ein Dateiname oder Paketname ist. Gemeinsame Quelle für den
# Platzhalterschutz (platzhalter.py) und die Sicherheitsprüfung (sicherheit.py).
BEFEHLE_MIT_ARGUMENTEN = (
    "documentclass",
    "usepackage",
    "RequirePackage",
    "includegraphics",
    "input",
    "include",
    "graphicspath",
    "bibliographystyle",
    "bibliography",
    "openin",
    "openout",
    "verbatiminput",
    "lstinputlisting",
    "InputIfFileExists",
)
BEFEHLE_MIT_ARGUMENTEN_MUSTER = re.compile(
    r"\\(" + "|".join(BEFEHLE_MIT_ARGUMENTEN) + r")(?![A-Za-z@])"
)


class VorlageFehler(Exception):
    """Die Vorlage kann nicht gelesen werden. Die Meldung ist für den Nutzer gedacht."""


def maskiere(wert: str) -> str:
    """Setzt einen Excel-Wert so in LaTeX ein, dass Sonderzeichen gedruckt werden."""
    return "".join(_MASKE.get(zeichen, zeichen) for zeichen in wert)


def entferne_kommentare(text: str) -> str:
    """Ersetzt Kommentarinhalt durch Leerzeichen gleicher Länge.

    Zeilenumbrüche bleiben erhalten, damit Positionen und Zeilennummern gleich bleiben.
    Ein als `\\%` maskiertes Prozentzeichen beginnt keinen Kommentar.
    """
    ausgabe: list[str] = []
    im_kommentar = False
    i = 0
    while i < len(text):
        zeichen = text[i]
        if im_kommentar:
            ausgabe.append(zeichen if zeichen in "\r\n" else " ")
            if zeichen == "\n":
                im_kommentar = False
            i += 1
            continue
        if zeichen == "\\" and i + 1 < len(text):
            ausgabe.append(text[i : i + 2])
            i += 2
            continue
        if zeichen == "%":
            im_kommentar = True
            ausgabe.append(" ")
        else:
            ausgabe.append(zeichen)
        i += 1
    return "".join(ausgabe)


def lese_vorlage(pfad: Path) -> str:
    """Liest die Vorlage als UTF-8. Ein Byte-Order-Mark am Anfang wird entfernt."""
    pfad = Path(pfad)
    try:
        return pfad.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as fehler:
        raise VorlageFehler(
            f"Die Datei {pfad.name} ist nicht als UTF-8 kodiert. Bitte in UTF-8 speichern."
        ) from fehler
    except OSError as fehler:
        raise VorlageFehler(f"Die Datei {pfad.name} kann nicht gelesen werden: {fehler}") from fehler
