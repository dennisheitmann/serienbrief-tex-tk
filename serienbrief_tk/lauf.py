"""Briefe übersetzen: pdflatex-Aufruf, Arbeitsordner und Lauf über alle Datensätze (Requirement 4, 5, 16)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Sequence

from .excel import Datensatz
from .platzhalter import Kandidat, ersetze
from .protokoll import BriefStatus
from .sicherheit import doppelte_nachbarnamen, pruefe_nachbardateien, pruefe_quelltext
from .zuordnung import Entscheidung, ersatztext

STANDARD_TIMEOUT = 120.0
LOG_ZEILEN = 20


@dataclass(frozen=True)
class Lauf:
    """Rohergebnis eines Übersetzungsprozesses. Der Uebersetzer liefert es."""

    exit_code: int | None
    zeitueberschritten: bool
    log: str


# Ein Uebersetzer bekommt die .tex-Datei, den Arbeitsordner und das Zeitlimit in Sekunden.
Uebersetzer = Callable[[Path, Path, float], Lauf]


@dataclass(frozen=True)
class UebersetzungsErgebnis:
    erfolgreich: bool
    pdf: Path | None = None
    grund: str | None = None
    log_auszug: str | None = None
    hinweise: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class BriefPdf:
    name: str
    pfad: Path
    excel_zeile: int


@dataclass(frozen=True)
class LaufErgebnis:
    briefe: list[BriefStatus] = field(default_factory=list)
    ausgabefehler: str | None = None


def _log_auszug(log: str) -> str:
    zeilen = log.splitlines()
    return "\n".join(zeilen[-LOG_ZEILEN:])


REREF_MELDUNG = re.compile(r"Rerun to get cross-references right|Label\(s\) may have changed")
REREF_HINWEIS = "Verweise oder Inhaltsverzeichnis sind eventuell veraltet. Der zweite Lauf ist nicht aktiviert."


def uebersetze(
    tex: Path,
    uebersetzer: Uebersetzer,
    timeout: float = STANDARD_TIMEOUT,
    zweiter_lauf: bool = False,
) -> UebersetzungsErgebnis:
    """Erfolg nur bei Exit-Code 0 und vorhandener PDF-Datei (Requirement 16.7).

    Meldet pdflatex, dass Verweise neu berechnet werden müssen, startet bei `zweiter_lauf`
    einen zweiten Durchgang. Ohne diese Option steht ein Hinweis im Ergebnis.
    """
    tex = Path(tex)
    lauf = uebersetzer(tex, tex.parent, timeout)
    hinweise: list[str] = []
    if lauf.exit_code == 0 and not lauf.zeitueberschritten and REREF_MELDUNG.search(lauf.log):
        if zweiter_lauf:
            lauf = uebersetzer(tex, tex.parent, timeout)
        else:
            hinweise.append(REREF_HINWEIS)
    auszug = _log_auszug(lauf.log)
    if lauf.zeitueberschritten:
        return UebersetzungsErgebnis(False, grund=f"Zeitlimit von {timeout:g} Sekunden überschritten", log_auszug=auszug)
    pdf = tex.with_suffix(".pdf")
    if lauf.exit_code == 0 and pdf.is_file():
        return UebersetzungsErgebnis(True, pdf=pdf, hinweise=hinweise)
    if lauf.exit_code:
        grund = f"pdflatex-Fehler (Exit-Code {lauf.exit_code})"
    else:
        grund = "Keine PDF-Datei erzeugt"
    return UebersetzungsErgebnis(False, grund=grund, log_auszug=auszug)


def _beende_prozessbaum(prozess: subprocess.Popen) -> None:
    """Beendet den Prozess mit allen Kindern. Unter Windows über taskkill /T (Annahme A11)."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(prozess.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
    else:
        prozess.kill()


def _lese(pfad: Path) -> str:
    try:
        return pfad.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return ""


def erzeuge_pdflatex_uebersetzer(befehl: Sequence[str]) -> Uebersetzer:
    """Uebersetzer, der pdflatex mit fester Argumentliste startet.

    `befehl` ist der Programmpfad, bei Tests eine Attrappe. Aufruf ohne Shell,
    stdin auf DEVNULL, Ausgabe in eine Logdatei im Arbeitsordner.
    """
    befehl = list(befehl)

    def laufe(tex: Path, arbeitsordner: Path, timeout: float) -> Lauf:
        argumente = [
            *befehl,
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-no-shell-escape",
            tex.name,
        ]
        logpfad = Path(arbeitsordner) / f"{tex.stem}.pdflatex.log"
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        with logpfad.open("wb") as log:
            prozess = subprocess.Popen(
                argumente,
                cwd=str(arbeitsordner),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                shell=False,
                **kwargs,
            )
            try:
                prozess.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _beende_prozessbaum(prozess)
                prozess.wait()
                return Lauf(exit_code=None, zeitueberschritten=True, log=_lese(logpfad))
        return Lauf(exit_code=prozess.returncode, zeitueberschritten=False, log=_lese(logpfad))

    return laufe


def ersatz_fuer(
    datensatz: Datensatz,
    kandidaten: Sequence[Kandidat],
    entscheidungen: Mapping[str, Entscheidung],
) -> dict[str, str | None]:
    markiert = {k.name for k in kandidaten if k.markiert}
    return {
        name: ersatztext(entscheidung, datensatz)
        for name, entscheidung in entscheidungen.items()
        if name in markiert
    }


def baue_tex(
    *,
    vorlage: str,
    kandidaten: Sequence[Kandidat],
    entscheidungen: Mapping[str, Entscheidung],
    datensatz: Datensatz,
    arbeitsordner: Path,
    dateiname: str,
) -> tuple[Path | None, str | None]:
    """Ersetzt die Platzhalter, prüft den Quelltext und schreibt die .tex-Datei.

    Gibt den Pfad der .tex-Datei oder bei einer Ablehnung den Grund zurück. Die Nachbardateien
    kopiert der Aufrufer, weil das je nach Ablauf einmal oder je Brief geschieht.
    """
    text = ersetze(vorlage, ersatz_fuer(datensatz, kandidaten, entscheidungen))
    verstoesse = pruefe_quelltext(text)
    if verstoesse:
        grund = "; ".join(f"{v.befehl} {v.pfad}: {v.grund}".strip() for v in verstoesse)
        return None, f"Quelltext abgelehnt: {grund}"
    tex = Path(arbeitsordner) / dateiname
    tex.write_text(text, encoding="utf-8")
    return tex, None


def fuehre_lauf_aus(
    *,
    vorlage: str,
    nachbarn: Sequence[Path],
    kandidaten: Sequence[Kandidat],
    entscheidungen: Mapping[str, Entscheidung],
    datensaetze: Sequence[Datensatz],
    dateinamen: Sequence[str],
    hinweise_je_zeile: Mapping[int, list[str]],
    uebersetzer: Uebersetzer,
    ausgabe: Callable[[list[BriefPdf]], None] | None = None,
    fortschritt: Callable[[int, int], None] | None = None,
    basis: Path | None = None,
    timeout: float = STANDARD_TIMEOUT,
    zweiter_lauf: bool = False,
) -> LaufErgebnis:
    """Erzeugt je Datensatz einen Brief. Ein Fehlschlag stoppt den Lauf nicht.

    Der Arbeitsordner liegt unter `basis` (Standard: %TEMP%\\serienbrief-tk). Nachbardateien
    werden flach hineinkopiert, die Originale bleiben unberührt. `ausgabe` erhält alle
    erfolgreichen PDFs und schreibt sie noch vor dem Aufräumen weg. Der Arbeitsordner wird
    am Ende immer gelöscht.
    """
    try:
        if basis is not None:
            basis = Path(basis)
            basis.mkdir(parents=True, exist_ok=True)
        arbeitsordner = Path(tempfile.mkdtemp(prefix="lauf_", dir=basis))
    except OSError as fehler:
        return LaufErgebnis(
            briefe=[
                BriefStatus(d.excel_zeile, None, "fehlgeschlagen", [f"Arbeitsordner kann nicht angelegt werden: {fehler}"])
                for d in datensaetze
            ]
        )
    briefe: list[BriefStatus] = []
    pdfs: list[BriefPdf] = []
    ausgabefehler: str | None = None
    try:
        sperren = pruefe_nachbardateien(list(nachbarn)) + doppelte_nachbarnamen(list(nachbarn))
        if sperren:
            return LaufErgebnis(
                briefe=[BriefStatus(d.excel_zeile, None, "fehlgeschlagen", list(sperren)) for d in datensaetze]
            )
        try:
            for nachbar in nachbarn:
                shutil.copy2(nachbar, arbeitsordner / Path(nachbar).name)
        except OSError as fehler:
            return LaufErgebnis(
                briefe=[
                    BriefStatus(d.excel_zeile, None, "fehlgeschlagen", [f"Nachbardatei kann nicht kopiert werden: {fehler}"])
                    for d in datensaetze
                ]
            )

        gesamt = len(datensaetze)
        for nummer, (datensatz, name) in enumerate(zip(datensaetze, dateinamen), start=1):
            if fortschritt:
                fortschritt(nummer, gesamt)
            briefe.append(
                _verarbeite_brief(
                    datensatz=datensatz,
                    name=name,
                    vorlage=vorlage,
                    kandidaten=kandidaten,
                    entscheidungen=entscheidungen,
                    hinweise=hinweise_je_zeile.get(datensatz.excel_zeile, []),
                    arbeitsordner=arbeitsordner,
                    uebersetzer=uebersetzer,
                    timeout=timeout,
                    zweiter_lauf=zweiter_lauf,
                    pdfs=pdfs,
                )
            )
        if fortschritt:
            fortschritt(gesamt, gesamt)

        if ausgabe and pdfs:
            try:
                ausgabe(pdfs)
            except Exception as fehler:  # Ausgabefehler betreffen die Briefe nicht
                ausgabefehler = str(fehler)
    finally:
        shutil.rmtree(arbeitsordner, ignore_errors=True)
    return LaufErgebnis(briefe=briefe, ausgabefehler=ausgabefehler)


def _verarbeite_brief(
    *,
    datensatz: Datensatz,
    name: str,
    vorlage: str,
    kandidaten: Sequence[Kandidat],
    entscheidungen: Mapping[str, Entscheidung],
    hinweise: list[str],
    arbeitsordner: Path,
    uebersetzer: Uebersetzer,
    timeout: float,
    zweiter_lauf: bool,
    pdfs: list[BriefPdf],
) -> BriefStatus:
    zeile = datensatz.excel_zeile
    try:
        tex, grund = baue_tex(
            vorlage=vorlage,
            kandidaten=kandidaten,
            entscheidungen=entscheidungen,
            datensatz=datensatz,
            arbeitsordner=arbeitsordner,
            dateiname=f"brief_{zeile}.tex",
        )
        if tex is None:
            return BriefStatus(zeile, None, "fehlgeschlagen", [grund or "Unbekannter Fehler"])

        ergebnis = uebersetze(tex, uebersetzer, timeout, zweiter_lauf)
        if not ergebnis.erfolgreich or ergebnis.pdf is None:
            meldungen = [ergebnis.grund or "Unbekannter Fehler"]
            if ergebnis.log_auszug:
                meldungen.append(f"Log: {ergebnis.log_auszug}")
            return BriefStatus(zeile, None, "fehlgeschlagen", meldungen)

        pdfs.append(BriefPdf(name=name, pfad=ergebnis.pdf, excel_zeile=zeile))
        alle_hinweise = list(hinweise) + ergebnis.hinweise
        status = "erfolgreich mit Warnung" if alle_hinweise else "erfolgreich"
        return BriefStatus(zeile, f"{name}.pdf", status, alle_hinweise)
    except OSError as fehler:
        return BriefStatus(zeile, None, "fehlgeschlagen", [f"Schreibfehler im Arbeitsordner: {fehler}"])
