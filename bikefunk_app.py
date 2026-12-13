"""Startpunkt für die gepackte App (PyInstaller).

Importiert das Paket ``bikefunk`` absolut, damit die relativen Importe darin
auch im gepackten Programm funktionieren. Für den Start aus dem Quellcode
genügt weiterhin ``python -m bikefunk``.
"""

import sys

from bikefunk.__main__ import run

if __name__ == "__main__":
    sys.exit(run())
