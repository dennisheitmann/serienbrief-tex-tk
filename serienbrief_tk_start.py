"""Startskript für PyInstaller. Ein Skript außerhalb des Pakets vermeidet relative Importe."""

from serienbrief_tk.gui.fenster import Hauptfenster


if __name__ == "__main__":
    Hauptfenster().mainloop()
