"""Baut eine eigenständige App für das aktuelle System (auf jedem System einmal ausführen).

    macOS:   dist/Motorrad-Diagnose.app
    Windows: dist/Motorrad-Diagnose/Motorrad-Diagnose.exe
    Linux:   dist/Motorrad-Diagnose/Motorrad-Diagnose

Voraussetzung: pip install pyinstaller
"""
import PyInstaller.__main__

PyInstaller.__main__.run([
    "motodiag/__main__.py",
    "--name=Motorrad-Diagnose",
    "--windowed",
    "--noconfirm",
    "--collect-submodules=serial.tools",
])
