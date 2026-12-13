"""Baut eine eigenständige App für das aktuelle System (auf jedem System einmal ausführen).

    macOS:   dist/BikeFunk.app
    Windows: dist/BikeFunk/BikeFunk.exe
    Linux:   dist/BikeFunk/BikeFunk

Voraussetzung: pip install pyinstaller
"""
import PyInstaller.__main__

PyInstaller.__main__.run([
    "bikefunk/__main__.py",
    "--name=BikeFunk",
    "--windowed",
    "--noconfirm",
    "--collect-submodules=serial.tools",
])
