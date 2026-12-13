"""Simulierter ELM327 an einem Euro-5-Motorrad (CAN) – zum Testen ohne Hardware.

Er verhält sich wie ein echter Adapter: gleiche Befehle, gleiches Antwortformat
(inkl. CAN-Mehrfachrahmen für die FIN), mit gespeicherten Fehlern, die sich
löschen lassen.
"""

from __future__ import annotations

import math
import time

VIN = "SIMVOGE5250000001"  # erfundene Demo-FIN, kein echtes Fahrzeug


class SimulatorTransport:
    def __init__(self, protocol: str = "6", start: float | None = None):
        self.protocol = protocol  # "6" = CAN 11 bit 500k, "5" = K-Line KWP Fast-Init
        self.t0 = start if start is not None else time.monotonic()
        self.stored = [(0x01, 0x30), (0x05, 0x62)]  # P0130, P0562
        self.pending = [(0x01, 0x71)]  # P0171
        self.echo = True
        self.headers = False
        self.spaces = True

    @property
    def is_can(self) -> bool:
        return self.protocol in "6789"

    # --- Fahrzustand -------------------------------------------------------
    def _state(self) -> dict[str, float]:
        t = time.monotonic() - self.t0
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
            0x01: bytes([mil | len(self.stored), 0x07, 0x65, 0x00]),
            0x04: bytes([int(s["load"] * 255 / 100)]),
            0x05: bytes([int(s["coolant"] + 40)]),
            0x0B: bytes([int(35 + s["throttle"] * 0.9)]),
            0x0C: bytes([rpm >> 8, rpm & 0xFF]),
            0x0D: bytes([int(s["speed"])]),
            0x0E: bytes([int((12 + s["throttle"] / 5 + 64) * 2)]),
            0x0F: bytes([int(28 + 40)]),
            0x11: bytes([int(s["throttle"] * 255 / 100)]),
            0x1F: int(s["t"]).to_bytes(2, "big"),
            0x21: (0 if not self.stored else 37).to_bytes(2, "big"),
            0x2F: bytes([int(63 * 255 / 100)]),
            0x33: bytes([98]),
            0x42: int(13800 + 150 * math.sin(s["t"])).to_bytes(2, "big"),
            0x46: bytes([21 + 40]),
        }
        if pid in (0x00, 0x20, 0x40):
            supported = set(table) | {0x20, 0x40}
            mask = 0
            for p in supported:
                if pid < p <= pid + 32:
                    mask |= 1 << (31 - (p - pid - 1))
            if mask == 0:
                return None
            return mask.to_bytes(4, "big")
        return table.get(pid)

    # --- Antwortformatierung ------------------------------------------------
    def _hex(self, data: bytes) -> str:
        return (" " if self.spaces else "").join(f"{b:02X}" for b in data)

    def _frames(self, data: bytes) -> str:
        """Formatiert eine Antwort wie ein ELM327 mit ATH0 (CAN-ISO-TP oder K-Line)."""
        if len(data) <= 7 or not self.is_can:
            return self._hex(data)
        out = [f"{len(data):03X}"]
        out.append("0:" + self._hex(data[:6]))
        rest, seq = data[6:], 1
        while rest:
            out.append(f"{seq % 16:X}:" + self._hex(rest[:7]))
            rest, seq = rest[7:], seq + 1
        return "\r".join(out)

    def _dtc_response(self, mode: int, codes: list[tuple[int, int]]) -> str:
        flat = bytes(b for c in codes for b in c)
        if self.is_can:
            return self._frames(bytes([mode + 0x40, len(codes)]) + flat)
        # K-Line: immer 3 Codes pro Nachricht, mit 0000 aufgefüllt
        if not codes:
            return self._hex(bytes([mode + 0x40, 0, 0, 0, 0, 0, 0]))
        lines = []
        for i in range(0, len(codes), 3):
            chunk = bytes(b for c in codes[i : i + 3] for b in c)
            lines.append(self._hex(bytes([mode + 0x40]) + chunk.ljust(6, b"\x00")))
        return "\r".join(lines)

    def _answer(self, cmd: str) -> str:
        c = cmd.upper().replace(" ", "")
        if c.startswith("AT"):
            at = c[2:]
            if at == "Z":
                self.echo, self.spaces, self.headers = True, True, False
                return "ELM327 v1.5 (Simulator)"
            if at in ("E0", "E1"):
                self.echo = at == "E1"
                return "OK"
            if at in ("S0", "S1"):
                self.spaces = at == "S1"
                return "OK"
            if at in ("H0", "H1"):
                self.headers = at == "H1"
                return "OK"
            if at == "DPN":
                return "A" + self.protocol
            if at == "RV":
                return f"{12.6 + 0.1 * math.sin(self._state()['t']):.1f}V"
            if at == "I":
                return "ELM327 v1.5 (Simulator)"
            return "OK"

        if not all(ch in "0123456789ABCDEF" for ch in c) or len(c) % 2:
            return "?"
        mode = int(c[:2], 16)
        if mode == 0x01 and len(c) == 4:
            pid = int(c[2:], 16)
            data = self._pid_bytes(pid)
            return "NO DATA" if data is None else self._hex(bytes([0x41, pid]) + data)
        if mode == 0x03:
            return self._dtc_response(0x03, self.stored)
        if mode == 0x07:
            return self._dtc_response(0x07, self.pending)
        if mode == 0x04:
            self.stored, self.pending = [], []
            return "44"
        if mode == 0x09 and c[2:] == "02":
            if self.is_can:
                return self._frames(bytes([0x49, 0x02, 0x01]) + VIN.encode())
            raw = b"\x00\x00\x00" + VIN.encode()  # 20 Bytes, 5 Nachrichten à 4
            return "\r".join(
                self._hex(bytes([0x49, 0x02, i + 1]) + raw[i * 4 : i * 4 + 4]) for i in range(5)
            )
        return "NO DATA"

    def query(self, cmd: str, timeout: float | None = None) -> str:
        time.sleep(0.01)  # etwas Buslatenz
        echo = cmd + "\r" if self.echo else ""
        prefix = "SEARCHING...\r" if cmd == "0100" else ""
        return f"{echo}{prefix}{self._answer(cmd)}\r\r"

    def close(self) -> None:
        pass
