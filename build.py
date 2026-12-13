"""Baut eine eigenständige App für das aktuelle System (auf jedem System einmal ausführen).

    macOS:   dist/BikeFunk.app
    Windows: dist/BikeFunk/BikeFunk.exe
    Linux:   dist/BikeFunk/BikeFunk

Voraussetzung: pip install pyinstaller
"""
import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path

import PyInstaller.__main__

# Icon je Plattform (macOS .icns, Windows .ico).
_icon = {"darwin": "assets/icon.icns", "win32": "assets/icon.ico"}.get(sys.platform)

args = [
    "bikefunk_app.py",
    "--name=BikeFunk",
    "--windowed",
    "--noconfirm",
    "--collect-submodules=serial.tools",
    "--collect-submodules=bleak",
    "--collect-data=certifi",  # CA-Zertifikate mitnehmen (sonst SSL-Fehler beim Update)
    # Fenster-/Dock-Icon zur Laufzeit (QIcon lädt das PNG)
    f"--add-data=assets/icon.png{os.pathsep}assets",
]
if _icon and Path(_icon).exists():
    args.append(f"--icon={_icon}")

PyInstaller.__main__.run(args)

# macOS: Bluetooth-Nutzungshinweis in die Info.plist schreiben, sonst verweigert
# das System den BLE-Zugriff der App (stiller Abbruch beim ersten Scan).
if sys.platform == "darwin":
    app_path = Path("dist/BikeFunk.app")
    plist_path = app_path / "Contents/Info.plist"
    if plist_path.exists():
        data = plistlib.loads(plist_path.read_bytes())
        data["NSBluetoothAlwaysUsageDescription"] = (
            "BikeFunk verbindet sich mit deinem Bluetooth-OBD-Adapter, um "
            "Motordaten auszulesen."
        )
        # Echte Version eintragen (sonst zeigt PyInstaller 0.0.0).
        m = re.search(r'__version__\s*=\s*"([^"]+)"', Path("bikefunk/__init__.py").read_text())
        if m:
            data["CFBundleShortVersionString"] = m.group(1)
            data["CFBundleVersion"] = m.group(1)
        plist_path.write_bytes(plistlib.dumps(data))
        print("Info.plist: Bluetooth-Recht + Version ergänzt.")
        # WICHTIG: Nach dem Ändern der Info.plist neu signieren. Sonst passt die
        # ad-hoc-Signatur nicht mehr zur Plist und macOS meldet die App beim
        # (frischen) Download als „beschädigt" und öffnet sie gar nicht.
        try:
            subprocess.run(
                ["codesign", "--force", "--deep", "--sign", "-", str(app_path)],
                check=True,
            )
            print("App ad-hoc neu signiert (Signatur passt wieder zur Info.plist).")
        except Exception as exc:  # noqa: BLE001
            print(f"WARNUNG: Neu-Signieren fehlgeschlagen: {exc}")
