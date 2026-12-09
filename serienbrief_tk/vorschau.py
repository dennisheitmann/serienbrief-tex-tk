"""Vorschau eines Briefs als PNG-Bilder (Requirement 13).

Die Vorschau schreibt nur in den übergebenen Arbeitsordner. Einen Ausgabeordner kennt sie nicht.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

import pypdfium2 as pdfium

from .excel import Datensatz
from .lauf import STANDARD_TIMEOUT, Uebersetzer, baue_tex, uebersetze
from .platzhalter import Kandidat
from .sicherheit import pruefe_nachbardateien
from .zuordnung import Entscheidung, pruefe_vollstaendig

MAX_SEITEN = 5
SKALIERUNG = 1.5  # ungefähr 108 dpi, lesbar auf dem Bildschirm


@dataclass(frozen=True)
class Vorschau:
    erfolgreich: bool
    bilder: list[Path] = field(default_factory=list)
    weitere_seiten: int = 0
    grund: str | None = None
    log_auszug: str | None = None


def _ppm_schreiben(pfad: Path, breite: int, hoehe: int, rgb_zeilen: list[bytes]) -> None:
    """Schreibt ein RGB-PPM (P6). Tk liest es direkt, ohne Pillow."""
    kopf = f"P6\n{breite} {hoehe}\n255\n".encode("ascii")
    pfad.write_bytes(kopf + b"".join(rgb_zeilen))


def _rgb_zeilen(bitmap) -> list[bytes]:
    """Wandelt die pdfium-Bitmap (BGR oder BGRx/BGRA) in RGB-Zeilen um."""
    breite, hoehe, stride = bitmap.width, bitmap.height, bitmap.stride
    kanaele = bitmap.n_channels
    puffer = bytes(bitmap.buffer)
    bgr = bitmap.mode.upper().startswith("BGR")
    rot, gruen, blau = (2, 1, 0) if bgr else (0, 1, 2)
    zeilen = []
    for y in range(hoehe):
        start = y * stride
        zeile = puffer[start : start + breite * kanaele]
        rgb = bytearray(breite * 3)
        rgb[0::3] = zeile[rot::kanaele]
        rgb[1::3] = zeile[gruen::kanaele]
        rgb[2::3] = zeile[blau::kanaele]
        zeilen.append(bytes(rgb))
    return zeilen


def rendere_seiten(pdf: Path, ordner: Path, max_seiten: int = MAX_SEITEN) -> tuple[list[Path], int]:
    """Rendert die ersten Seiten als PNG. Gibt Dateien und die Anzahl weiterer Seiten zurück."""
    dokument = pdfium.PdfDocument(str(pdf))
    try:
        gesamt = len(dokument)
        bilder: list[Path] = []
        for index in range(min(gesamt, max_seiten)):
            bitmap = dokument[index].render(scale=SKALIERUNG)
            try:
                ziel = ordner / f"vorschau_seite_{index + 1}.ppm"
                _ppm_schreiben(ziel, bitmap.width, bitmap.height, _rgb_zeilen(bitmap))
                bilder.append(ziel)
            finally:
                bitmap.close()
        return bilder, max(0, gesamt - max_seiten)
    finally:
        dokument.close()


def erzeuge_vorschau(
    *,
    vorlage: str,
    nachbarn: Sequence[Path],
    kandidaten: Sequence[Kandidat],
    entscheidungen: Mapping[str, Entscheidung],
    datensatz: Datensatz,
    uebersetzer: Uebersetzer,
    arbeitsordner: Path,
    timeout: float = STANDARD_TIMEOUT,
) -> Vorschau:
    """Übersetzt einen Brief im Arbeitsordner und rendert die ersten Seiten als PNG."""
    arbeitsordner = Path(arbeitsordner)
    unvollstaendig = pruefe_vollstaendig(kandidaten, entscheidungen)
    if unvollstaendig:
        return Vorschau(False, grund="Zuordnung unvollständig: " + ", ".join(unvollstaendig))

    sperren = pruefe_nachbardateien(list(nachbarn))
    if sperren:
        return Vorschau(False, grund="; ".join(sperren))

    tex, grund = baue_tex(
        vorlage=vorlage,
        kandidaten=kandidaten,
        entscheidungen=entscheidungen,
        datensatz=datensatz,
        arbeitsordner=arbeitsordner,
        dateiname="vorschau.tex",
    )
    if tex is None:
        return Vorschau(False, grund=grund)

    for nachbar in nachbarn:
        (arbeitsordner / Path(nachbar).name).write_bytes(Path(nachbar).read_bytes())
    ergebnis = uebersetze(tex, uebersetzer, timeout)
    if not ergebnis.erfolgreich or ergebnis.pdf is None:
        return Vorschau(False, grund=ergebnis.grund, log_auszug=ergebnis.log_auszug)

    try:
        bilder, weitere = rendere_seiten(ergebnis.pdf, arbeitsordner)
    except Exception as fehler:  # pdfium wirft je nach Defekt unterschiedliche Fehler
        return Vorschau(False, grund=f"Die PDF-Datei konnte nicht gerendert werden: {fehler}")
    return Vorschau(True, bilder=bilder, weitere_seiten=weitere)
