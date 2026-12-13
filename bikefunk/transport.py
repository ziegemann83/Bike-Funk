"""Verbindungen zum ELM327-Adapter: seriell (USB/Bluetooth) und WLAN (TCP).

Jede Verbindung bietet ``query(cmd)``: Befehl senden, Antwort bis zum
ELM-Prompt ``>`` lesen und als Text zurückgeben.
"""

from __future__ import annotations

import socket
import time
from typing import Protocol


class Transport(Protocol):
    def query(self, cmd: str, timeout: float | None = None) -> str: ...
    def monitor(self, cmd: str, seconds: float) -> str: ...
    def close(self) -> None: ...


class TransportTimeout(TimeoutError):
    pass


def _read_until_prompt(read_chunk, timeout: float) -> str:
    buf = bytearray()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        chunk = read_chunk()
        if chunk:
            buf += chunk
            if b">" in buf:
                return buf.split(b">")[0].decode("ascii", errors="replace")
    raise TransportTimeout(f"Keine Antwort vom Adapter innerhalb von {timeout:.0f} s")


def _monitor(write, read_chunk, cmd: str, seconds: float) -> str:
    """Startet einen Dauerbefehl (z. B. ATMA), sammelt ``seconds`` lang und stoppt ihn."""
    buf = bytearray()
    write((cmd + "\r").encode("ascii"))
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        buf += read_chunk() or b""
    write(b"\r")  # jedes Zeichen beendet den Monitor
    rest = _read_until_prompt(read_chunk, 3.0)
    return (buf.decode("ascii", errors="replace") + rest).replace(">", "")


class SerialTransport:
    """USB-ELM327 oder Bluetooth-ELM327 (klassisch, erscheint als serieller Port)."""

    def __init__(self, port: str, baudrate: int = 38400, timeout: float = 5.0):
        import serial  # pyserial

        self.timeout = timeout
        self._ser = serial.Serial(port, baudrate, timeout=0.05)

    def query(self, cmd: str, timeout: float | None = None) -> str:
        self._ser.reset_input_buffer()
        self._ser.write((cmd + "\r").encode("ascii"))
        return _read_until_prompt(
            lambda: self._ser.read(self._ser.in_waiting or 1), timeout or self.timeout
        )

    def monitor(self, cmd: str, seconds: float) -> str:
        self._ser.reset_input_buffer()
        return _monitor(self._ser.write, lambda: self._ser.read(self._ser.in_waiting or 1), cmd, seconds)

    def close(self) -> None:
        self._ser.close()


class TcpTransport:
    """WLAN-ELM327 (meist 192.168.0.10:35000)."""

    def __init__(self, host: str = "192.168.0.10", port: int = 35000, timeout: float = 5.0):
        self.timeout = timeout
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(0.05)

    def _read(self) -> bytes:
        try:
            return self._sock.recv(1024)
        except socket.timeout:
            return b""

    def query(self, cmd: str, timeout: float | None = None) -> str:
        self._sock.sendall((cmd + "\r").encode("ascii"))
        return _read_until_prompt(self._read, timeout or self.timeout)

    def monitor(self, cmd: str, seconds: float) -> str:
        return _monitor(self._sock.sendall, self._read, cmd, seconds)

    def close(self) -> None:
        self._sock.close()


def list_serial_ports() -> list[tuple[str, str]]:
    """Gibt (Gerät, Beschreibung) aller seriellen Ports zurück – auf Mac, Windows und Linux."""
    from serial.tools import list_ports

    ports = []
    for p in sorted(list_ports.comports(), key=lambda p: p.device):
        # macOS listet jedes Gerät doppelt (tty.* und cu.*); cu.* ist der richtige.
        if p.device.startswith("/dev/tty.") and not p.device.startswith("/dev/ttyUSB"):
            continue
        ports.append((p.device, p.description or ""))
    return ports
