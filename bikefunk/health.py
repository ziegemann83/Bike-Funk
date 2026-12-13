"""Klartext-Auswertungen: Batterie/Ladung und CSV-Aufzeichnung der Live-Daten."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from typing import TextIO


@dataclass
class BatteryVerdict:
    voltage: float
    engine_running: bool
    level: str  # "ok", "warn", "bad"
    text: str


def parse_voltage(text: str) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)", text or "")
    return float(m.group(1).replace(",", ".")) if m else None


def battery_verdict(voltage: float, engine_running: bool) -> BatteryVerdict:
    """Faustregeln für 12-V-Blei-/AGM-Batterien (Lithium-Batterien liegen etwas höher)."""
    v = voltage
    if engine_running:
        if v > 14.8:
            return BatteryVerdict(v, True, "bad", "Überladung – Laderegler prüfen")
        if v >= 13.5:
            return BatteryVerdict(v, True, "ok", "Ladung in Ordnung")
        if v >= 13.0:
            return BatteryVerdict(v, True, "warn", "Lädt knapp – bei höherer Drehzahl nochmal messen")
        return BatteryVerdict(v, True, "bad", "Lädt nicht – Laderegler, Lichtmaschine oder Stecker prüfen")
    if v >= 12.6:
        return BatteryVerdict(v, False, "ok", "Batterie voll")
    if v >= 12.4:
        return BatteryVerdict(v, False, "ok", "Batterie gut (ca. 75 %)")
    if v >= 12.2:
        return BatteryVerdict(v, False, "warn", "Batterie halb voll – nachladen")
    if v >= 11.8:
        return BatteryVerdict(v, False, "bad", "Batterie schwach – laden und testen")
    return BatteryVerdict(v, False, "bad", "Batterie sehr schwach oder defekt")


class CsvLogger:
    """Schreibt Live-Daten als CSV (Semikolon, Dezimalkomma – öffnet direkt in Excel/LibreOffice)."""

    def __init__(self, stream: TextIO, columns: list[tuple[int, str, str]]):
        self.stream = stream
        self.pids = [pid for pid, _, _ in columns]
        self.writer = csv.writer(stream, delimiter=";")
        self.writer.writerow(["Zeit"] + [f"{name} [{unit}]" for _, name, unit in columns])
        self.rows = 0

    def write(self, readings) -> None:
        by_pid = {r.pid: r.value for r in readings}
        row = [datetime.now().strftime("%H:%M:%S.%f")[:-3]]
        for pid in self.pids:
            v = by_pid.get(pid)
            row.append("" if v is None else f"{v:.2f}".replace(".", ","))
        self.writer.writerow(row)
        self.rows += 1
        self.stream.flush()

    def close(self) -> None:
        self.stream.close()
