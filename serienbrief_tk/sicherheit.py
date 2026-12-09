"""Sicherheitsprüfungen für Dateinamen und den LaTeX-Quelltext (Requirements 4.3, 5, 15).

Die Prüfung ist eine Schutzschicht zusätzlich zu `-no-shell-escape`. Sie erkennt
Befehle, die aus einer fremden Vorlage Dateien lesen oder schreiben oder Programme starten.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .latex import BEFEHLE_MIT_ARGUMENTEN_MUSTER, VorlageFehler, entferne_kommentare, lese_vorlage


@dataclass(frozen=True)
class Verstoss:
    befehl: str
    pfad: str
    grund: str


def reduziere_dateiname(name: str) -> str:
    """Nur der letzte Namensteil ohne Verzeichnisanteile. Leere Namen und `..` sind ungültig."""
    letzter = re.split(r"[\\/]", name)[-1].strip()
    if not letzter or ".." in name:
        raise ValueError(f"Ungültiger Dateiname: {name!r}")
    return letzter


_WRITE18 = re.compile(r"\\write\s*18(?!\d)")


def _argument(text: str, position: int) -> tuple[str, int] | None:
    """Liest das Argument eines Befehls: `{…}` oder das nächste Wort. Gibt Text und Ende zurück."""
    i = position
    while i < len(text) and text[i].isspace():
        i += 1
    if i < len(text) and text[i] == "[":
        ende = text.find("]", i)
        if ende == -1:
            return None
        i = ende + 1
        while i < len(text) and text[i].isspace():
            i += 1
    if i >= len(text):
        return None
    if text[i] == "{":
        tiefe = 0
        for index in range(i, len(text)):
            if text[index] == "{":
                tiefe += 1
            elif text[index] == "}":
                tiefe -= 1
                if tiefe == 0:
                    return text[i + 1 : index].strip(), index + 1
        return None
    treffer = re.match(r"\S+", text[i:])
    if not treffer:
        return None
    return treffer.group(0), i + treffer.end()


def _pfad_grund(pfad: str) -> str | None:
    if ".." in pfad:
        return "enthält .."
    if pfad.startswith(("/", "\\")):
        return "absoluter Pfad"
    if re.match(r"^[A-Za-z]:", pfad):
        return "Laufwerksbuchstabe"
    if "~" in pfad:
        return "Pfad mit ~"
    return None


def pruefe_quelltext(text: str) -> list[Verstoss]:
    """Verstöße gegen die Sicherheitsregeln. Kommentare werden vorher entfernt (Requirement 15.2)."""
    bereinigt = entferne_kommentare(text)
    verstoesse: list[Verstoss] = []
    for treffer in _WRITE18.finditer(bereinigt):
        verstoesse.append(Verstoss(befehl="\\write18", pfad="", grund="Shell-Aufruf ist unzulässig"))
    for treffer in BEFEHLE_MIT_ARGUMENTEN_MUSTER.finditer(bereinigt):
        argument = _argument(bereinigt, treffer.end())
        if argument is None:
            continue
        pfad, _ende = argument
        grund = _pfad_grund(pfad)
        if grund:
            verstoesse.append(Verstoss(befehl=f"\\{treffer.group(1)}", pfad=pfad, grund=grund))
    return verstoesse


_VERWEIS = re.compile(
    r"\\(includegraphics|input|include)(?![A-Za-z@])\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}"
)


def pruefe_nachbardateien(pfade: list[Path]) -> list[str]:
    """Meldungen zu Nachbar-.tex-Dateien, die gegen die Sicherheitsregeln verstoßen (Annahme A14)."""
    meldungen: list[str] = []
    for pfad in pfade:
        if Path(pfad).suffix.lower() not in (".tex", ".sty", ".cls"):
            continue
        try:
            text = lese_vorlage(Path(pfad))
        except VorlageFehler as fehler:
            meldungen.append(str(fehler))
            continue
        for verstoss in pruefe_quelltext(text):
            meldungen.append(
                f"Nachbardatei {Path(pfad).name} abgelehnt: {verstoss.befehl} {verstoss.pfad} ({verstoss.grund})"
            )
    return meldungen


def doppelte_nachbarnamen(pfade: list[Path]) -> list[str]:
    """Meldungen zu Nachbardateien mit gleichem Namen (ohne Groß- und Kleinschreibung).

    Die Nachbardateien liegen flach im Arbeitsordner. Zwei gleichnamige Dateien würden sich
    dort überschreiben. Die Prüfung gilt im Lauf, die GUI zeigt dieselbe Meldung beim Hinzufügen.
    """
    gesehen: set[str] = set()
    meldungen: list[str] = []
    for pfad in pfade:
        name = Path(pfad).name
        schluessel = name.lower()
        if schluessel in gesehen:
            meldungen.append(f"Doppelter Dateiname: {name} kommt mehrfach als Nachbardatei vor.")
        gesehen.add(schluessel)
    return meldungen


def pruefe_verweise(text: str, nachbarnamen: list[str]) -> list[str]:
    """Hinweise zu Dateiverweisen der Vorlage, die im flachen Arbeitsordner nicht gefunden werden.

    Nachbardateien liegen flach im Arbeitsordner. Verweise mit Unterordner wie
    `bilder/foto.png` finden die Datei deshalb nicht. Fehlt eine Nachbardatei, gibt es ebenfalls einen Hinweis.
    """
    namen = {n.lower() for n in nachbarnamen}
    hinweise: list[str] = []
    for treffer in _VERWEIS.finditer(entferne_kommentare(text)):
        ziel = treffer.group(2).strip()
        if not ziel or "\\" in ziel or "#" in ziel:
            continue
        if "/" in ziel or "\\" in ziel:
            hinweise.append(
                f"Die Vorlage verweist auf „{ziel}“ mit Unterordner. Im Arbeitsordner liegt die Datei flach. "
                f"Bitte im Verweis nur den Dateinamen verwenden und die Datei als Nachbardatei wählen."
            )
            continue
        kandidaten = {ziel.lower(), ziel.lower() + ".tex"}
        if not (namen & kandidaten or any(n.startswith(ziel.lower() + ".") for n in namen)):
            hinweise.append(f"Die Datei „{ziel}“ fehlt unter den Nachbardateien.")
    return hinweise
