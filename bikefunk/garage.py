"""Garage: gespeicherte Fahrzeuge, was an ihnen funktioniert, und der Diagnose-Verlauf.

Gespeichert wird lokal als JSON im Benutzerordner (nichts geht ins Internet):

* macOS:   ~/Library/Application Support/BikeFunk/garage.json
* Windows: %APPDATA%\\BikeFunk\\garage.json
* Linux:   ~/.local/share/bikefunk/garage.json

``BIKEFUNK_HOME`` überschreibt den Ordner (z. B. für Tests oder einen USB-Stick).
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path


def data_dir() -> Path:
    if os.environ.get("BIKEFUNK_HOME"):
        return Path(os.environ["BIKEFUNK_HOME"])
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "BikeFunk"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / "BikeFunk"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "bikefunk"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Garage:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "garage.json"
        self.vehicles: dict[str, dict] = {}
        self.sessions: list[dict] = []
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.vehicles = data.get("vehicles", {})
                self.sessions = data.get("sessions", [])
            except (OSError, ValueError):
                # Kaputte Datei nicht überschreiben, sondern beiseitelegen
                self.path.rename(self.path.with_suffix(f".defekt-{datetime.now():%Y%m%d%H%M%S}.json"))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"vehicles": self.vehicles, "sessions": self.sessions}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        tmp.replace(self.path)  # atomar: nie eine halb geschriebene Garage

    @staticmethod
    def key_for(vin: str | None, protocol: str) -> str:
        vin = (vin or "").strip()
        return vin if len(vin) == 17 else f"ohne FIN · {protocol}"

    # --- Fahrzeuge ------------------------------------------------------------------
    def record_connection(self, vin: str | None, protocol: str, adapter: str, supported: list[str]) -> str:
        key = self.key_for(vin, protocol)
        v = self.vehicles.setdefault(
            key, {"name": "", "vin": vin if key == vin else None, "first_seen": _now(), "ecus": {}, "notes": ""}
        )
        v.update(protocol=protocol, adapter=adapter, last_seen=_now(), supported=supported)
        self.save()
        return key

    def record_ecus(self, key: str, ecus: list[str]) -> None:
        v = self.vehicles.get(key)
        if v is None:
            return
        for label in ecus:
            v["ecus"].setdefault(label, {})
        self.save()

    def record_ident(self, key: str, ecu_label: str, ident: dict[str, str]) -> None:
        v = self.vehicles.get(key)
        if v is None:
            return
        v["ecus"].setdefault(ecu_label, {}).update(ident)
        self.save()

    def rename(self, key: str, name: str) -> None:
        if key in self.vehicles:
            self.vehicles[key]["name"] = name.strip()
            self.save()

    def set_notes(self, key: str, notes: str) -> None:
        if key in self.vehicles:
            self.vehicles[key]["notes"] = notes
            self.save()

    def remove_vehicle(self, key: str) -> None:
        """Entfernt das Fahrzeug UND seinen Verlauf – sonst blieben verwaiste Einträge zurück."""
        self.vehicles.pop(key, None)
        self.sessions = [s for s in self.sessions if s.get("vehicle") != key]
        self.save()

    def display_name(self, key: str) -> str:
        v = self.vehicles.get(key, {})
        return v.get("name") or key

    # --- Verlauf --------------------------------------------------------------------
    def record_session(self, key: str, **data) -> dict:
        entry = {"vehicle": key, "time": _now(), **data}
        self.sessions.append(entry)
        self.save()
        return entry

    def remove_session(self, entry: dict) -> None:
        self.sessions = [s for s in self.sessions if s is not entry and s != entry]
        self.save()

    def history(self, key: str) -> list[dict]:
        return sorted((s for s in self.sessions if s.get("vehicle") == key), key=lambda s: s["time"], reverse=True)
