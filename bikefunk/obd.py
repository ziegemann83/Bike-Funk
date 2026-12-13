"""OBD2-Dienste (SAE J1979): Live-Daten, Fehlercodes, Fahrzeug-Identnummer."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .dtc import decode_dtc, describe
from .elm327 import ELM327, NoData


@dataclass(frozen=True)
class PID:
    pid: int
    name: str
    unit: str
    nbytes: int
    decode: Callable[[bytes], float]
    fmt: str = "{:.0f}"


PIDS: dict[int, PID] = {
    p.pid: p
    for p in [
        PID(0x04, "Motorlast", "%", 1, lambda d: d[0] * 100 / 255),
        PID(0x05, "Kühlmitteltemperatur", "°C", 1, lambda d: d[0] - 40),
        PID(0x06, "Kurzzeit-Gemischkorrektur", "%", 1, lambda d: (d[0] - 128) * 100 / 128, "{:+.1f}"),
        PID(0x07, "Langzeit-Gemischkorrektur", "%", 1, lambda d: (d[0] - 128) * 100 / 128, "{:+.1f}"),
        PID(0x0B, "Saugrohrdruck", "kPa", 1, lambda d: d[0]),
        PID(0x0C, "Drehzahl", "1/min", 2, lambda d: (d[0] * 256 + d[1]) / 4),
        PID(0x0D, "Geschwindigkeit", "km/h", 1, lambda d: d[0]),
        PID(0x0E, "Zündzeitpunkt", "° v. OT", 1, lambda d: d[0] / 2 - 64, "{:.1f}"),
        PID(0x0F, "Ansauglufttemperatur", "°C", 1, lambda d: d[0] - 40),
        PID(0x10, "Luftmasse", "g/s", 2, lambda d: (d[0] * 256 + d[1]) / 100, "{:.2f}"),
        PID(0x11, "Drosselklappe", "%", 1, lambda d: d[0] * 100 / 255),
        PID(0x14, "Lambdasonde 1 Spannung", "V", 2, lambda d: d[0] / 200, "{:.2f}"),
        PID(0x1F, "Laufzeit seit Start", "s", 2, lambda d: d[0] * 256 + d[1]),
        PID(0x21, "Strecke mit MIL an", "km", 2, lambda d: d[0] * 256 + d[1]),
        PID(0x2F, "Tankfüllstand", "%", 1, lambda d: d[0] * 100 / 255),
        PID(0x33, "Luftdruck", "kPa", 1, lambda d: d[0]),
        PID(0x4D, "Zeit mit MIL an", "min", 2, lambda d: d[0] * 256 + d[1]),
        PID(0x42, "Steuergerätespannung", "V", 2, lambda d: (d[0] * 256 + d[1]) / 1000, "{:.2f}"),
        PID(0x46, "Umgebungstemperatur", "°C", 1, lambda d: d[0] - 40),
        PID(0x5C, "Öltemperatur", "°C", 1, lambda d: d[0] - 40),
    ]
}


@dataclass
class Reading:
    pid: int
    name: str
    value: float
    unit: str
    text: str


@dataclass
class DTC:
    code: str
    kind: str  # "gespeichert", "ausstehend", "permanent"
    description: str


@dataclass
class Status:
    mil_on: bool
    dtc_count: int


@dataclass
class Monitor:
    name: str
    ready: bool


@dataclass
class FreezeFrame:
    dtc: str
    description: str
    readings: list[Reading]


_SPARK_CONT = ["Zündaussetzer", "Kraftstoffsystem", "Bauteile"]
_SPARK = ["Katalysator", "Kat-Heizung", "Tankentlüftung (EVAP)", "Sekundärluft", "Klimaanlage",
          "Lambdasonde", "Lambdasonden-Heizung", "Abgasrückführung (AGR)"]
_DIESEL = ["NMHC-Katalysator", "NOx-Nachbehandlung", "–", "Ladedruck", "–",
           "Abgassensor", "Partikelfilter", "AGR/VVT"]


_FRAME = re.compile(r"^([0-9A-F]):([0-9A-F]+)$")
_LENGTH = re.compile(r"^[0-9A-F]{3}$")


def assemble_messages(lines: list[str]) -> list[bytes]:
    """Wandelt ELM-Antwortzeilen in Nachrichten um.

    Einzelne Zeilen sind je eine Nachricht (ggf. von mehreren Steuergeräten).
    CAN-Mehrfachrahmen (ISO-TP, Kopfzeilen aus) sehen so aus::

        014
        0:490201314434
        1:...
    """
    lines = [ln.replace(" ", "").upper() for ln in lines]
    if any(_FRAME.match(ln) for ln in lines):
        length = next((int(ln, 16) for ln in lines if _LENGTH.match(ln)), None)
        frames = sorted(
            (int(m.group(1), 16), m.group(2)) for m in map(_FRAME.match, lines) if m
        )
        data = bytes.fromhex("".join(f for _, f in frames))
        return [data[:length] if length else data]

    messages = []
    for ln in lines:
        if re.fullmatch(r"([0-9A-F]{2})+", ln):
            messages.append(bytes.fromhex(ln))
    return messages


class OBD:
    def __init__(self, elm: ELM327):
        self.elm = elm

    @property
    def is_can(self) -> bool:
        return bool(self.elm.info and self.elm.info.is_can)

    def request(self, mode: int, pid: int | None = None, timeout: float | None = None, extra: bytes = b"") -> list[bytes]:
        """Sendet eine OBD-Anfrage und liefert die Nutzdaten (ohne Mode-/PID-Byte) je Antwort."""
        cmd = f"{mode:02X}" + (f"{pid:02X}" if pid is not None else "") + extra.hex().upper()
        msgs = assemble_messages(self.elm.command(cmd, timeout))
        header = bytes([mode + 0x40] + ([pid] if pid is not None else []))
        payloads = [m[len(header):] for m in msgs if m.startswith(header)]
        if not payloads:
            raise NoData(cmd)
        return payloads

    def supported_pids(self) -> set[int]:
        supported: set[int] = set()
        base = 0x00
        while base <= 0xE0:
            try:
                data = self.request(0x01, base)[0]
            except NoData:
                break
            mask = int.from_bytes(data[:4], "big")
            for i in range(32):
                if mask & (1 << (31 - i)):
                    supported.add(base + i + 1)
            if base + 0x20 not in supported:
                break
            base += 0x20
        return supported

    def read_pid(self, pid: int) -> Reading:
        spec = PIDS[pid]
        data = self.request(0x01, pid)[0]
        value = spec.decode(data[: spec.nbytes])
        return Reading(pid, spec.name, value, spec.unit, spec.fmt.format(value))

    def read_status(self) -> Status:
        a = self.request(0x01, 0x01)[0][0]
        return Status(mil_on=bool(a & 0x80), dtc_count=a & 0x7F)

    def read_readiness(self) -> list[Monitor]:
        """Bereitschaftstests (Readiness): welche Eigendiagnosen seit dem letzten Löschen fertig sind."""
        data = self.request(0x01, 0x01)[0]
        b, c, d = data[1], data[2], data[3]
        out = []
        for i, name in enumerate(_SPARK_CONT):
            if b & (1 << i):
                out.append(Monitor(name, not b & (1 << (i + 4))))
        names = _DIESEL if b & 0x08 else _SPARK
        for i, name in enumerate(names):
            if c & (1 << i) and name != "–":
                out.append(Monitor(name, not d & (1 << i)))
        return out

    def read_freeze_frame(self, pids: list[int]) -> FreezeFrame | None:
        """Freeze Frame (Mode 02): Messwerte im Moment, als der Fehler gespeichert wurde."""
        try:
            data = self.request(0x02, 0x02, extra=b"\x00")[0]
        except NoData:
            return None
        if len(data) >= 3 and data[0] == 0x00:  # Rahmennummer mitgesendet
            data = data[1:]
        if len(data) < 2 or (data[0] == 0 and data[1] == 0):
            return None
        code = decode_dtc(data[0], data[1])
        readings = []
        for pid in pids:
            spec = PIDS.get(pid)
            if not spec:
                continue
            try:
                raw = self.request(0x02, pid, extra=b"\x00")[0]
            except NoData:
                continue
            if len(raw) > spec.nbytes and raw[0] == 0x00:
                raw = raw[1:]
            if len(raw) < spec.nbytes:
                continue
            value = spec.decode(raw[: spec.nbytes])
            readings.append(Reading(pid, spec.name, value, spec.unit, spec.fmt.format(value)))
        return FreezeFrame(code, describe(code), readings)

    def read_dtcs(self, mode: int = 0x03) -> list[DTC]:
        kind = {0x03: "gespeichert", 0x07: "ausstehend", 0x0A: "permanent"}[mode]
        try:
            payloads = self.request(mode)
        except NoData:
            return []
        codes: list[str] = []
        for p in payloads:
            if self.is_can:
                p = p[1 : 1 + 2 * p[0]] if p else b""
            for i in range(0, len(p) - 1, 2):
                if p[i] == 0 and p[i + 1] == 0:
                    continue
                code = decode_dtc(p[i], p[i + 1])
                if code not in codes:
                    codes.append(code)
        return [DTC(c, kind, describe(c)) for c in codes]

    def clear_dtcs(self) -> None:
        lines = self.elm.command("04", timeout=10)
        if not any(ln.replace(" ", "").startswith("44") for ln in lines):
            raise RuntimeError("Steuergerät hat das Löschen nicht bestätigt: " + " ".join(lines))

    def read_vin(self) -> str | None:
        try:
            payloads = self.request(0x09, 0x02, timeout=8)
        except NoData:
            return None
        if self.is_can:
            raw = payloads[0][1:]  # erstes Byte = Anzahl Datensätze
        else:
            # K-Line: mehrere Antworten mit je Sequenzbyte + 4 Datenbytes
            raw = b"".join(p[1:] for p in sorted(payloads, key=lambda p: p[0]))
        vin = raw.lstrip(b"\x00").decode("ascii", errors="replace").strip()
        return vin or None
