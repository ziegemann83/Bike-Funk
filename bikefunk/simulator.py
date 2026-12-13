"""Simulierter ELM327 an einem Euro-5-Motorrad – zum Testen ohne Hardware.

Er verhält sich wie ein echter Adapter: gleiche Befehle, gleiches Antwortformat
(CAN-Mehrfachrahmen, Kopfzeilen an/aus, Empfangsfilter). Am simulierten
CAN-Bus hängen drei Steuergeräte:

    7E0 → 7E8  Motorsteuergerät (OBD2 + UDS)
    710 → 718  ABS (nur UDS, kein OBD)
    720 → 728  Cockpit (antwortet kaum)

Alle Kennungen, Nummern und die FIN sind erfunden.
"""

from __future__ import annotations

import math
import time

VIN = "SIMVOGE5250000001"  # erfundene Demo-FIN, kein echtes Fahrzeug
ENGINE, ABS, DASH = 0x7E0, 0x710, 0x720


class SimulatorTransport:
    def __init__(self, protocol: str = "6", start: float | None = None):
        self.protocol = protocol  # "6" = CAN 11 bit 500k, "5" = K-Line KWP Fast-Init
        self.t0 = start if start is not None else time.monotonic()
        self.stored = [(0x01, 0x30), (0x05, 0x62)]  # P0130, P0562
        self.pending = [(0x01, 0x71)]  # P0171
        self.abs_dtcs = [(0x50, 0x14, 0x31, 0x09)]  # C1014-31, bestätigt + aktuell
        self.readiness_done = True  # nach dem Löschen sind die Bereitschaftstests "nicht bereit"
        self.weak_battery = False
        # Freeze Frame zum ersten gespeicherten Fehler (Mode 02)
        self.freeze = {0x04: 41, 0x05: 88, 0x0C: 5420, 0x0D: 74, 0x11: 33, 0x42: 11.9}
        # Motorsteuergerät gibt einen kleinen Bereich frei (Demo); ABS nur nach Freischaltung.
        self.mem_start = 0x00140000
        self.mem = bytes((i * 37 + 11) & 0xFF for i in range(0x400))  # 1 KiB Demo-Daten
        self._reset_adapter()

    def _reset_adapter(self) -> None:
        self.echo, self.spaces, self.headers = True, True, False
        self.header = 0x7DF
        self.cra: int | None = None
        self.cm: int | None = None
        self.cf: int | None = None

    @property
    def is_can(self) -> bool:
        return self.protocol in "6789"

    # --- Fahrzustand -------------------------------------------------------------
    def _state(self, t: float | None = None) -> dict[str, float]:
        t = time.monotonic() - self.t0 if t is None else t
        throttle = max(0.0, math.sin(t / 4)) * 70
        rpm = 1350 + throttle * 110 + 40 * math.sin(t * 3)
        return {
            "t": t,
            "throttle": throttle,
            "rpm": rpm,
            "speed": throttle * 1.6,
            "coolant": min(92.0, 35 + t * 0.8),
            "load": 18 + throttle,
        }

    def _pid_bytes(self, pid: int) -> bytes | None:
        s = self._state()
        rpm = int(s["rpm"] * 4)
        mil = 0x80 if self.stored else 0
        table = {
            0x01: bytes([mil | len(self.stored), 0x07 if self.readiness_done else 0x67, 0x65,
                         0x00 if self.readiness_done else 0x65]),
            0x04: bytes([int(s["load"] * 255 / 100)]),
            0x05: bytes([int(s["coolant"] + 40)]),
            0x06: bytes([int(128 + 4 + 6 * math.sin(s["t"]))]),      # Kurzzeit-Gemischkorrektur ~+3 %
            0x07: bytes([134]),                                       # Langzeit-Gemischkorrektur ~+5 %
            0x0B: bytes([int(35 + s["throttle"] * 0.9)]),
            0x0C: bytes([rpm >> 8, rpm & 0xFF]),
            0x0D: bytes([int(s["speed"])]),
            0x0E: bytes([int((12 + s["throttle"] / 5 + 64) * 2)]),
            0x0F: bytes([28 + 40]),
            0x11: bytes([int(s["throttle"] * 255 / 100)]),
            0x14: bytes([max(0, min(255, int((0.45 + 0.35 * math.sin(s["t"])) * 200))), 0xFF]),  # Lambda-Spannung
            0x1F: int(s["t"]).to_bytes(2, "big"),
            0x21: (37 if self.stored else 0).to_bytes(2, "big"),
            0x2F: bytes([int(63 * 255 / 100)]),
            0x33: bytes([98]),
            0x4D: (12 if self.stored else 0).to_bytes(2, "big"),  # Zeit mit MIL an (min)
            0x42: int((11900 if self.weak_battery else 13800) + 150 * math.sin(s["t"])).to_bytes(2, "big"),
            0x46: bytes([21 + 40]),
        }
        if pid in (0x00, 0x20, 0x40):
            supported = set(table) | {0x20, 0x40}
            mask = 0
            for p in supported:
                if pid < p <= pid + 32:
                    mask |= 1 << (31 - (p - pid - 1))
            return mask.to_bytes(4, "big") if mask else None
        return table.get(pid)

    # --- Steuergeräte --------------------------------------------------------------
    def _engine(self, req: bytes) -> list[bytes]:
        mode = req[0]
        if mode == 0x01 and len(req) == 2:
            data = self._pid_bytes(req[1])
            return [] if data is None else [bytes([0x41, req[1]]) + data]
        if mode in (0x03, 0x07):
            codes = self.stored if mode == 0x03 else self.pending
            flat = bytes(b for c in codes for b in c)
            if self.is_can:
                return [bytes([mode + 0x40, len(codes)]) + flat]
            if not codes:  # K-Line: immer 3 Codes je Nachricht, mit 0000 aufgefüllt
                return [bytes([mode + 0x40]) + bytes(6)]
            return [
                bytes([mode + 0x40]) + bytes(b for c in codes[i : i + 3] for b in c).ljust(6, b"\x00")
                for i in range(0, len(codes), 3)
            ]
        if mode == 0x02 and len(req) == 3:
            data = self._freeze_bytes(req[1])
            return [data] if data else []
        if mode == 0x0A:
            return []
        if mode == 0x04:
            self.stored, self.pending = [], []
            self.readiness_done = False
            return [b"\x44"]
        if mode == 0x09 and req[1:] == b"\x02":
            if self.is_can:
                return [b"\x49\x02\x01" + VIN.encode()]
            raw = b"\x00\x00\x00" + VIN.encode()  # K-Line: 5 Nachrichten à 4 Bytes
            return [bytes([0x49, 0x02, i + 1]) + raw[i * 4 : i * 4 + 4] for i in range(5)]
        if mode == 0x3E:
            return [b"\x7e\x00"]
        if mode == 0x22:
            dids = {
                0xF187: b"SIM-ECU-525-01",
                0xF18A: b"SIMSUPPLIER",
                0xF18C: b"SN00012345",
                0xF190: VIN.encode(),
                0xF191: b"HW-1.3",
                0xF195: b"SW 2.07.11",
                0xF197: b"ENGINE",
            }
            did = int.from_bytes(req[1:3], "big")
            return [b"\x62" + req[1:3] + dids[did]] if did in dids else [b"\x7f\x22\x31"]
        if mode == 0x19 and req[1:2] == b"\x02":
            recs = b"".join(bytes(c) + b"\x00\x2f" for c in self.stored)
            return [b"\x59\x02\xff" + recs]
        if mode == 0x23 and len(req) == 7 and req[1] == 0x14:  # ReadMemoryByAddress (4+1)
            addr = int.from_bytes(req[2:6], "big")
            n = req[6]
            off = addr - self.mem_start
            if 0 <= off and off + n <= len(self.mem):
                return [b"\x63" + self.mem[off : off + n]]
            return [b"\x7f\x23\x31"]  # außerhalb des freigegebenen Bereichs
        return [bytes([0x7F, mode, 0x11])]

    def _freeze_bytes(self, pid: int) -> bytes | None:
        if not self.stored:
            return None
        head = bytes([0x42, pid, 0x00])
        if pid == 0x02:
            return head + bytes(self.stored[0])
        f = self.freeze
        enc = {
            0x04: lambda v: bytes([int(v * 255 / 100)]),
            0x05: lambda v: bytes([int(v + 40)]),
            0x0C: lambda v: int(v * 4).to_bytes(2, "big"),
            0x0D: lambda v: bytes([int(v)]),
            0x11: lambda v: bytes([int(v * 255 / 100)]),
            0x42: lambda v: int(v * 1000).to_bytes(2, "big"),
        }
        return head + enc[pid](f[pid]) if pid in f else None

    # --- Fehler einbauen (nur Simulator) -------------------------------------------
    def inject_fault(self, b1: int, b2: int) -> None:
        if (b1, b2) not in self.stored:
            self.stored.append((b1, b2))

    def _abs(self, req: bytes) -> list[bytes]:
        sid = req[0]
        if sid == 0x3E:
            return [b"\x7e\x00"]
        if sid == 0x22:
            dids = {0xF187: b"SIM-ABS-0710", 0xF18A: b"SIMBRAKE", 0xF195: b"9.1.2"}
            did = int.from_bytes(req[1:3], "big")
            return [b"\x62" + req[1:3] + dids[did]] if did in dids else [b"\x7f\x22\x31"]
        if sid == 0x19 and req[1:2] == b"\x02":
            return [b"\x59\x02\xff" + b"".join(bytes(d) for d in self.abs_dtcs)]
        if sid == 0x23:
            return [b"\x7f\x23\x33"]  # Speicher nur nach Freischaltung (NRC 33)
        if sid < 0x10:
            return []  # ABS spricht kein OBD
        return [bytes([0x7F, sid, 0x11])]

    def _dash(self, req: bytes) -> list[bytes]:
        sid = req[0]
        if sid == 0x3E:
            return [b"\x7e\x00"]
        if sid == 0x22 and req[1:3] == b"\xf1\x87":
            return [b"\x62\xf1\x87DASH-TFT-5"]
        if sid < 0x10:
            return []
        return [bytes([0x7F, sid, 0x11 if sid != 0x22 else 0x31])]

    def _route(self, req: bytes) -> list[tuple[int, bytes]]:
        ecus = {ENGINE: self._engine, ABS: self._abs, DASH: self._dash}
        if not self.is_can or self.header == 0x7DF:
            return [(0x7E8, m) for m in self._engine(req)] if req[0] < 0x10 or not self.is_can else []
        handler = ecus.get(self.header)
        return [(self.header + 8, m) for m in handler(req)] if handler else []

    def _accept(self, rx: int) -> bool:
        if self.cra is not None:
            return rx == self.cra
        if self.cm is not None and self.cf is not None:
            return (rx & self.cm) == (self.cf & self.cm)
        return True

    # --- Antwortformatierung ---------------------------------------------------------
    def _hex(self, data: bytes) -> str:
        return (" " if self.spaces else "").join(f"{b:02X}" for b in data)

    def _format(self, rx: int, data: bytes) -> list[str]:
        if not self.is_can:
            return [self._hex(data)]
        if self.headers:  # wie ELM327 mit ATH1: ID + PCI-Byte, auf 8 Bytes aufgefüllt
            sep = " " if self.spaces else ""
            cid = f"{rx:03X}{sep}"
            if len(data) <= 7:
                return [cid + self._hex((bytes([len(data)]) + data).ljust(8, b"\xaa"))]
            out = [cid + self._hex(bytes([0x10 | (len(data) >> 8), len(data) & 0xFF]) + data[:6])]
            rest, seq = data[6:], 1
            while rest:
                out.append(cid + self._hex((bytes([0x20 | (seq % 16)]) + rest[:7]).ljust(8, b"\xaa")))
                rest, seq = rest[7:], seq + 1
            return out
        if len(data) <= 7:
            return [self._hex(data)]
        out = [f"{len(data):03X}", "0:" + self._hex(data[:6])]
        rest, seq = data[6:], 1
        while rest:
            out.append(f"{seq % 16:X}:" + self._hex(rest[:7]))
            rest, seq = rest[7:], seq + 1
        return out

    def _at(self, at: str) -> str:
        if at == "Z":
            self._reset_adapter()
            return "ELM327 v1.5 (Simulator)"
        if at in ("E0", "E1"):
            self.echo = at == "E1"
        elif at in ("S0", "S1"):
            self.spaces = at == "S1"
        elif at in ("H0", "H1"):
            self.headers = at == "H1"
        elif at == "DPN":
            return "A" + self.protocol
        elif at == "RV":
            base = 11.9 if self.weak_battery else 12.6
            return f"{base + 0.1 * math.sin(self._state()['t']):.1f}V"
        elif at == "I":
            return "ELM327 v1.5 (Simulator)"
        elif at.startswith("SH"):
            self.header = int(at[2:], 16)
        elif at.startswith("CRA"):
            self.cra = int(at[3:], 16) if at[3:] else None
        elif at.startswith("CM"):
            self.cm = int(at[2:], 16)
        elif at.startswith("CF"):
            self.cf = int(at[2:], 16)
        elif at == "AR":
            self.cra = self.cm = self.cf = None
        return "OK"

    def _answer(self, cmd: str) -> str:
        c = cmd.upper().replace(" ", "")
        if c.startswith("AT"):
            return self._at(c[2:])
        if not c or not all(ch in "0123456789ABCDEF" for ch in c) or len(c) % 2:
            return "?"
        replies = [(rx, m) for rx, m in self._route(bytes.fromhex(c)) if self._accept(rx)]
        if not replies:
            return "NO DATA"
        return "\r".join(line for rx, m in replies for line in self._format(rx, m))

    def query(self, cmd: str, timeout: float | None = None) -> str:
        time.sleep(0.002)  # etwas Buslatenz
        echo = cmd + "\r" if self.echo else ""
        prefix = "SEARCHING...\r" if cmd == "0100" else ""
        return f"{echo}{prefix}{self._answer(cmd)}\r\r"

    # --- Mithören ------------------------------------------------------------------------
    def monitor(self, cmd: str, seconds: float) -> str:
        """Erzeugt den Busverkehr, den ein echtes Motorrad in ``seconds`` senden würde."""
        time.sleep(min(seconds, 1.0))
        start = time.monotonic() - self.t0
        sep = " " if self.spaces else ""
        lines = []
        for i in range(int(seconds * 100)):  # 10-ms-Raster
            st = self._state(start + i * 0.01)
            rpm = int(st["rpm"])
            frames = [(0x0A0, bytes([rpm >> 8, rpm & 0xFF, int(st["throttle"] * 2.55), int(st["coolant"] + 40), 0, 0, 0, i & 0xFF]))]
            if i % 2 == 0:
                wheel = int(st["speed"] * 10)
                frames.append((0x1A0, bytes([wheel >> 8, wheel & 0xFF, wheel >> 8, wheel & 0xFF, 0, 0, 0, 0])))
            if i % 10 == 0:
                gear = 0 if st["speed"] < 1 else min(6, 1 + int(st["speed"] / 20))
                frames.append((0x2B0, bytes([gear, 0x01 if gear == 0 else 0x00, 0, 0, 0, 0, 0, 0])))
            if i % 100 == 0:
                frames.append((0x3C0, (12345).to_bytes(4, "big") + bytes(4)))
            for cid, data in frames:
                lines.append(f"{cid:03X}{sep}{self._hex(data)}" if self.headers else self._hex(data))
        return "\r".join(lines) + "\r"

    def close(self) -> None:
        pass
