"""CAN-Mitschnitte: speichern, laden und offline auswerten.

Lesbare Formate (automatisch erkannt):

* BikeFunk / can-utils:   ``0A0#1E9F964E0000002B``
* candump -L:              ``(1700000000.123456) can0 0A0#1E9F964E0000002B``
* candump (Standard):      ``can0  0A0   [8]  1E 9F 96 4E 00 00 00 2B``
* ELM327 ATMA (ATH1):      ``0A0 1E 9F 96 4E 00 00 00 2B`` oder ``0A01E9F964E0000002B``

Gespeichert wird im BikeFunk-Format mit Kopfzeilen (``# Dauer: 10.0 s``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from .uds import DIDS, NRC


@dataclass
class Frame:
    t: float | None
    can_id: int
    data: bytes


@dataclass
class Capture:
    frames: list[Frame]
    duration: float | None = None
    source: str = ""
    note: str = ""

    def to_text(self) -> str:
        head = [
            "# BikeFunk-Mitschnitt",
            f"# Erstellt: {datetime.now():%Y-%m-%d %H:%M:%S}",
        ]
        if self.duration:
            head.append(f"# Dauer: {self.duration:.1f} s")
        if self.note:
            head.append(f"# Notiz: {self.note}")
        body = [f"{f.can_id:03X}#{f.data.hex().upper()}" for f in self.frames]
        return "\n".join(head + body) + "\n"


@dataclass
class BusStat:
    can_id: int
    count: int = 0
    last: bytes = b""
    changing: set[int] = field(default_factory=set)
    mins: list[int] = field(default_factory=list)
    maxs: list[int] = field(default_factory=list)
    lengths: set[int] = field(default_factory=set)


_CANDUMP_L = re.compile(r"^\((\d+(?:\.\d+)?)\)\s+\S+\s+([0-9A-F]{3,8})#([0-9A-F]*)$")
_CANDUMP = re.compile(r"^(?:\((\d+(?:\.\d+)?)\)\s+)?\S+\s+([0-9A-F]{3,8})\s+\[(\d)\]\s*((?:[0-9A-F]{2}\s*)*)$")
_PLAIN = re.compile(r"^([0-9A-F]{3,8})#([0-9A-F]*)$")
_ELM_SPACED = re.compile(r"^([0-9A-F]{3}|[0-9A-F]{8})\s((?:[0-9A-F]{2}\s?){1,8})$")
_HEX = re.compile(r"^[0-9A-F]+$")
_DURATION = re.compile(r"Dauer:\s*([\d.,]+)\s*s", re.I)


def parse_line(line: str) -> Frame | None:
    ln = line.strip().upper()
    if not ln or ln.startswith("#"):
        return None
    if m := _CANDUMP_L.match(ln):
        return Frame(float(m.group(1)), int(m.group(2), 16), bytes.fromhex(m.group(3)))
    if m := _CANDUMP.match(ln):
        t = float(m.group(1)) if m.group(1) else None
        return Frame(t, int(m.group(2), 16), bytes.fromhex(m.group(4).replace(" ", ""))[: int(m.group(3))])
    if m := _PLAIN.match(ln):
        return Frame(None, int(m.group(1), 16), bytes.fromhex(m.group(2)))
    if m := _ELM_SPACED.match(ln):
        return Frame(None, int(m.group(1), 16), bytes.fromhex(m.group(2).replace(" ", "")))
    if _HEX.match(ln) and len(ln) >= 5:
        # ELM ohne Leerzeichen: 11-bit-ID (3 Zeichen) → ungerade Länge, 29-bit (8 Zeichen) → gerade
        idl = 3 if len(ln) % 2 else 8
        if len(ln) > idl and (len(ln) - idl) // 2 <= 8:
            return Frame(None, int(ln[:idl], 16), bytes.fromhex(ln[idl:]))
    return None


def parse_capture(text: str, source: str = "") -> Capture:
    frames, duration, skipped = [], None, 0
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            if m := _DURATION.search(line):
                duration = float(m.group(1).replace(",", "."))
            continue
        f = parse_line(line)
        if f:
            frames.append(f)
        elif line.strip():
            skipped += 1
    times = [f.t for f in frames if f.t is not None]
    if duration is None and len(times) > 1:
        duration = max(times) - min(times)
    note = f"{skipped} Zeilen nicht erkannt" if skipped else ""
    return Capture(frames, duration, source, note)


def analyze(capture: Capture) -> list[BusStat]:
    stats: dict[int, BusStat] = {}
    for f in capture.frames:
        s = stats.get(f.can_id)
        if s is None:
            s = stats[f.can_id] = BusStat(f.can_id, mins=list(f.data), maxs=list(f.data))
        s.count += 1
        s.lengths.add(len(f.data))
        if s.last:
            s.changing |= {i for i in range(min(len(f.data), len(s.last))) if f.data[i] != s.last[i]}
        for i, b in enumerate(f.data):
            if i < len(s.mins):
                s.mins[i] = min(s.mins[i], b)
                s.maxs[i] = max(s.maxs[i], b)
            else:
                s.mins.append(b)
                s.maxs.append(b)
        s.last = f.data
    return sorted(stats.values(), key=lambda s: s.can_id)


def reassemble(pairs: list[tuple[int, bytes]]) -> list[tuple[int, bytes]]:
    """Setzt ISO-TP-Nachrichten (Einzel-, Erst- und Folgerahmen) je CAN-ID zusammen."""
    out: list[tuple[int, bytes]] = []
    pending: dict[int, tuple[int, bytearray]] = {}
    for can_id, data in pairs:
        if not data:
            continue
        kind = data[0] >> 4
        if kind == 0 and 0 < (data[0] & 0xF) <= len(data) - 1:
            out.append((can_id, data[1 : 1 + (data[0] & 0xF)]))
        elif kind == 1 and len(data) >= 2:
            pending[can_id] = (((data[0] & 0xF) << 8) | data[1], bytearray(data[2:]))
        elif kind == 2 and can_id in pending:
            length, buf = pending[can_id]
            buf += data[1:]
            if len(buf) >= length:
                out.append((can_id, bytes(buf[:length])))
                del pending[can_id]
    return out


def _explain(msg: bytes) -> str:
    sid = msg[0]
    if sid == 0x7F and len(msg) >= 3:
        return f"Ablehnung von {msg[1]:02X}: {NRC.get(msg[2], f'Code {msg[2]:02X}')}"
    if sid == 0x62 and len(msg) >= 3:
        did = int.from_bytes(msg[1:3], "big")
        val = msg[3:].strip(b"\x00 \xff")
        txt = f"„{val.decode()}“" if val and all(32 <= b < 127 for b in val) else msg[3:].hex(" ").upper()
        return f"Antwort {did:04X} {DIDS.get(did, '')}: {txt}"
    if sid == 0x22 and len(msg) >= 3:
        did = int.from_bytes(msg[1:3], "big")
        return f"Anfrage Kennung {did:04X} {DIDS.get(did, '')}"
    names = {0x3E: "Tester Present", 0x7E: "Tester Present OK", 0x19: "Fehlerspeicher-Anfrage (UDS)",
             0x59: "Fehlerspeicher-Antwort (UDS)", 0x10: "Sitzungswechsel", 0x50: "Sitzung gewechselt",
             0x27: "Sicherheitszugriff", 0x67: "Sicherheitszugriff-Antwort", 0x2E: "SCHREIBEN",
             0x6E: "Schreiben bestätigt", 0x14: "Fehler löschen", 0x54: "Fehler gelöscht",
             0x31: "Routine", 0x71: "Routine-Antwort", 0x11: "Reset", 0x51: "Reset-Antwort"}
    if 0x01 <= sid <= 0x0A:
        return f"OBD-Anfrage Mode {sid:02X}"
    if 0x41 <= sid <= 0x4A:
        return f"OBD-Antwort Mode {sid - 0x40:02X}"
    return names.get(sid, "")


def diagnostic_messages(capture: Capture) -> list[tuple[int, bytes, str]]:
    """Diagnoseverkehr (IDs 700–7FF) im Mitschnitt finden und erklären."""
    pairs = [(f.can_id, f.data) for f in capture.frames if 0x700 <= f.can_id <= 0x7FF]
    return [(cid, m, _explain(m)) for cid, m in reassemble(pairs)]


def report(capture: Capture) -> list[str]:
    stats = analyze(capture)
    dur = capture.duration
    lines = []
    if capture.source:
        lines.append(f"Mitschnitt: {capture.source}")
    lines.append(f"{len(capture.frames)} Rahmen, {len(stats)} CAN-IDs" +
                 (f", {dur:.1f} s" if dur else ", Dauer unbekannt"))
    if capture.note:
        lines.append(f"Hinweis: {capture.note}")
    if not stats:
        lines.append("Keine CAN-Rahmen erkannt.")
        return lines
    lines.append("  ID    Anzahl   Hz     letzte Daten              ändernde Bytes (min–max)")
    for s in stats:
        hz = f"{s.count / dur:5.1f}" if dur else "   – "
        ranges = "  ".join(f"B{i}:{s.mins[i]:02X}–{s.maxs[i]:02X}" for i in sorted(s.changing)) or "–"
        lines.append(f"  {s.can_id:03X}  {s.count:7d}  {hz}   {s.last.hex(' ').upper():25}  {ranges}")
    diag = diagnostic_messages(capture)
    if diag:
        lines.append("")
        lines.append(f"Diagnoseverkehr ({len(diag)} Nachrichten):")
        for cid, msg, expl in diag[:200]:
            lines.append(f"  {cid:03X}  {msg.hex(' ').upper()[:47]:47}  {expl}")
        if len(diag) > 200:
            lines.append(f"  … {len(diag) - 200} weitere")
    return lines
