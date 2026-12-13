"""Testmodus: unbekannte Steuergeräte erkunden – ausschließlich lesend.

Jede Anfrage an ein Steuergerät läuft durch ``check_safe``. Dienste, die etwas
schreiben, löschen, zurücksetzen, freischalten oder flashen, werden dort
abgelehnt, bevor sie den Adapter erreichen. Es gibt keinen Weg daran vorbei:
``Explorer`` sendet Diagnoseanfragen nur über ``_request``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from .dtc import decode_dtc, describe
from .elm327 import ELM327, ELMError, NoData


class UnsafeRequest(ValueError):
    pass


# --- Sicherheitssperre --------------------------------------------------------------

BLOCKED = {
    0x04: "OBD-Fehlerspeicher löschen",
    0x08: "OBD-Aktortest",
    0x10: "Diagnosesitzung wechseln",
    0x11: "Steuergerät zurücksetzen",
    0x14: "Fehlerspeicher löschen",
    0x23: "Speicher lesen per Adresse",
    0x27: "Sicherheitszugriff (Freischaltung)",
    0x28: "Kommunikation abschalten",
    0x2E: "Daten schreiben",
    0x2F: "Ein-/Ausgänge ansteuern (Aktortest)",
    0x30: "Ein-/Ausgänge ansteuern (KWP)",
    0x31: "Routine starten",
    0x34: "Flashen: Download",
    0x35: "Flashen: Upload",
    0x36: "Flashen: Datenübertragung",
    0x37: "Flashen: Ende",
    0x3B: "Daten schreiben (KWP)",
    0x3D: "Speicher schreiben",
    0x85: "Fehlerspeicherung abschalten",
}

UDS_19 = b"\x19\x02\xff"
KWP_18 = b"\x18\x00\xff\x00"

_OBD_READ = {0x01, 0x02, 0x03, 0x06, 0x07, 0x09, 0x0A}
_UDS_19_READ = {0x01, 0x02, 0x03, 0x04, 0x06, 0x0A}


def check_safe(req: bytes) -> None:
    """Lässt nur lesende Dienste durch, sonst ``UnsafeRequest``."""
    if not req:
        raise UnsafeRequest("Leere Anfrage")
    sid = req[0]
    ok = (
        sid in _OBD_READ
        or (sid == 0x22 and len(req) >= 3 and len(req) % 2 == 1)  # ReadDataByIdentifier
        or (sid == 0x19 and len(req) >= 2 and req[1] in _UDS_19_READ)  # ReadDTCInformation
        or (sid == 0x3E and req[1:] in (b"\x00", b"\x80"))  # TesterPresent
        or sid in (0x1A, 0x21, 0x17)  # KWP: Ident lesen, Daten lesen, DTC-Status lesen
        or (sid == 0x18 and len(req) >= 2)  # KWP: DTC nach Status lesen
    )
    if not ok:
        reason = BLOCKED.get(sid, "nicht als lesend bekannt")
        raise UnsafeRequest(f"Dienst {sid:02X} ist im Testmodus gesperrt ({reason}).")


# --- Antworten verstehen ------------------------------------------------------------------

NRC = {
    0x10: "allgemein abgelehnt",
    0x11: "Dienst nicht unterstützt",
    0x12: "Unterfunktion nicht unterstützt",
    0x13: "falsche Länge",
    0x14: "Antwort zu lang",
    0x21: "beschäftigt, später wiederholen",
    0x22: "Bedingungen nicht erfüllt",
    0x24: "falsche Reihenfolge",
    0x31: "Wert außerhalb des Bereichs (DID unbekannt)",
    0x33: "Sicherheitszugriff nötig",
    0x7E: "in dieser Sitzung nicht unterstützt",
    0x7F: "Dienst in dieser Sitzung nicht unterstützt",
}

DIDS = {
    0xF186: "Aktive Diagnosesitzung",
    0xF187: "Ersatzteilnummer",
    0xF188: "Software-Nummer (Hersteller)",
    0xF189: "Software-Version (Hersteller)",
    0xF18A: "Zulieferer-Kennung",
    0xF18B: "Herstelldatum",
    0xF18C: "Seriennummer",
    0xF190: "Fahrgestellnummer (FIN)",
    0xF191: "Hardware-Nummer (Hersteller)",
    0xF192: "Hardware-Nummer (Zulieferer)",
    0xF193: "Hardware-Version (Zulieferer)",
    0xF194: "Software-Nummer (Zulieferer)",
    0xF195: "Software-Version (Zulieferer)",
    0xF197: "Systemname",
    0xF198: "Werkstatt-Code",
    0xF199: "Programmierdatum",
    0xF19E: "ODX-Datei",
}

KNOWN_ECUS = {
    0x7E0: "Motorsteuergerät (OBD-Standard)",
    0x7E1: "Getriebe / 2. Motorsteuergerät (OBD-Standard)",
}


def parse_can_lines(lines: list[str], id_len: int = 3) -> dict[int, list[bytes]]:
    """Wertet Antworten mit Kopfzeile (ATH1) aus und setzt ISO-TP-Mehrfachrahmen zusammen.

    Ergebnis: {CAN-ID: [Nachricht, …]}
    """
    out: dict[int, list[bytes]] = {}
    pending: dict[int, tuple[int, bytearray]] = {}
    for raw in lines:
        ln = raw.replace(" ", "").upper()
        if len(ln) <= id_len or not all(c in "0123456789ABCDEF" for c in ln) or (len(ln) - id_len) % 2:
            continue
        can_id = int(ln[:id_len], 16)
        data = bytes.fromhex(ln[id_len:])
        kind = data[0] >> 4
        if kind == 0:  # Einzelrahmen
            out.setdefault(can_id, []).append(data[1 : 1 + (data[0] & 0xF)])
        elif kind == 1 and len(data) >= 2:  # Erster Rahmen
            length = ((data[0] & 0xF) << 8) | data[1]
            pending[can_id] = (length, bytearray(data[2:]))
        elif kind == 2 and can_id in pending:  # Folgerahmen
            length, buf = pending[can_id]
            buf += data[1:]
            if len(buf) >= length:
                out.setdefault(can_id, []).append(bytes(buf[:length]))
                del pending[can_id]
    return out


def describe_response(req: bytes, resp: bytes) -> str:
    if resp[:1] == b"\x7f" and len(resp) >= 3:
        return f"abgelehnt: {NRC.get(resp[2], f'Code {resp[2]:02X}')}"
    if resp[:1] == bytes([req[0] + 0x40]):
        return "positiv"
    return "unerwartet"


def as_text(data: bytes) -> str:
    stripped = data.strip(b"\x00 \xff")
    if stripped and all(32 <= b < 127 for b in stripped):
        return f"„{stripped.decode()}“"
    return data.hex(" ").upper()


def decode_status(status: int) -> str:
    flags = []
    if status & 0x01:
        flags.append("aktuell fehlerhaft")
    if status & 0x04:
        flags.append("ausstehend")
    if status & 0x08:
        flags.append("bestätigt")
    if status & 0x80:
        flags.append("Warnlampe an")
    return ", ".join(flags) or f"Status {status:02X}"


# --- Ergebnisse ----------------------------------------------------------------------------

@dataclass
class Ecu:
    tx: int
    rx: int
    answer: str

    @property
    def label(self) -> str:
        name = KNOWN_ECUS.get(self.tx, "unbekanntes Steuergerät")
        return f"{self.tx:03X} → {self.rx:03X}  {name}"


@dataclass
class BusStat:
    can_id: int
    count: int = 0
    first: bytes = b""
    last: bytes = b""
    changing: set[int] = field(default_factory=set)


# --- Explorer ------------------------------------------------------------------------------

class Explorer:
    def __init__(self, elm: ELM327, out: Callable[[str], None] | None = None):
        self.elm = elm
        self.out = out or (lambda _s: None)
        self._prepared = False

    @property
    def id_len(self) -> int:
        return 8 if self.elm.info and self.elm.info.protocol_id in ("7", "9") else 3

    def _require_can11(self) -> None:
        if not (self.elm.info and self.elm.info.is_can):
            raise ELMError("Der Testmodus braucht ein CAN-Motorrad – erkannt wurde " +
                           (self.elm.info.protocol_name if self.elm.info else "nichts"))
        if self.id_len != 3:
            raise ELMError("29-bit-CAN wird im Testmodus noch nicht unterstützt.")

    def prepare(self) -> None:
        self._require_can11()
        for cmd in ("ATH1", "ATS0", "ATCAF1", "ATST32"):
            self.elm.command(cmd)
        self._prepared = True

    def restore(self) -> None:
        """Stellt den Adapter für die normale OBD-Diagnose wieder her."""
        for cmd in ("ATH0", "ATAR", "ATFCSM0", "ATSH7DF", "ATST32", "ATAT1"):
            try:
                self.elm.command(cmd)
            except ELMError:
                pass
        self._prepared = False

    def _target(self, tx: int, rx: int) -> None:
        self.elm.command(f"ATSH{tx:03X}")
        self.elm.command(f"ATCRA{rx:03X}")
        self.elm.command(f"ATFCSH{tx:03X}")
        self.elm.command("ATFCSD300000")
        self.elm.command("ATFCSM1")

    def _request(self, req: bytes, timeout: float = 2.0) -> dict[int, list[bytes]]:
        check_safe(req)  # die einzige Tür zum Steuergerät
        if not self._prepared:
            self.prepare()
        try:
            lines = self.elm.command(req.hex().upper(), timeout)
        except NoData:
            return {}
        msgs = parse_can_lines(lines, self.id_len)
        # "Antwort folgt" (7F xx 78) herausfiltern
        return {k: [m for m in v if not (m[:1] == b"\x7f" and m[2:3] == b"\x78")] for k, v in msgs.items()}

    # --- 1. Mithören ---------------------------------------------------------------------
    def monitor(self, seconds: float = 10.0) -> list[BusStat]:
        """Passiv mithören (ATMA) – sendet nichts auf den Bus."""
        self.prepare()
        self.out(f"Höre {seconds:.0f} s auf dem CAN-Bus mit (passiv, es wird nichts gesendet) …")
        lines = self.elm.monitor(seconds)
        stats: dict[int, BusStat] = {}
        n = self.id_len
        for ln in lines:
            ln = ln.replace(" ", "").upper()
            if len(ln) <= n or not all(c in "0123456789ABCDEF" for c in ln) or (len(ln) - n) % 2:
                continue
            cid, data = int(ln[:n], 16), bytes.fromhex(ln[n:])
            s = stats.setdefault(cid, BusStat(cid, first=data))
            s.count += 1
            if s.last:
                s.changing |= {i for i in range(min(len(data), len(s.last))) if data[i] != s.last[i]}
            s.last = data
        result = sorted(stats.values(), key=lambda s: s.can_id)
        if not result:
            self.out("Kein Verkehr empfangen. Zündung an? Manche Motorräder senden erst bei laufendem Motor.")
        else:
            self.out(f"{len(result)} CAN-IDs gesehen:")
            self.out("  ID    Anzahl   Hz     letzte Daten              sich ändernde Bytes")
            for s in result:
                changing = ",".join(str(i) for i in sorted(s.changing)) or "–"
                self.out(f"  {s.can_id:03X}  {s.count:7d}  {s.count / seconds:5.1f}   "
                         f"{s.last.hex(' ').upper():25}  {changing}")
        return result

    # --- 2. Steuergeräte suchen ------------------------------------------------------------
    def scan(self, start: int = 0x700, end: int = 0x7F7, progress: Callable[[int, int], None] | None = None) -> list[Ecu]:
        """Fragt jede Sendeadresse mit 'Tester Present' (3E 00) und OBD-0100 an."""
        self.prepare()
        self.elm.command("ATST19")  # ~100 ms warten je Adresse
        self.elm.command("ATCM700")  # alle Antworten 7xx durchlassen
        self.elm.command("ATCF700")
        found: dict[int, Ecu] = {}
        ids = [i for i in range(start, end + 1) if i != 0x7DF]
        self.out(f"Suche Steuergeräte auf {ids[0]:03X}–{ids[-1]:03X} ({len(ids)} Adressen) …")
        for n, tx in enumerate(ids):
            if progress:
                progress(n + 1, len(ids))
            self.elm.command(f"ATSH{tx:03X}")
            for req in (b"\x3e\x00", b"\x01\x00"):
                check_safe(req)
                try:
                    lines = self.elm.command(req.hex().upper(), 1.0)
                except NoData:
                    continue
                except ELMError:
                    continue
                for rx, msgs in parse_can_lines(lines).items():
                    if rx == tx or tx in found:
                        continue
                    found[tx] = Ecu(tx, rx, f"{req.hex(' ').upper()} → {describe_response(req, msgs[0])}")
                if tx in found:
                    break
        self.elm.command("ATST32")
        self.elm.command("ATAR")
        ecus = list(found.values())
        self.out(f"{len(ecus)} Steuergerät(e) gefunden:" if ecus else "Kein Steuergerät hat geantwortet.")
        for e in ecus:
            self.out(f"  {e.label}   ({e.answer})")
        return ecus

    # --- 3. Identifikation -----------------------------------------------------------------
    def identify(self, ecu: Ecu) -> dict[int, str]:
        self.prepare()
        self._target(ecu.tx, ecu.rx)
        self.out(f"Identifikation von {ecu.label}:")
        result: dict[int, str] = {}
        unsupported = False
        for did, name in DIDS.items():
            req = bytes([0x22, did >> 8, did & 0xFF])
            msgs = self._request(req).get(ecu.rx, [])
            if not msgs:
                continue
            m = msgs[0]
            if m[:1] == b"\x62" and m[1:3] == req[1:3]:
                result[did] = as_text(m[3:])
                self.out(f"  {did:04X}  {name:32} {result[did]}")
            elif m[:1] == b"\x7f" and m[2] in (0x11, 0x7F):
                unsupported = True
                break
        if unsupported or not result:
            self.out("  UDS 22 nicht unterstützt – versuche KWP2000 (1A) …")
            for lid in range(0x80, 0xA0):
                req = bytes([0x1A, lid])
                msgs = self._request(req).get(ecu.rx, [])
                if msgs and msgs[0][:2] == bytes([0x5A, lid]):
                    result[0x1A00 | lid] = as_text(msgs[0][2:])
                    self.out(f"  1A {lid:02X}  {result[0x1A00 | lid]}")
        if not result:
            self.out("  Keine Identifikationsdaten erhalten.")
        return result

    # --- 4. Fehlerspeicher (UDS/KWP) --------------------------------------------------------
    def read_dtcs(self, ecu: Ecu) -> list[tuple[str, str, str]]:
        self.prepare()
        self._target(ecu.tx, ecu.rx)
        self.out(f"Fehlerspeicher von {ecu.label}:")
        found: list[tuple[str, str, str]] = []
        msgs = self._request(UDS_19, 3.0).get(ecu.rx, [])
        if msgs and msgs[0][:2] == b"\x59\x02":
            recs = msgs[0][3:]
            for i in range(0, len(recs) - 3, 4):
                code = decode_dtc(recs[i], recs[i + 1])
                found.append((f"{code}-{recs[i + 2]:02X}", decode_status(recs[i + 3]), describe(code)))
        else:
            if msgs:
                self.out(f"  UDS 19 02: {describe_response(UDS_19, msgs[0])} – versuche KWP2000 (18) …")
            msgs = self._request(KWP_18, 3.0).get(ecu.rx, [])
            if msgs and msgs[0][:1] == b"\x58":
                recs = msgs[0][2:]
                for i in range(0, len(recs) - 2, 3):
                    code = decode_dtc(recs[i], recs[i + 1])
                    found.append((code, decode_status(recs[i + 2]), describe(code)))
            elif msgs:
                self.out(f"  KWP 18: {describe_response(KWP_18, msgs[0])}")
        for code, status, desc in found:
            self.out(f"  {code:10} [{status}]  {desc}")
        if not found:
            self.out("  Keine Fehler gespeichert (oder Steuergerät liefert keine).")
        return found

    # --- 5. Eigene Anfrage ------------------------------------------------------------------
    def custom(self, ecu: Ecu, hex_request: str) -> list[bytes]:
        req = bytes.fromhex(hex_request.replace(" ", ""))
        check_safe(req)
        self.prepare()
        self._target(ecu.tx, ecu.rx)
        t = time.monotonic()
        msgs = self._request(req, 3.0).get(ecu.rx, [])
        dt = (time.monotonic() - t) * 1000
        self.out(f"{ecu.tx:03X} ← {req.hex(' ').upper()}")
        if not msgs:
            self.out(f"{ecu.rx:03X} → keine Antwort ({dt:.0f} ms)")
        for m in msgs:
            self.out(f"{ecu.rx:03X} → {m.hex(' ').upper()}   [{describe_response(req, m)}]  {as_text(m[1:]) if len(m) > 3 else ''}")
        return msgs
