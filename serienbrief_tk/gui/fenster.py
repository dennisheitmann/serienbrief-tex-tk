"""Hauptfenster mit der Schrittleiste (Requirement 1)."""

from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .. import einstellungen
from .schritte import FRAMES
from .zustand import Zustand, freigegebene_schritte


class Hauptfenster(tk.Tk):
    def __init__(
        self,
        *,
        zustand: Zustand | None = None,
        umgebung: dict[str, str] | None = None,
        einstellungen_pfad: Path | None = None,
    ) -> None:
        super().__init__()
        self.title("Serienbrief-TK")
        self.geometry("1000x720")
        self.zustand = zustand or Zustand()
        self._umgebung = dict(os.environ) if umgebung is None else dict(umgebung)
        self._pdflatex: einstellungen.Suchergebnis | None = None
        self._lauf_aktiv = False
        self._einstellungen_pfad = (
            Path(einstellungen_pfad) if einstellungen_pfad else einstellungen.standardpfad(self._umgebung)
        )

        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.frames: dict[int, ttk.Frame] = {}
        for nummer, klasse in FRAMES.items():
            rahmen = klasse(self._notebook, self)
            self._notebook.add(rahmen, text=f"{nummer}. {klasse.titel}")
            self.frames[nummer] = rahmen
        self._notebook.bind("<<NotebookTabChanged>>", self._tab_gewechselt)
        self.aktualisiere_freigaben()

    # Dienste für die Schritte

    def pdflatex_suche(self) -> einstellungen.Suchergebnis:
        """Liefert das Suchergebnis. Die Suche läuft nur einmal pro Start oder nach einer Änderung (P4.7)."""
        if self._pdflatex is None:
            self._pdflatex = self._suche_pdflatex()
        return self._pdflatex

    def _suche_pdflatex(self) -> einstellungen.Suchergebnis:
        """Sucht pdflatex. Ein Hinweis zur Einstellungsdatei wird im Ergebnis mitgeliefert (P1.8)."""
        eintraege, lade_hinweis = einstellungen.lade(self._einstellungen_pfad)
        ergebnis = einstellungen.finde_pdflatex(self._umgebung, eintraege.pdflatex_pfad)
        if lade_hinweis:
            return einstellungen.Suchergebnis(ergebnis.pfad, [lade_hinweis, *ergebnis.hinweise])
        return ergebnis

    def speichere_pdflatex(self, pfad: str) -> str | None:
        """Ändert nur den pdflatex-Pfad und behält andere Einstellungen. Gibt eine Fehlermeldung oder None zurück."""
        aktuell, _hinweis = einstellungen.lade(self._einstellungen_pfad)
        neu = einstellungen.Einstellungen(**{**aktuell.__dict__, "pdflatex_pfad": str(pfad)})
        self._pdflatex = None
        return einstellungen.speichere(neu, self._einstellungen_pfad)

    def aktualisiere_freigaben(self) -> None:
        """Schaltet die Reiter frei oder sperrt sie. Die Inhalte aktualisieren sich beim Öffnen."""
        frei = freigegebene_schritte(self.zustand)
        for nummer, rahmen in self.frames.items():
            self._notebook.tab(rahmen, state="normal" if nummer in frei else "disabled")

    def sperre_alle_reiter(self) -> None:
        """Sperrt während eines Laufs alle Reiter außer dem Lauf-Reiter, damit der Fortschritt sichtbar bleibt."""
        self._lauf_aktiv = True
        for nummer, rahmen in self.frames.items():
            self._notebook.tab(rahmen, state="normal" if nummer == 6 else "disabled")
        self._notebook.select(self.frames[6])

    def gib_reiter_frei(self) -> None:
        """Hebt die Laufsperre auf und schaltet die Reiter nach dem Zustand frei."""
        self._lauf_aktiv = False
        self.aktualisiere_freigaben()

    def _tab_gewechselt(self, _ereignis: object) -> None:
        aktuell = self._notebook.select()
        # Während eines Laufs bleibt der Lauf-Reiter aktiv (P1.3, Änderung nach Rückmeldung).
        if self._lauf_aktiv and aktuell != str(self.frames[6]):
            self._notebook.select(self.frames[6])
            return
        for rahmen in self.frames.values():
            if str(rahmen) == aktuell:
                rahmen.aktualisiere()

    def destroy(self) -> None:
        """Beendet die Nachfrage im Lauf-Reiter und räumt die Vorschau auf, bevor das Fenster schließt."""
        self.frames[6].beende_abfrage()
        self.frames[5]._raeume_auf()
        super().destroy()
