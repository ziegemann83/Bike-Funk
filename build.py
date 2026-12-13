"""Baut eine eigenständige App für das aktuelle System (auf jedem System einmal ausführen).

    macOS:   dist/BikeFunk.app
    Windows: dist/BikeFunk/BikeFunk.exe
    Linux:   dist/BikeFunk/BikeFunk

Voraussetzung: pip install pyinstaller
"""
import plistlib
import sys
from pathlib import Path

import PyInstaller.__main__

PyInstaller.__main__.run([
    "bikefunk_app.py",
    "--name=BikeFunk",
    "--windowed",
    "--noconfirm",
    "--collect-submodules=serial.tools",
    "--collect-submodules=bleak",
])

# macOS: Bluetooth-Nutzungshinweis in die Info.plist schreiben, sonst verweigert
# das System den BLE-Zugriff der App (stiller Abbruch beim ersten Scan).
if sys.platform == "darwin":
    plist_path = Path("dist/BikeFunk.app/Contents/Info.plist")
    if plist_path.exists():
        data = plistlib.loads(plist_path.read_bytes())
        data["NSBluetoothAlwaysUsageDescription"] = (
            "BikeFunk verbindet sich mit deinem Bluetooth-OBD-Adapter, um "
            "Motordaten auszulesen."
        )
        plist_path.write_bytes(plistlib.dumps(data))
        print("Info.plist: Bluetooth-Recht ergänzt.")
