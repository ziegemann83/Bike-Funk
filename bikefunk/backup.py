"""Sicherungen von ausgelesenem Steuergerät-Speicher – mit Prüfsumme.

Eine Sicherung besteht aus zwei Dateien nebeneinander:

* ``<name>.bin``  – die Roh-Bytes, genau so, wie das Steuergerät sie geliefert hat
* ``<name>.json`` – Begleitzettel: Fahrzeug, Steuergerät, Startadresse, Länge,
  Zeitpunkt und der SHA-256 der ``.bin`` (damit man später prüfen kann,
  ob die Sicherung unverändert ist)

Dieses Modul schreibt und prüft nur Dateien. Es verändert nie ein Steuergerät.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class Backup:
    path: Path  # die .bin-Datei
    data: bytes
    meta: dict

    @property
    def sidecar(self) -> Path:
        return self.path.with_suffix(".json")


def save_backup(
    path: str | Path,
    data: bytes,
    *,
    vehicle: str = "",
    ecu: str = "",
    start: int = 0,
    note: str = "",
) -> Backup:
    """Schreibt Roh-Bytes + Begleitzettel. Gibt die Sicherung zurück.

    ``path`` ist der Pfad der ``.bin``-Datei (Endung wird ergänzt, falls sie fehlt).
    """
    path = Path(path)
    if path.suffix.lower() != ".bin":
        path = path.with_suffix(".bin")
    meta = {
        "programm": "BikeFunk",
        "erstellt": datetime.now().isoformat(timespec="seconds"),
        "fahrzeug": vehicle,
        "steuergeraet": ecu,
        "startadresse": f"{start:#010X}",
        "laenge": len(data),
        "sha256": sha256(data),
        "notiz": note,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return Backup(path, data, meta)


def verify_backup(path: str | Path) -> tuple[bool, str]:
    """Prüft, ob eine Sicherung heil ist: existiert sie, stimmt Länge und SHA-256?

    Gibt ``(ok, Klartext)`` zurück.
    """
    path = Path(path)
    if path.suffix.lower() != ".bin":
        path = path.with_suffix(".bin")
    sidecar = path.with_suffix(".json")
    if not path.exists():
        return False, f"Datei fehlt: {path.name}"
    data = path.read_bytes()
    if not sidecar.exists():
        return False, f"Begleitzettel fehlt ({sidecar.name}) – Prüfsumme nicht vergleichbar. {len(data)} Bytes vorhanden."
    try:
        meta = json.loads(sidecar.read_text(encoding="utf-8"))
    except ValueError:
        return False, f"Begleitzettel {sidecar.name} ist beschädigt."
    if meta.get("laenge") != len(data):
        return False, f"Länge weicht ab: Zettel {meta.get('laenge')} Bytes, Datei {len(data)} Bytes."
    actual = sha256(data)
    if meta.get("sha256") != actual:
        return False, "Prüfsumme stimmt NICHT – die Sicherung wurde verändert oder ist beschädigt."
    return True, f"Sicherung heil: {len(data)} Bytes, SHA-256 {actual[:16]}…"
