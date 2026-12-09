"""Platzhalter in der Vorlage finden, Befehlsparameter ausnehmen und ersetzen.

Alle Positionen (Offsets) beziehen sich auf den Text nach `entferne_kommentare`.
Diese Funktion ändert die Länge nicht, deshalb gelten die Offsets auch im Originaltext.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Mapping

from .latex import BEFEHLE_MIT_ARGUMENTEN_MUSTER, entferne_kommentare

# Erlaubte Formen und ihre Muster. Der Inhalt steht in Gruppe 1.
# Die TK-Variante erkennt nur runde Klammern `(NAME)` und den Dollar-Form `$<$NAME$>$`.
# Die Innermost-Regel entscheidet bei verschachtelten Ausdrücken.
_MUSTER: dict[str, re.Pattern[str]] = {
    "rund": re.compile(r"\(([^()\n]+)\)"),
    "dollar": re.compile(r"\$<\$([^$<>\n]+)\$>\$"),
}





@dataclass(frozen=True)
class Fundstelle:
    start: int
    ende: int
    form: str
    zeile: int


@dataclass(frozen=True)
class Kandidat:
    name: str
    fundstellen: list[Fundstelle] = field(default_factory=list)
    markiert: bool = False


def _schliessende_klammer(text: str, offen: int) -> int | None:
    """Position der zur öffnenden Klammer passenden schließenden Klammer, sonst None."""
    oeffnend = text[offen]
    schliessend = {"[": "]", "{": "}"}[oeffnend]
    tiefe = 0
    for index in range(offen, len(text)):
        zeichen = text[index]
        if zeichen == oeffnend:
            tiefe += 1
        elif zeichen == schliessend:
            tiefe -= 1
            if tiefe == 0:
                return index
    return None


def befehlsparameter_bereiche(text: str) -> list[tuple[int, int]]:
    """Bereiche der Parameterlisten nach den Befehlen aus Requirement 7.3.

    Zwischen Befehl und Klammer sind Leerzeichen und Zeilenumbrüche erlaubt.
    Es werden alle Klammern in Folge erfasst, also `[…]{…}` und `{{…}}`.
    """
    bereiche: list[tuple[int, int]] = []
    for treffer in BEFEHLE_MIT_ARGUMENTEN_MUSTER.finditer(text):
        position = treffer.end()
        ende = position
        while True:
            suche = position
            while suche < len(text) and text[suche].isspace():
                suche += 1
            if suche >= len(text) or text[suche] not in "[{":
                break
            schluss = _schliessende_klammer(text, suche)
            if schluss is None:
                break
            ende = schluss + 1
            position = ende
        if ende > treffer.end():
            bereiche.append((treffer.start(), ende))
    return bereiche


def _ueberlappt(start: int, ende: int, bereiche: list[tuple[int, int]]) -> bool:
    return any(start < b_ende and b_start < ende for b_start, b_ende in bereiche)


def finde_kandidaten(text: str) -> list[Kandidat]:
    """Alle Platzhalter der Vorlage, nach Name sortiert (Requirement 6.6)."""
    bereinigt = entferne_kommentare(text)
    roh: list[tuple[int, int, str, str]] = []
    for form, muster in _MUSTER.items():
        for treffer in muster.finditer(bereinigt):
            name = treffer.group(1).strip()
            if name:
                roh.append((treffer.start(), treffer.end(), form, name))

    # Innermost-Regel (Requirement 6.5): ein Ausdruck, der einen anderen Ausdruck
    # vollständig enthält, zählt nicht. Nur der innere bleibt übrig.
    def enthaelt_anderen(kandidat: tuple[int, int, str, str]) -> bool:
        start, ende = kandidat[0], kandidat[1]
        return any(
            (other[0], other[1]) != (start, ende) and start <= other[0] and other[1] <= ende
            for other in roh
        )

    innen = [k for k in roh if not enthaelt_anderen(k)]
    geschuetzt = befehlsparameter_bereiche(bereinigt)
    innen = [k for k in innen if not _ueberlappt(k[0], k[1], geschuetzt)]

    gruppen: dict[str, list[Fundstelle]] = defaultdict(list)
    for start, ende, form, name in innen:
        zeile = bereinigt.count("\n", 0, start) + 1
        gruppen[name].append(Fundstelle(start=start, ende=ende, form=form, zeile=zeile))

    kandidaten = []
    for name in sorted(gruppen):
        stellen = sorted(gruppen[name], key=lambda f: f.start)
        kandidaten.append(Kandidat(name=name, fundstellen=stellen, markiert=True))
    return kandidaten


def ersetze(text: str, ersatz: Mapping[str, str | None]) -> str:
    """Ersetzt alle Fundstellen der Kandidaten, die in `ersatz` vorkommen.

    `ersatz` ordnet jedem Kandidatennamen den fertigen Ersatztext zu. `None` bedeutet
    "entfernen": die Fundstelle einschließlich ihrer Klammern verschwindet.
    Die Ersetzung läuft in einem Durchgang über die ursprünglichen Positionen.
    Eingesetzte Werte werden deshalb nicht erneut geprüft (Requirement 8.5).
    Kommentare bleiben unverändert (Requirement 8.6).
    """
    stellen: list[tuple[int, int, str]] = []
    for kandidat in finde_kandidaten(text):
        if kandidat.name not in ersatz:
            continue
        ersatztext = ersatz[kandidat.name]
        for fundstelle in kandidat.fundstellen:
            stellen.append((fundstelle.start, fundstelle.ende, ersatztext or ""))
    ergebnis = text
    for start, ende, ersatztext in sorted(stellen, reverse=True):
        ergebnis = ergebnis[:start] + ersatztext + ergebnis[ende:]
    return ergebnis
