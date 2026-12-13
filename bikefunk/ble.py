"""Bluetooth-Low-Energy-Verbindung (BLE) zum ELM327-Adapter.

Viele günstige „Bluetooth 4.0"-OBD-Stecker sind BLE-Geräte. macOS stellt sie
*nicht* als seriellen Port bereit, deshalb spricht BikeFunk sie direkt über
GATT an. Funktioniert auf Mac, Windows und Linux (über ``bleak``).

Nach außen bietet ``BleTransport`` dieselbe Schnittstelle wie die anderen
Verbindungen: ``query(cmd)``, ``monitor(cmd, seconds)`` und ``close()``.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Callable

from .transport import _monitor, _read_until_prompt

# Bekannte ELM327-BLE-Charakteristiken (16-Bit-Kurz-UUID), nach Vorliebe sortiert.
# FFF0-Familie: Vgate, Viecar, Konnwei …  ·  FFE0: HM-10  ·  2AF0/2AF1: diverse.
_NOTIFY_PREF = ("fff1", "ffe1", "2af0", "fff2", "ffe0")
_WRITE_PREF = ("fff2", "ffe1", "2af1", "fff1", "ffe0")


def _u16(uuid: str) -> str:
    """16-Bit-Anteil einer 128-Bit-Bluetooth-UUID (z. B. '0000fff1-…' -> 'fff1')."""
    return uuid.lower()[4:8]


def select_characteristics(characteristics):
    """Wählt aus den GATT-Charakteristiken eine zum Lesen (notify) und eine zum
    Schreiben aus. ``characteristics`` ist eine Liste von Objekten mit ``.uuid``
    und ``.properties`` (wie bei ``bleak``). Gibt ``(notify, write)`` zurück
    (jeweils ``None``, wenn nichts Passendes vorhanden ist)."""
    notifies = [c for c in characteristics
                if "notify" in c.properties or "indicate" in c.properties]
    writes = [c for c in characteristics
              if "write" in c.properties or "write-without-response" in c.properties]

    def pick(chars, pref):
        for want in pref:
            for c in chars:
                if _u16(c.uuid) == want:
                    return c
        return chars[0] if chars else None

    return pick(notifies, _NOTIFY_PREF), pick(writes, _WRITE_PREF)


class _BleLoop:
    """Ein asyncio-Event-Loop in einem Hintergrund-Thread. bleak ist asynchron;
    BikeFunk ruft synchron. Dieser Loop überbrückt beide Welten."""

    _instance: "_BleLoop | None" = None

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, name="ble-loop", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def run(self, coro, timeout: float | None = None):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return fut.result(timeout)

    @classmethod
    def get(cls) -> "_BleLoop":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance


def scan_ble(timeout: float = 6.0) -> list[tuple[str, str]]:
    """Sucht BLE-Geräte in der Umgebung. Gibt ``(adresse, name)`` zurück,
    benannte Geräte zuerst. Die Adresse ist auf macOS eine System-UUID,
    sonst eine MAC-Adresse – beides versteht ``bleak``."""
    from bleak import BleakScanner

    loop = _BleLoop.get()

    async def _scan():
        devices = await BleakScanner.discover(timeout=timeout)
        out = []
        for d in devices:
            out.append((d.address, d.name or ""))
        return out

    found = loop.run(_scan(), timeout=timeout + 15)
    # Benannte Geräte zuerst; namenlose ans Ende mit ihrer Adresse als Anzeige.
    found.sort(key=lambda t: (t[1] == "", t[1].lower()))
    return [(addr, name or addr) for addr, name in found]


class BleTransport:
    """BLE-ELM327. Baut die Verbindung im Konstruktor auf."""

    def __init__(self, address: str, timeout: float = 5.0, connect_timeout: float = 25.0):
        from bleak import BleakClient

        self.timeout = timeout
        self._loop = _BleLoop.get()
        self._init_buffers()
        self._client = BleakClient(address, timeout=connect_timeout)
        self._write_bytes: Callable[[bytes], None] = self._ble_write
        self._loop.run(self._connect(), timeout=connect_timeout + 15)

    def _init_buffers(self) -> None:
        self._buf = bytearray()
        self._lock = threading.Lock()

    # --- BLE-Aufbau ------------------------------------------------------------
    async def _connect(self) -> None:
        await self._client.connect()
        chars = [c for svc in self._client.services for c in svc.characteristics]
        self._notify, self._write = select_characteristics(chars)
        if self._notify is None or self._write is None:
            await self._client.disconnect()
            raise RuntimeError(
                "Dieses Bluetooth-Gerät sieht nicht wie ein ELM327-Adapter aus "
                "(kein passender GATT-Dienst gefunden)."
            )
        self._write_no_response = "write-without-response" in self._write.properties
        await self._client.start_notify(self._notify, self._on_notify)

    def _on_notify(self, _sender, data: bytearray) -> None:
        self._feed(bytes(data))

    # --- Puffer ----------------------------------------------------------------
    def _feed(self, data: bytes) -> None:
        """Eingehende Benachrichtigungs-Bytes anhängen (auch für Tests)."""
        with self._lock:
            self._buf += data

    def _read_chunk(self) -> bytes:
        deadline = time.monotonic() + 0.05
        while time.monotonic() < deadline:
            with self._lock:
                if self._buf:
                    data = bytes(self._buf)
                    self._buf.clear()
                    return data
            time.sleep(0.005)
        return b""

    def _drain(self) -> None:
        with self._lock:
            self._buf.clear()

    # --- Schreiben -------------------------------------------------------------
    def _ble_write(self, data: bytes) -> None:
        self._loop.run(self._awrite(data), timeout=self.timeout + 10)

    async def _awrite(self, data: bytes) -> None:
        size = 20  # kleine BLE-MTU: in Häppchen senden
        for i in range(0, len(data), size):
            await self._client.write_gatt_char(
                self._write, data[i:i + size], response=not self._write_no_response
            )

    # --- Schnittstelle ---------------------------------------------------------
    def query(self, cmd: str, timeout: float | None = None) -> str:
        self._drain()
        self._write_bytes((cmd + "\r").encode("ascii"))
        return _read_until_prompt(self._read_chunk, timeout or self.timeout)

    def monitor(self, cmd: str, seconds: float) -> str:
        self._drain()
        return _monitor(self._write_bytes, self._read_chunk, cmd, seconds)

    def close(self) -> None:
        try:
            self._loop.run(self._client.disconnect(), timeout=10)
        except Exception:
            pass
