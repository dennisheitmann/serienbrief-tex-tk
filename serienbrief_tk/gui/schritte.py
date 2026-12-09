"""Die sechs Schritte der Oberfläche. Sie rufen nur die Logik in `serienbrief_tk` auf."""

from __future__ import annotations

import queue
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog, messagebox
from tkinter import ttk
import tkinter as tk

from .. import ausgabe, benennung, einstellungen, excel, latex, lauf, platzhalter, protokoll
from .. import pruefung, sicherheit, vorschau, zuordnung
from .zustand import freigegebene_schritte

FORMAT_ANZEIGE = {
    "unformatiert": "unformatiert",
    "datum": "Datum (dd.mm.yyyy)",
    "zahl": "Zahl (1.234,56)",
    "waehrung": "Währung (1.234,56 €)",
}
ANZEIGE_FORMAT = {anzeige: name for name, anzeige in FORMAT_ANZEIGE.items()}
ENTFERNEN = "Platzhalter entfernen"


def schreibe_text(widget: tk.Text, zeilen: list[str] | str) -> None:
    """Ersetzt den Inhalt eines schreibgeschützten Textfelds. Zeilen werden mit Zeilenumbruch verbunden."""
    text = zeilen if isinstance(zeilen, str) else "\n".join(zeilen)
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


class SchrittRahmen(ttk.Frame):
    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, padding=10)
        self.app = app

    @property
    def zustand(self):
        return self.app.zustand

    def aktualisiere(self) -> None:  # pragma: no cover - von jedem Schritt überschrieben
        pass


class SchrittVorlage(SchrittRahmen):
    nummer = 1
    titel = "Vorlage"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        ttk.Button(self, text="Vorlage wählen…", command=self._waehle_vorlage).grid(row=0, column=0, sticky="w")
        self.vorlage_label = ttk.Label(self, text="Keine Vorlage gewählt")
        self.vorlage_label.grid(row=0, column=1, sticky="w", padx=8)
        self.meldung = tk.Text(self, height=4, width=80, wrap="word", state="disabled")
        self.meldung.grid(row=1, column=0, columnspan=3, sticky="ew", pady=6)

        ttk.Label(self, text="Nachbardateien (Bilder und andere Dateien neben der Vorlage):").grid(row=2, column=0, columnspan=3, sticky="w")
        self.nachbar_liste = tk.Listbox(self, height=5)
        self.nachbar_liste.grid(row=3, column=0, columnspan=2, sticky="ew")
        knoepfe = ttk.Frame(self)
        knoepfe.grid(row=3, column=2, sticky="nw", padx=6)
        ttk.Button(knoepfe, text="Hinzufügen…", command=self._fuege_nachbarn_hinzu).pack(fill="x")
        ttk.Button(knoepfe, text="Entfernen", command=self._entferne_nachbar).pack(fill="x", pady=4)

        self.pdflatex_label = ttk.Label(self, text="")
        self.pdflatex_label.grid(row=4, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Button(self, text="pdflatex-Pfad angeben…", command=self._pfad_angeben).grid(row=4, column=2, sticky="e")
        self.columnconfigure(1, weight=1)

    def _zeige(self, text: str) -> None:
        schreibe_text(self.meldung, text)

    def _waehle_vorlage(self) -> None:
        pfad = filedialog.askopenfilename(title="LaTeX-Vorlage wählen", filetypes=[("LaTeX-Vorlage", "*.tex")])
        if pfad:
            self.lade_vorlage(Path(pfad))

    def lade_vorlage(self, pfad: Path) -> None:
        if pfad.suffix.lower() != ".tex":
            self._zeige("Die Vorlage muss die Endung .tex haben.")
            return
        try:
            text = latex.lese_vorlage(pfad)
        except latex.VorlageFehler as fehler:
            self._zeige(str(fehler))
            return
        z = self.zustand
        z.vorlage_pfad = pfad
        z.vorlage_text = text
        z.kandidaten = platzhalter.finde_kandidaten(text)
        z.entscheidungen = {}
        z.pruefbericht = None
        self._aktualisiere_hinweise()
        self.aktualisiere()
        self.app.aktualisiere_freigaben()

    def _aktualisiere_hinweise(self) -> None:
        """Zeigt Sicherheitsverstöße, Nachbardatei-Fehler und Verweis-Hinweise zur Vorlage."""
        z = self.zustand
        if z.vorlage_text is None:
            return
        hinweise = [
            f"Quelltext abgelehnt: {v.befehl} {v.pfad} ({v.grund})"
            for v in sicherheit.pruefe_quelltext(z.vorlage_text)
        ]
        hinweise += sicherheit.pruefe_nachbardateien(list(z.nachbarn))
        hinweise += sicherheit.pruefe_verweise(z.vorlage_text, [p.name for p in z.nachbarn])
        if not hinweise:
            hinweise = [f"{len(z.kandidaten)} Platzhalter-Kandidaten gefunden."]
        self._zeige("\n".join(hinweise))

    def _fuege_nachbarn_hinzu(self) -> None:
        pfade = filedialog.askopenfilenames(title="Nachbardateien wählen")
        for roh in pfade:
            pfad = Path(roh)
            try:
                sicherheit.reduziere_dateiname(pfad.name)
            except ValueError:
                continue
            if sicherheit.doppelte_nachbarnamen([*self.zustand.nachbarn, pfad]):
                messagebox.showwarning("Doppelter Dateiname", f"{pfad.name} gibt es bereits in der Liste.")
                continue
            self.zustand.nachbarn.append(pfad)
        self.aktualisiere()
        self._aktualisiere_hinweise()

    def _entferne_nachbar(self) -> None:
        for index in reversed(self.nachbar_liste.curselection()):
            del self.zustand.nachbarn[index]
        self.aktualisiere()
        self._aktualisiere_hinweise()

    def _pfad_angeben(self) -> None:
        pfad = filedialog.askopenfilename(title="pdflatex.exe wählen", filetypes=[("pdflatex", "pdflatex.exe")])
        if not pfad:
            return
        if not einstellungen.pfad_akzeptieren(pfad):
            messagebox.showerror("Ungültiger Pfad", "Bitte pdflatex.exe wählen.")
            return
        fehler = self.app.speichere_pdflatex(pfad)
        if fehler:
            messagebox.showerror("Einstellungen nicht gespeichert", fehler)
        self.aktualisiere()

    def aktualisiere(self) -> None:
        z = self.zustand
        self.vorlage_label.configure(text=z.vorlage_pfad.name if z.vorlage_pfad else "Keine Vorlage gewählt")
        self.nachbar_liste.delete(0, "end")
        for pfad in z.nachbarn:
            self.nachbar_liste.insert("end", pfad.name)
        ergebnis = self.app.pdflatex_suche()
        if ergebnis.pfad:
            text = f"pdflatex: {ergebnis.pfad}"
        else:
            text = "pdflatex nicht gefunden. MiKTeX installieren oder Pfad angeben."
        # Hinweise zur Einstellungsdatei und zur Suche werden angezeigt (P1.8).
        if ergebnis.hinweise:
            text += "\n" + "\n".join(ergebnis.hinweise)
        self.pdflatex_label.configure(text=text)


class SchrittExcel(SchrittRahmen):
    nummer = 2
    titel = "Excel"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        ttk.Button(self, text="Excel-Datei wählen…", command=self._waehle).grid(row=0, column=0, sticky="w")
        self.datei_label = ttk.Label(self, text="Keine Datei gewählt")
        self.datei_label.grid(row=0, column=1, columnspan=3, sticky="w", padx=8)
        ttk.Label(self, text="Tabellenblatt:").grid(row=1, column=0, sticky="w", pady=6)
        self.blatt = ttk.Combobox(self, state="readonly", width=30)
        self.blatt.grid(row=1, column=1, sticky="w")
        ttk.Label(self, text="Kopfzeile:").grid(row=1, column=2, sticky="e")
        self.kopfzeile = ttk.Spinbox(self, from_=1, to=500, width=6)
        self.kopfzeile.set("1")
        self.kopfzeile.grid(row=1, column=3, sticky="w")
        ttk.Button(self, text="Einlesen", command=self._lese).grid(row=1, column=4, padx=6)
        self.meldung = ttk.Label(self, text="", foreground="#a00000", wraplength=700)
        self.meldung.grid(row=2, column=0, columnspan=5, sticky="w")
        self.vorschau = ttk.Treeview(self, show="headings", height=18)
        self.vorschau.grid(row=3, column=0, columnspan=4, sticky="nsew", pady=6)
        vorschau_scroll = ttk.Scrollbar(self, orient="vertical", command=self.vorschau.yview)
        self.vorschau.configure(yscrollcommand=vorschau_scroll.set)
        vorschau_scroll.grid(row=3, column=4, sticky="ns")
        self.rowconfigure(3, weight=1)
        self.columnconfigure(1, weight=1)

    def _waehle(self) -> None:
        pfad = filedialog.askopenfilename(title="Excel-Datei wählen", filetypes=[("Excel", "*.xlsx")])
        if not pfad:
            return
        excel_pfad = Path(pfad)
        try:
            blaetter = excel.lese_blaetter(excel_pfad)
        except excel.ExcelFehler as fehler:
            # Bei Fehler wird der Excel-Stand vollständig geleert, nicht halb gesetzt (P1.5).
            self.zustand.excel_pfad = None
            self.zustand.tabelle = None
            self.zustand.veraendere_excel()
            self.meldung.configure(text=str(fehler))
            self.app.aktualisiere_freigaben()
            return
        self.zustand.excel_pfad = excel_pfad
        self.zustand.tabelle = None
        self.zustand.veraendere_excel()
        self.datei_label.configure(text=Path(pfad).name)
        self.blatt.configure(values=blaetter)
        if blaetter:
            self.blatt.set(blaetter[0])
        self.app.aktualisiere_freigaben()

    def _lese(self) -> None:
        z = self.zustand
        if not z.excel_pfad or not self.blatt.get():
            self.meldung.configure(text="Bitte zuerst Datei und Tabellenblatt wählen.")
            return
        try:
            kopfzeile = int(self.kopfzeile.get())
            tabelle = excel.lese_tabelle(z.excel_pfad, self.blatt.get(), kopfzeile)
        except ValueError:
            self.meldung.configure(text="Die Kopfzeile ist eine Zeilennummer ab 1.")
            return
        except excel.DoppelteSpalten as fehler:
            self.meldung.configure(text=f"Schritt 2 gesperrt. {fehler}")
            z.tabelle = None
            self.app.aktualisiere_freigaben()
            return
        except excel.ExcelFehler as fehler:
            self.meldung.configure(text=str(fehler))
            z.tabelle = None
            self.app.aktualisiere_freigaben()
            return
        z.tabelle = tabelle
        z.entferne_ungueltige_entscheidungen()
        z.blatt = tabelle.blatt
        z.kopfzeile = kopfzeile
        z.veraendere_excel()
        self.meldung.configure(text=f"{len(tabelle.datensaetze)} Datensätze gelesen.", foreground="#1a6b1a")
        self.app.aktualisiere_freigaben()
        self.aktualisiere()

    def aktualisiere(self) -> None:
        tabelle = self.zustand.tabelle
        self.vorschau.delete(*self.vorschau.get_children())
        if tabelle is None:
            self.vorschau["columns"] = ()
            return
        self.vorschau["columns"] = tabelle.spalten
        for spalte in tabelle.spalten:
            self.vorschau.heading(spalte, text=spalte)
            self.vorschau.column(spalte, width=120, stretch=False)
        for datensatz in tabelle.datensaetze[:100]:
            self.vorschau.insert("", "end", values=[zuordnung.anzeigetext(datensatz.werte.get(s)) for s in tabelle.spalten])


class SchrittZuordnung(SchrittRahmen):
    nummer = 3
    titel = "Zuordnung"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        spalten = ("name", "anzahl", "markiert", "zuordnung", "format")
        self.baum = ttk.Treeview(self, columns=spalten, show="headings", height=10, selectmode="browse")
        for spalte, titel, breite in [
            ("name", "Platzhalter", 200),
            ("anzahl", "Fundstellen", 80),
            ("markiert", "Markiert", 80),
            ("zuordnung", "Zuordnung", 200),
            ("format", "Format", 180),
        ]:
            self.baum.heading(spalte, text=titel)
            self.baum.column(spalte, width=breite)
        self.baum.grid(row=0, column=0, columnspan=4, sticky="nsew")
        self.baum.bind("<<TreeviewSelect>>", lambda _e: self._auswahl_geaendert())
        self.details = ttk.Label(self, text="Platzhalter wählen.")
        self.details.grid(row=1, column=0, columnspan=4, sticky="w", pady=6)

        ttk.Button(self, text="Markierung umschalten", command=self._umschalten).grid(row=2, column=0, sticky="w")
        ttk.Label(self, text="Zuordnung:").grid(row=2, column=1, sticky="e")
        self.spalte = ttk.Combobox(self, state="readonly", width=28)
        self.spalte.grid(row=2, column=2, sticky="w")
        self.format = ttk.Combobox(self, state="readonly", width=24, values=list(FORMAT_ANZEIGE.values()))
        self.format.grid(row=3, column=2, sticky="w", pady=4)
        ttk.Label(self, text="Format:").grid(row=3, column=1, sticky="e")
        ttk.Button(self, text="Zuordnung übernehmen", command=self._uebernehmen).grid(row=2, column=3, sticky="w", padx=6)
        self.columnconfigure(0, weight=1)
        self.columnconfigure(2, weight=1)

    def _gewaehlt(self) -> str | None:
        auswahl = self.baum.selection()
        return auswahl[0] if auswahl else None

    def _auswahl_geaendert(self) -> None:
        name = self._gewaehlt()
        if not name:
            return
        kandidat = next((k for k in self.zustand.kandidaten if k.name == name), None)
        if kandidat:
            zeilen = ", ".join(f"Zeile {f.zeile}" for f in kandidat.fundstellen)
            self.details.configure(text=f"„{name}“: Fundstellen in {zeilen}")
        entscheidung = self.zustand.entscheidungen.get(name)
        if entscheidung:
            self.spalte.set(ENTFERNEN if entscheidung.art == "entfernen" else (entscheidung.spalte or ""))
            self.format.set(FORMAT_ANZEIGE[entscheidung.format])

    def _umschalten(self) -> None:
        name = self._gewaehlt()
        if not name:
            return
        kandidat = next((k for k in self.zustand.kandidaten if k.name == name), None)
        if kandidat is None:
            self.aktualisiere()
            return
        self.zustand.markiere(name, not kandidat.markiert)
        self.app.aktualisiere_freigaben()
        self.aktualisiere()

    def _uebernehmen(self) -> None:
        name = self._gewaehlt()
        if not name:
            return
        gewaehlt = self.spalte.get()
        if not gewaehlt:
            messagebox.showinfo("Zuordnung", "Bitte eine Spalte oder „Platzhalter entfernen“ wählen.")
            return
        format_name = ANZEIGE_FORMAT.get(self.format.get(), "unformatiert")
        if gewaehlt == ENTFERNEN:
            entscheidung = zuordnung.Entscheidung(name, "entfernen")
        else:
            entscheidung = zuordnung.Entscheidung(name, "spalte", spalte=gewaehlt, format=format_name)
        self.zustand.setze_entscheidung(entscheidung)
        self.app.aktualisiere_freigaben()
        self.aktualisiere()

    def aktualisiere(self) -> None:
        z = self.zustand
        auswahl = self._gewaehlt()
        self.baum.delete(*self.baum.get_children())
        spalten = list(z.tabelle.spalten) if z.tabelle else []
        self.spalte["values"] = [ENTFERNEN, *spalten]
        for kandidat in z.kandidaten:
            entscheidung = z.entscheidungen.get(kandidat.name)
            if entscheidung is None:
                zuo = "—"
                form = "—"
            elif entscheidung.art == "entfernen":
                zuo, form = ENTFERNEN, "—"
            else:
                zuo, form = entscheidung.spalte or "", FORMAT_ANZEIGE[entscheidung.format]
            self.baum.insert(
                "",
                "end",
                iid=kandidat.name,
                values=[kandidat.name, len(kandidat.fundstellen), "ja" if kandidat.markiert else "nein", zuo, form],
            )
        if auswahl and self.baum.exists(auswahl):
            self.baum.selection_set(auswahl)


class SchrittPruefung(SchrittRahmen):
    nummer = 4
    titel = "Prüfung"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self.art = tk.StringVar(value="zeilen")
        kopf = ttk.Frame(self)
        kopf.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(kopf, text="Zeilen wählen", variable=self.art, value="zeilen", command=self._art).pack(side="left")
        ttk.Radiobutton(kopf, text="Filter", variable=self.art, value="filter", command=self._art).pack(side="left", padx=8)
        ttk.Button(kopf, text="Alle Zeilen wählen", command=self._alle_waehlen).pack(side="left", padx=16)

        self.zeilen = tk.Listbox(self, selectmode="extended", height=10, exportselection=False)
        self.zeilen.grid(row=1, column=0, sticky="nsew")
        filter_rahmen = ttk.LabelFrame(self, text="Filter")
        filter_rahmen.grid(row=1, column=1, sticky="nw", padx=8)
        ttk.Label(filter_rahmen, text="Spalte:").grid(row=0, column=0, sticky="w")
        self.filter_spalte = ttk.Combobox(filter_rahmen, state="readonly", width=24)
        self.filter_spalte.grid(row=0, column=1)
        ttk.Label(filter_rahmen, text="Wert:").grid(row=1, column=0, sticky="w")
        self.filter_wert = ttk.Entry(filter_rahmen, width=26)
        self.filter_wert.grid(row=1, column=1)

        ausgabe_rahmen = ttk.LabelFrame(self, text="Ausgabe")
        ausgabe_rahmen.grid(row=2, column=0, sticky="ew", pady=8)
        self.modus = tk.StringVar(value="ein_pdf")
        ttk.Radiobutton(ausgabe_rahmen, text="Ein PDF", variable=self.modus, value="ein_pdf").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(ausgabe_rahmen, text="ZIP mit Einzel-PDFs", variable=self.modus, value="zip").grid(row=0, column=1, sticky="w")
        ttk.Label(ausgabe_rahmen, text="Dateinamenmuster, z. B. {NACHNAME}_{VORNAME}:").grid(row=1, column=0, columnspan=2, sticky="w")
        self.muster = ttk.Entry(ausgabe_rahmen, width=50)
        self.muster.grid(row=2, column=0, columnspan=2, sticky="w")

        ttk.Button(self, text="Auswahl übernehmen und prüfen", command=self._pruefe).grid(row=3, column=0, sticky="w")
        self.anzahl = ttk.Label(self, text="")
        self.anzahl.grid(row=3, column=1, sticky="w", padx=8)
        self.bericht = tk.Text(self, height=12, width=90, wrap="word", state="disabled")
        self.bericht.grid(row=4, column=0, columnspan=2, sticky="nsew", pady=6)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        self._art()

    def _alle_waehlen(self) -> None:
        """Wählt alle Zeilen aus und schaltet auf Zeilenauswahl um."""
        self.art.set("zeilen")
        self._art()
        self.zeilen.selection_clear(0, "end")
        self.zeilen.selection_set(0, "end")

    def _art(self) -> None:
        filterbetrieb = self.art.get() == "filter"
        self.filter_spalte.configure(state="readonly" if filterbetrieb else "disabled")
        self.filter_wert.configure(state="normal" if filterbetrieb else "disabled")

    def _zeige(self, zeilen: list[str]) -> None:
        schreibe_text(self.bericht, zeilen)

    def _pruefe(self) -> None:
        z = self.zustand
        if not z.tabelle:
            return
        if self.art.get() == "zeilen":
            gewaehlt = tuple(z.tabelle.datensaetze[i].excel_zeile for i in self.zeilen.curselection())
            auswahl = pruefung.Auswahl("zeilen", zeilen=gewaehlt)
        else:
            auswahl = pruefung.Auswahl("filter", filter_spalte=self.filter_spalte.get() or None, filter_wert=self.filter_wert.get())
        z.auswahl = auswahl
        z.ausgabemodus = self.modus.get()
        z.dateinamenmuster = self.muster.get().strip()
        z.pruefbericht = pruefung.erstelle_pruefbericht(
            tabelle=z.tabelle,
            kandidaten=z.kandidaten,
            entscheidungen=z.entscheidungen,
            auswahl=auswahl,
            modus=z.ausgabemodus,
            dateinamenmuster=z.dateinamenmuster or None,
        )
        zeilen = [f"Sperren: {len(z.pruefbericht.sperren)}, Warnungen: {len(z.pruefbericht.warnungen)}"]
        zeilen += [f"SPERRE: {m.text}" for m in z.pruefbericht.sperren]
        zeilen += [f"Warnung (Zeile {m.excel_zeile or '—'}{', ' + m.spalte if m.spalte else ''}): {m.text}" for m in z.pruefbericht.warnungen]
        self._zeige(zeilen)
        self.anzahl.configure(text=f"{len(pruefung.waehle_datensaetze(z.tabelle, auswahl))} Datensätze ausgewählt")
        self.app.aktualisiere_freigaben()

    def aktualisiere(self) -> None:
        z = self.zustand
        self.zeilen.delete(0, "end")
        self.filter_spalte["values"] = list(z.tabelle.spalten) if z.tabelle else []
        if z.tabelle:
            erste = z.tabelle.spalten[0]
            for datensatz in z.tabelle.datensaetze:
                wert = zuordnung.anzeigetext(datensatz.werte.get(erste))
                self.zeilen.insert("end", f"Zeile {datensatz.excel_zeile}: {wert}")


class SchrittVorschau(SchrittRahmen):
    nummer = 5
    titel = "Vorschau"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self._arbeitsordner: tempfile.TemporaryDirectory | None = None
        self._bilder: list[tk.PhotoImage] = []
        self._zeilen: dict[str, int] = {}  # Anzeigetext -> Excel-Zeile (P1.7)
        ttk.Label(self, text="Datensatz (Excel-Zeile):").grid(row=0, column=0, sticky="w")
        self.zeile = ttk.Combobox(self, state="readonly", width=12)
        self.zeile.grid(row=0, column=1, sticky="w")
        ttk.Button(self, text="Vorschau erzeugen", command=self._erzeuge).grid(row=0, column=2, padx=8)
        self.meldung = ttk.Label(self, text="", foreground="#a00000", wraplength=800)
        self.meldung.grid(row=1, column=0, columnspan=3, sticky="w")
        self.leinwand = tk.Canvas(self, background="#777777", height=500)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.leinwand.yview)
        self.leinwand.configure(yscrollcommand=scroll.set)
        self.leinwand.grid(row=2, column=0, columnspan=3, sticky="nsew")
        scroll.grid(row=2, column=3, sticky="ns")
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)

    def _erzeuge(self) -> None:
        z = self.zustand
        if not z.tabelle or not z.vorlage_text:
            return
        if not self.zeile.get():
            self.meldung.configure(text="Bitte einen Datensatz wählen.")
            return
        zeile = self._zeilen.get(self.zeile.get())
        datensatz = next((d for d in z.tabelle.datensaetze if d.excel_zeile == zeile), None)
        if datensatz is None:
            self.meldung.configure(text="Der gewählte Datensatz ist nicht mehr vorhanden. Bitte die Liste neu wählen.")
            self.aktualisiere()
            return
        ergebnis = self.app.pdflatex_suche()
        if not ergebnis.pfad:
            self.meldung.configure(text="pdflatex fehlt. Bitte Pfad angeben (Schritt 1).")
            return
        self._raeume_auf()
        self._arbeitsordner = tempfile.TemporaryDirectory(prefix="vorschau_")
        vorschau_ergebnis = vorschau.erzeuge_vorschau(
            vorlage=z.vorlage_text,
            nachbarn=z.nachbarn,
            kandidaten=z.kandidaten,
            entscheidungen=z.entscheidungen,
            datensatz=datensatz,
            uebersetzer=lauf.erzeuge_pdflatex_uebersetzer([str(ergebnis.pfad)]),
            arbeitsordner=Path(self._arbeitsordner.name),
        )
        self._zeige(vorschau_ergebnis)

    def _zeige(self, ergebnis: vorschau.Vorschau) -> None:
        self.leinwand.delete("all")
        self._bilder = []
        if not ergebnis.erfolgreich:
            text = ergebnis.grund or "Vorschau fehlgeschlagen."
            if ergebnis.log_auszug:
                text += "\n\nLog-Auszug:\n" + ergebnis.log_auszug
            self.meldung.configure(text=text)
            return
        meldung = ""
        if ergebnis.weitere_seiten:
            meldung = f"Es gibt {ergebnis.weitere_seiten} weitere Seiten. Gezeigt werden die ersten {len(ergebnis.bilder)}."
        self.meldung.configure(text=meldung)
        y = 0
        for bild in ergebnis.bilder:
            foto = tk.PhotoImage(file=str(bild))
            self._bilder.append(foto)
            self.leinwand.create_image(10, y + 10, anchor="nw", image=foto)
            y += foto.height() + 20
        self.leinwand.configure(scrollregion=(0, 0, 400, y))

    def _raeume_auf(self) -> None:
        if self._arbeitsordner is not None:
            self._arbeitsordner.cleanup()
        self._arbeitsordner = None

    def aktualisiere(self) -> None:
        z = self.zustand
        self._zeilen = {}
        if z.tabelle:
            for d in z.tabelle.datensaetze:
                anzeige = f"{d.excel_zeile}: {zuordnung.anzeigetext(d.werte.get(z.tabelle.spalten[0]))}"
                self._zeilen[anzeige] = d.excel_zeile
        self.zeile["values"] = list(self._zeilen)

    def destroy(self) -> None:
        self._raeume_auf()
        super().destroy()


class SchrittLauf(SchrittRahmen):
    nummer = 6
    titel = "Lauf"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        ttk.Label(self, text="Ausgabeordner:").grid(row=0, column=0, sticky="w")
        self.ordner = ttk.Entry(self, width=70)
        self.ordner.grid(row=0, column=1, sticky="ew")
        ttk.Button(self, text="Ordner wählen…", command=self._waehle_ordner).grid(row=0, column=2, padx=6)
        self.start = ttk.Button(self, text="Lauf starten", command=self._starte)
        self.start.grid(row=1, column=0, sticky="w", pady=6)
        self.fortschritt = ttk.Progressbar(self, length=400)
        self.fortschritt.grid(row=1, column=1, sticky="ew")
        self.status = ttk.Label(self, text="")
        self.status.grid(row=1, column=2, sticky="w", padx=6)
        self.zweiter_lauf = tk.BooleanVar(value=False)
        self._nachrichten: queue.Queue = queue.Queue()
        self._laeuft = False
        self._abfrage_id: str | None = None  # after()-Kennung, damit die Abfrage beim Schließen gestoppt werden kann
        self._ziel: Path | None = None  # Ausgabedatei des laufenden Laufs, für die Abschlussmeldung
        ttk.Checkbutton(
            self,
            text="Zweiten pdflatex-Lauf ausführen (für Verweise und Inhaltsverzeichnis)",
            variable=self.zweiter_lauf,
        ).grid(row=2, column=0, columnspan=3, sticky="w")
        self.ergebnis = tk.Text(self, height=14, wrap="word", state="disabled")
        self.ergebnis.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=6)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(3, weight=1)

    def _waehle_ordner(self) -> None:
        pfad = filedialog.askdirectory(title="Ausgabeordner wählen")
        if pfad:
            self.ordner.delete(0, "end")
            self.ordner.insert(0, pfad)
            self.zustand.ausgabeordner = Path(pfad)
            self.app.aktualisiere_freigaben()

    def _zeige(self, zeilen: list[str]) -> None:
        schreibe_text(self.ergebnis, zeilen)

    def _starte(self) -> None:
        z = self.zustand
        if not z.tabelle or z.auswahl is None or z.pruefbericht is None or not z.pruefbericht.darf_laufen:
            messagebox.showwarning("Lauf gesperrt", "Bitte zuerst die Prüfung ohne Sperren abschließen.")
            return
        if not self.ordner.get().strip():
            messagebox.showwarning("Ausgabeordner fehlt", "Bitte einen Ausgabeordner wählen.")
            return
        ordner = Path(self.ordner.get().strip())
        z.ausgabeordner = ordner
        try:
            ausgabe.pruefe_ausgabeordner(ordner)
        except ausgabe.AusgabeFehler as fehler:
            messagebox.showerror("Ausgabeordner", str(fehler))
            return
        pdflatex = self.app.pdflatex_suche()
        if not pdflatex.pfad:
            messagebox.showerror("pdflatex fehlt", "pdflatex wurde nicht gefunden.")
            return
        datensaetze = pruefung.waehle_datensaetze(z.tabelle, z.auswahl)
        if z.ausgabemodus == "zip":
            namen = benennung.eindeutige_namen(
                [benennung.fuelle_muster(z.dateinamenmuster, d.werte) for d in datensaetze]
            )
        else:
            namen = [f"Brief_{d.excel_zeile}" for d in datensaetze]
        hinweise: dict[int, list[str]] = {}
        for meldung in z.pruefbericht.warnungen:
            if meldung.excel_zeile:
                hinweise.setdefault(meldung.excel_zeile, []).append(meldung.text)

        ziel = ordner / ("serienbrief.pdf" if z.ausgabemodus == "ein_pdf" else "briefe.zip")
        try:
            ausgabe.pruefe_ziel(ziel, lambda p: messagebox.askyesno("Datei überschreiben?", f"{p.name} existiert. Überschreiben?"))
        except ausgabe.AusgabeFehler as fehler:
            messagebox.showinfo("Abgebrochen", str(fehler))
            return

        self.start.configure(state="disabled")
        self.app.sperre_alle_reiter()
        gesamt = max(len(datensaetze), 1)
        self.fortschritt.configure(maximum=gesamt, value=0)

        def ausgabe_schreiben(pdfs: list[lauf.BriefPdf]) -> None:
            if z.ausgabemodus == "zip":
                ausgabe.schreibe_zip([(p.name, p.pfad) for p in pdfs], ziel)
            else:
                ausgabe.fuehre_pdf_zusammen([p.pfad for p in pdfs], ziel)

        # Der Lauf läuft im Hintergrundthread. Der Thread fasst keine Widgets an (Tk ist nicht threadsicher).
        # Er meldet über die Queue, der Hauptthread fragt sie mit after() ab.
        self._laeuft = True
        self._ziel = ziel

        def fortschritt(nummer: int, _gesamt: int) -> None:
            self._nachrichten.put(("fortschritt", nummer))

        def arbeite() -> None:
            try:
                ergebnis = lauf.fuehre_lauf_aus(
                    vorlage=z.vorlage_text or "",
                    nachbarn=list(z.nachbarn),
                    kandidaten=list(z.kandidaten),
                    entscheidungen=dict(z.entscheidungen),
                    datensaetze=datensaetze,
                    dateinamen=namen,
                    hinweise_je_zeile=hinweise,
                    uebersetzer=lauf.erzeuge_pdflatex_uebersetzer([str(pdflatex.pfad)]),
                    ausgabe=ausgabe_schreiben,
                    fortschritt=fortschritt,
                    zweiter_lauf=self.zweiter_lauf.get(),
                )
                protokoll_pfad = protokoll.schreibe_protokoll(ergebnis.briefe, ordner)
                self._nachrichten.put(("fertig", ergebnis, protokoll_pfad))
            except Exception as fehler:  # Unerwartete Fehler dürfen die Oberfläche nicht blockieren
                self._nachrichten.put(("fehler", str(fehler)))

        threading.Thread(target=arbeite, daemon=True).start()
        self._abfrage_id = self.after(100, self._pruefe_nachrichten)

    def _pruefe_nachrichten(self) -> None:
        """Läuft im Hauptthread. Verarbeitet Fortschritt und das Ergebnis des Hintergrundlaufs."""
        while True:
            try:
                nachricht = self._nachrichten.get_nowait()
            except queue.Empty:
                break
            if nachricht[0] == "fortschritt":
                self.fortschritt.configure(value=nachricht[1])
                gesamt = self.fortschritt.cget("maximum")
                self.status.configure(text=f"Brief {nachricht[1]} von {gesamt} wird erzeugt …")
                continue
            self._laeuft = False
            self._abfrage_id = None
            self.start.configure(state="normal")
            self.status.configure(text="")
            self.app.gib_reiter_frei()
            if nachricht[0] == "fehler":
                messagebox.showerror("Lauf abgebrochen", f"Unerwarteter Fehler: {nachricht[1]}")
                return
            _, ergebnis, protokoll_pfad = nachricht
            zeilen = [f"Protokoll: {protokoll_pfad}"]
            if ergebnis.ausgabefehler:
                zeilen.append(f"Ausgabe fehlgeschlagen: {ergebnis.ausgabefehler}")
            zeilen += [f"Zeile {b.excel_zeile}: {b.status} {b.ausgabedatei or ''} {'; '.join(b.hinweise)}" for b in ergebnis.briefe]
            erzeugt = sum(1 for b in ergebnis.briefe if b.status.startswith("erfolgreich"))
            meldung = [f"{erzeugt} von {len(ergebnis.briefe)} Briefen erzeugt.", ""]
            if ergebnis.ausgabefehler:
                meldung.append(f"Ausgabe nicht geschrieben: {ergebnis.ausgabefehler}")
            elif self._ziel is not None:
                meldung += [f"Datei: {self._ziel.name}", f"Ort: {self._ziel.parent}"]
            meldung.append(f"Protokoll: {protokoll_pfad.name} im selben Ordner")
            messagebox.showinfo("Lauf abgeschlossen", "\n".join(meldung))
            self._zeige(zeilen)
            return
        if self._laeuft:
            self._abfrage_id = self.after(100, self._pruefe_nachrichten)

    def beende_abfrage(self) -> None:
        """Stoppt die after()-Abfrage vor dem Schließen des Fensters. Der Hintergrundthread ist ein Daemon und endet mit dem Programm."""
        if self._abfrage_id is not None:
            try:
                self.after_cancel(self._abfrage_id)
            except tk.TclError:
                pass
            self._abfrage_id = None
        self._laeuft = False

    def aktualisiere(self) -> None:
        z = self.zustand
        if z.ausgabeordner and not self.ordner.get():
            self.ordner.insert(0, str(z.ausgabeordner))
        self.start.configure(state="normal" if 6 in freigegebene_schritte(z) else "disabled")


FRAMES = {
    1: SchrittVorlage,
    2: SchrittExcel,
    3: SchrittZuordnung,
    4: SchrittPruefung,
    5: SchrittVorschau,
    6: SchrittLauf,
}
