"""Startpunkt der Tk-Variante. Aufruf: `python -m serienbrief_tk` im Ordner `tk/`."""

from __future__ import annotations

from .gui.fenster import Hauptfenster


def main() -> None:
    fenster = Hauptfenster()
    fenster.mainloop()


if __name__ == "__main__":
    main()
