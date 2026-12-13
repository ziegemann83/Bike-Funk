"""ELM327-Befehlsschicht: Initialisierung, Antwortbereinigung, Fehlererkennung."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .transport import Transport


class ELMError(Exception):
    """Der Adapter hat einen Fehler gemeldet."""


class NoData(ELMError):
    """Das Steuergerät hat auf die Anfrage nicht geantwortet (z. B. PID nicht unterstützt)."""


ERRORS = {
    "UNABLE TO CONNECT": "Keine Verbindung zum Steuergerät – Zündung an? Stecker richtig?",
    "CAN ERROR": "CAN-Fehler – Verkabelung oder falsches Protokoll",
    "BUS ERROR": "Busfehler – Verkabelung prüfen",
    "BUS INIT: ...ERROR": "K-Line-Initialisierung fehlgeschlagen",
    "BUSINIT: ...ERROR": "K-Line-Initialisierung fehlgeschlagen",
    "FB ERROR": "Rückmeldefehler auf der Leitung",
    "DATA ERROR": "Fehlerhafte Daten empfangen",
    "BUFFER FULL": "Adapterpuffer voll",
    "STOPPED": "Anfrage abgebrochen",
    "ACT ALERT": "Adapter meldet Inaktivität",
    "LV RESET": "Unterspannung – Adapter wurde zurückgesetzt",
    "?": "Befehl vom Adapter nicht verstanden",
}

PROTOCOLS = {
    "1": "SAE J1850 PWM",
    "2": "SAE J1850 VPW",
    "3": "ISO 9141-2 (K-Line)",
    "4": "ISO 14230-4 KWP (K-Line, 5-Baud-Init)",
    "5": "ISO 14230-4 KWP (K-Line, Fast-Init)",
    "6": "ISO 15765-4 CAN (11 bit, 500 kbit/s)",
    "7": "ISO 15765-4 CAN (29 bit, 500 kbit/s)",
    "8": "ISO 15765-4 CAN (11 bit, 250 kbit/s)",
    "9": "ISO 15765-4 CAN (29 bit, 250 kbit/s)",
    "A": "SAE J1939 CAN",
}

_NOISE = re.compile(r"^(SEARCHING\.\.\.|BUS INIT: \.\.\.OK|BUSINIT: \.\.\.OK|BUS INIT: \.\.\.|OK)$")


@dataclass
class AdapterInfo:
    version: str
    protocol_id: str
    protocol_name: str

    @property
    def is_can(self) -> bool:
        return self.protocol_id in {"6", "7", "8", "9", "A"}


class ELM327:
    def __init__(self, transport: Transport, log: Callable[[str], None] | None = None):
        self.transport = transport
        self.log = log or (lambda _msg: None)
        self.info: AdapterInfo | None = None

    def command(self, cmd: str, timeout: float | None = None) -> list[str]:
        """Sendet einen Befehl und liefert die bereinigten Antwortzeilen."""
        self.log(f"→ {cmd}")
        raw = self.transport.query(cmd, timeout)
        lines = []
        for line in re.split(r"[\r\n]+", raw):
            line = line.strip()
            if not line or line == cmd or _NOISE.match(line):
                continue
            lines.append(line)
        self.log("← " + (" | ".join(lines) if lines else "(leer)"))

        for line in lines:
            if line == "NO DATA":
                raise NoData(cmd)
            if line in ERRORS:
                raise ELMError(f"{ERRORS[line]} (Antwort: {line})")
        return lines

    def initialize(self) -> AdapterInfo:
        """Setzt den Adapter zurück, sucht das Protokoll automatisch und meldet es."""
        version = " ".join(self.command("ATZ", timeout=8)) or "ELM327"
        for setup in ("ATE0", "ATL0", "ATS0", "ATH0", "ATAT1", "ATSP0"):
            self.command(setup)
        # Erste OBD-Anfrage löst die automatische Protokollsuche aus (kann dauern).
        self.command("0100", timeout=20)
        proto = self.command("ATDPN")[0].lstrip("A")
        self.info = AdapterInfo(version, proto, PROTOCOLS.get(proto, f"Protokoll {proto}"))
        return self.info

    def monitor(self, seconds: float) -> list[str]:
        """Hört passiv auf dem Bus mit (ATMA). Sendet keine Nachrichten an Steuergeräte."""
        self.log(f"→ ATMA ({seconds:.0f} s mithören)")
        raw = self.transport.monitor("ATMA", seconds)
        lines = [ln.strip() for ln in re.split(r"[\r\n]+", raw)]
        lines = [ln for ln in lines if ln and ln not in ("ATMA", "STOPPED", "BUFFER FULL")]
        self.log(f"← {len(lines)} Rahmen empfangen")
        return lines

    def battery_voltage(self) -> str:
        """Spannung am Diagnosestecker, gemessen vom Adapter (z. B. '12.6V')."""
        return self.command("ATRV")[0]

    def close(self) -> None:
        try:
            self.transport.close()
        except Exception:
            pass
