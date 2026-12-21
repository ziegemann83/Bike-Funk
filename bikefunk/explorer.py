"""Testmodus: unbekannte Steuergeräte erkunden – ausschließlich lesend.

Jede Anfrage an ein Steuergerät läuft durch ``check_safe``. Dienste, die etwas
schreiben, löschen, zurücksetzen, freischalten oder flashen, werden dort
abgelehnt, bevor sie den Adapter erreichen. Es gibt keinen Weg daran vorbei:
``Explorer`` sendet Diagnoseanfragen nur über ``_request``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from .dtc import decode_dtc, describe, solution
from .capture import BusStat, Capture, analyze, parse_capture, reassemble, report
from .elm327 import ELM327, ELMError, NoData
from .uds import DIDS, NRC


class UnsafeRequest(ValueError):
    pass


# --- Sicherheitssperre --------------------------------------------------------------

BLOCKED = {
    0x04: "OBD-Fehlerspeicher löschen",
    0x08: "OBD-Aktortest",
    0x10: "Diagnosesitzung wechseln",
    0x11: "Steuergerät zurücksetzen",
    0x14: "Fehlerspeicher löschen",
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

# Lese-Varianten, um den Fehlerspeicher eines Nicht-OBD-Moduls (ABS, Cockpit …)
# aus der Reserve zu locken. Verschiedene Steuergeräte rücken ihre Fehler über
# ganz unterschiedliche Dienste heraus; wir probieren der Reihe nach durch.
# ALLE sind rein lesend und laufen zusätzlich durch ``check_safe``.
DTC_PROBES: list[tuple[str, bytes]] = [
    ("UDS 19 02 FF – Fehler nach Status (alle)", b"\x19\x02\xff"),
    ("UDS 19 02 AF – Fehler (aktiv/bestätigt/Warnlampe)", b"\x19\x02\xaf"),
    ("UDS 19 02 08 – bestätigte Fehler", b"\x19\x02\x08"),
    ("UDS 19 0A – alle unterstützten Fehler", b"\x19\x0a"),
    ("UDS 19 01 FF – Anzahl der Fehler", b"\x19\x01\xff"),
    ("UDS 19 03 – Snapshot-/Umweltdaten-Liste", b"\x19\x03"),
    ("KWP 18 00 FF 00 – Fehler nach Status (alle Gruppen)", b"\x18\x00\xff\x00"),
    ("KWP 18 02 FF 00 – Fehler nach Status", b"\x18\x02\xff\x00"),
    ("KWP 18 00 00 00 – alle Fehler", b"\x18\x00\x00\x00"),
    ("KWP 13 – Fehlercodes lesen (älteres Protokoll)", b"\x13"),
    ("KWP 17 FF 00 – Fehlerstatus lesen", b"\x17\xff\x00"),
]

_OBD_READ = {0x01, 0x02, 0x03, 0x06, 0x07, 0x09, 0x0A}
_UDS_19_READ = {0x01, 0x02, 0x03, 0x04, 0x06, 0x0A}


def _is_memory_read(req: bytes) -> bool:
    """UDS 23 ReadMemoryByAddress, aber nur eine wohlgeformte LESE-Anfrage.

    Format: 23 <ALFID> <Adresse …> <Länge …>. Das ALFID-Byte sagt im unteren
    Nibble, wie viele Adress-Bytes folgen, im oberen, wie viele Längen-Bytes.
    Der Dienst kann ausschließlich lesen; er schreibt nichts und schaltet nichts
    frei. Verlangt das Steuergerät eine Freischaltung, antwortet es mit NRC 33
    und wir hören auf.
    """
    if len(req) < 4 or req[0] != 0x23:
        return False
    n_addr, n_len = req[1] & 0x0F, req[1] >> 4
    return n_addr >= 1 and n_len >= 1 and len(req) == 2 + n_addr + n_len


def check_safe(req: bytes, allow_session: bool = False) -> None:
    """Lässt nur lesende Dienste durch, sonst ``UnsafeRequest``.

    ``allow_session`` erlaubt ZUSÄTZLICH genau zwei Sitzungsbefehle: ``10 03``
    (erweiterte Diagnosesitzung öffnen) und ``10 01`` (zurück zur Standardsitzung).
    Das ist die einzige Ausnahme, und sie muss vom Aufrufer bewusst gesetzt
    werden – alles andere (Schreiben, Löschen, Freischalten, Flashen, auch jede
    andere Sitzung wie 10 02) bleibt gesperrt. Gedacht nur für das ausdrückliche
    Opt-in „ABS-Fehler in erweiterter Sitzung lesen".
    """
    if not req:
        raise UnsafeRequest("Leere Anfrage")
    if allow_session and req in (b"\x10\x01", b"\x10\x03"):
        return
    sid = req[0]
    ok = (
        sid in _OBD_READ
        or (sid == 0x22 and len(req) >= 3 and len(req) % 2 == 1)  # ReadDataByIdentifier
        or (sid == 0x19 and len(req) >= 2 and req[1] in _UDS_19_READ)  # ReadDTCInformation
        or _is_memory_read(req)  # ReadMemoryByAddress (nur lesen)
        or (sid == 0x3E and req[1:] in (b"\x00", b"\x80"))  # TesterPresent
        or sid in (0x1A, 0x21, 0x17, 0x13)  # KWP: Ident/Daten/DTC-Status/DTC lesen
        or (sid == 0x18 and len(req) >= 2)  # KWP: DTC nach Status lesen
    )
    if not ok:
        reason = BLOCKED.get(sid, "nicht als lesend bekannt")
        raise UnsafeRequest(f"Dienst {sid:02X} ist im Testmodus gesperrt ({reason}).")


# --- Antworten verstehen ------------------------------------------------------------------

# Bekannte Diagnose-Adressen (Sende-ID → Bezeichnung).
# 0x7E0–0x7E7 sind die genormten physischen OBD-Adressen; die restlichen 7xx
# sind bei Motorrädern herstellerabhängig – die Bezeichnungen mit „häufig" sind
# verbreitete Konventionen, aber nicht garantiert. Die aktive Suche findet
# jedes Gerät, das antwortet; der Name ist nur eine Einordnungshilfe.
KNOWN_ECUS = {
    0x7E0: "Motorsteuergerät (OBD-Standard)",
    0x7E1: "Getriebe / 2. Motorsteuergerät (OBD-Standard)",
    0x7E2: "Steuergerät (OBD-Adresse 3)",
    0x7E3: "Steuergerät (OBD-Adresse 4)",
    0x7E4: "Steuergerät (OBD-Adresse 5)",
    0x7E5: "Steuergerät (OBD-Adresse 6)",
    0x7E6: "Steuergerät (OBD-Adresse 7)",
    0x7E7: "Steuergerät (OBD-Adresse 8)",
    0x700: "Steuergerät (häufig: Gateway/Diagnose)",
    0x710: "ABS-Steuergerät (häufige Adresse)",
    0x720: "Kombiinstrument / Cockpit (häufige Adresse)",
    0x730: "Wegfahrsperre / Immobilizer (häufige Adresse)",
    0x740: "Reifendruck (TPMS) / Zusatzmodul (häufige Adresse)",
    0x750: "IMU / Schräglagensensor (häufige Adresse)",
    0x760: "Quickshifter / Schaltassistent (häufige Adresse)",
}


def parse_can_lines(lines: list[str], id_len: int = 3) -> dict[int, list[bytes]]:
    """Wertet Antworten mit Kopfzeile (ATH1) aus und setzt ISO-TP-Mehrfachrahmen zusammen.

    Ergebnis: {CAN-ID: [Nachricht, …]}
    """
    pairs = []
    for raw in lines:
        ln = raw.replace(" ", "").upper()
        if len(ln) <= id_len or not all(c in "0123456789ABCDEF" for c in ln) or (len(ln) - id_len) % 2:
            continue
        pairs.append((int(ln[:id_len], 16), bytes.fromhex(ln[id_len:])))
    out: dict[int, list[bytes]] = {}
    for can_id, msg in reassemble(pairs):
        out.setdefault(can_id, []).append(msg)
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


def parse_dtc_response(req: bytes, resp: bytes) -> list[tuple[str, str, str]]:
    """Liest Fehlercodes aus einer positiven Antwort – egal welcher Dienst.

    Versteht UDS 19 (59 02 / 59 0A, je 4 Byte: 3 DTC + Status) und KWP 18/13
    (58 / 53, je 3 Byte: 2 DTC + Status). Alles andere ergibt eine leere Liste –
    der Aufrufer zeigt dann die Rohantwort.
    """
    out: list[tuple[str, str, str]] = []
    if not resp:
        return out
    sid = req[0]
    if resp[0] == 0x59 and req[1:2] == resp[1:2] and req[1] in (0x02, 0x0A):
        recs = resp[3:]  # 1 Byte Status-Maske überspringen
        for i in range(0, len(recs) - 3, 4):
            code = decode_dtc(recs[i], recs[i + 1])
            out.append((f"{code}-{recs[i + 2]:02X}", decode_status(recs[i + 3]), describe(code)))
    elif sid == 0x18 and resp[0] == 0x58:
        recs = resp[2:]  # 1 Byte Anzahl überspringen
        for i in range(0, len(recs) - 2, 3):
            code = decode_dtc(recs[i], recs[i + 1])
            out.append((code, decode_status(recs[i + 2]), describe(code)))
    elif sid == 0x13 and resp[0] == 0x53:
        recs = resp[2:]  # 1 Byte Anzahl überspringen
        for i in range(0, len(recs) - 2, 3):
            code = decode_dtc(recs[i], recs[i + 1])
            out.append((code, decode_status(recs[i + 2]), describe(code)))
    return out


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
class AutoScanEcu:
    ecu: Ecu
    ident: dict[int, str]
    dtcs: list[tuple[str, str, str]]


@dataclass
class AutoScan:
    ecus: list[AutoScanEcu]
    missing: list[tuple[int, str]]

    @property
    def total_faults(self) -> int:
        return sum(len(a.dtcs) for a in self.ecus)

    def to_text(self) -> str:
        """Bericht im Auto-Scan-Stil (angelehnt an K-Line Studio)."""
        lines = [
            f"Auto-Scan – {len(self.ecus)} Steuergerät(e) geantwortet, "
            f"{self.total_faults} Fehler gesamt",
            "",
        ]
        for a in self.ecus:
            lines.append(a.ecu.label)
            for did, val in a.ident.items():
                name = DIDS.get(did, f"{did:04X}")
                lines.append(f"   {name}: {val}")
            if a.dtcs:
                lines.append(f"   {len(a.dtcs)} Fehler:")
                for code, status, desc in a.dtcs:
                    lines.append(f"   - {code}  [{status}]  {desc}")
                    sol = solution(code)
                    if sol:
                        lines.append(f"     Lösungsvorschlag: {sol}")
            else:
                lines.append("   Keine Fehler gespeichert.")
            lines.append("")
        if self.missing:
            lines.append("Keine Antwort (nicht verbaut oder andere Adresse):")
            for tx, name in self.missing:
                lines.append(f"   {tx:03X}  {name}")
        return "\n".join(lines)


# --- Explorer ------------------------------------------------------------------------------

class Explorer:
    def __init__(self, elm: ELM327, out: Callable[[str], None] | None = None):
        self.elm = elm
        self.out = out or (lambda _s: None)
        self._prepared = False
        self.last_capture: Capture | None = None
        self.last_autoscan: AutoScan | None = None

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

    def _request(self, req: bytes, timeout: float = 2.0, allow_session: bool = False) -> dict[int, list[bytes]]:
        check_safe(req, allow_session)  # die einzige Tür zum Steuergerät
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
        cap = parse_capture("\n".join(lines), "Live-Mitschnitt")
        cap.duration = seconds
        self.last_capture = cap
        if not cap.frames:
            self.out("Kein Verkehr empfangen. Zündung an? Manche Motorräder senden erst bei laufendem Motor.")
            return []
        for line in report(cap)[1:]:
            self.out(line)
        return analyze(cap)

    # --- 2. Steuergeräte suchen ------------------------------------------------------------
    @staticmethod
    def _guess_request_id(rx: int, header: int) -> int:
        """Schätzt die Sende-ID eines Steuergeräts aus seiner Antwort-ID.

        Die Antwort-ID (rx) steht fest; die passende Sende-ID folgt meist einem
        festen Muster: genormtes OBD nutzt rx − 8 (7E8 ← 7E0), viele
        Hersteller-Module rx − 2 (712 ← 710). Passt keins, bleibt es bei der
        Adresse, die die Antwort ausgelöst hat.
        """
        if 0x7E8 <= rx <= 0x7EF:
            return rx - 8
        if (rx & 0xF) and ((rx - 2) & 0xF) == 0:
            return rx - 2
        return header

    def scan(self, start: int = 0x700, end: int = 0x7F7, progress: Callable[[int, int], None] | None = None) -> list[Ecu]:
        """Fragt jede Sendeadresse mit 'Tester Present' (3E 00) und OBD-0100 an."""
        self.prepare()
        self.elm.command("ATST19")  # ~100 ms warten je Adresse
        self.elm.command("ATCM700")  # alle Antworten 7xx durchlassen
        self.elm.command("ATCF700")
        # Schlüssel ist die ANTWORT-ID (rx): ein Antwortender ist genau ein Gerät.
        # Viele billige ELM327-Klone lassen das Motorsteuergerät auf JEDE Sendeadresse
        # antworten – würde man je Sendeadresse zählen, kämen hunderte Geister-Geräte
        # heraus. Über die Antwort-ID taucht jedes Steuergerät nur einmal auf.
        found: dict[int, Ecu] = {}
        ids = [i for i in range(start, end + 1) if i != 0x7DF]
        self.out(f"Suche Steuergeräte auf {ids[0]:03X}–{ids[-1]:03X} ({len(ids)} Adressen) …")
        for n, tx in enumerate(ids):
            if progress:
                progress(n + 1, len(ids))
            self.elm.command(f"ATSH{tx:03X}")
            got = False
            for req in (b"\x3e\x00", b"\x01\x00"):
                check_safe(req)
                try:
                    lines = self.elm.command(req.hex().upper(), 1.0)
                except NoData:
                    continue
                except ELMError:
                    continue
                for rx, msgs in parse_can_lines(lines).items():
                    if rx == tx:  # reiner Echo-Rahmen
                        continue
                    got = True
                    if rx in found:  # dieser Antwortende ist schon erfasst
                        continue
                    found[rx] = Ecu(self._guess_request_id(rx, tx), rx,
                                    f"{req.hex(' ').upper()} → {describe_response(req, msgs[0])}")
                if got:
                    break
        self.elm.command("ATST32")
        self.elm.command("ATAR")
        ecus = sorted(found.values(), key=lambda e: e.rx)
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

    # --- 4b. Fehlerspeicher gründlich prüfen (mehrere Varianten) ----------------------------
    def probe_dtcs(self, ecu: Ecu) -> list[tuple[str, str, str]]:
        """Probiert viele Lese-Varianten durch, um an den Fehlerspeicher zu kommen.

        Gedacht für Nicht-OBD-Module wie ABS oder Cockpit, die ihre Fehler über
        unterschiedliche Dienste herausgeben. Jede Variante wird protokolliert –
        so sieht man, worauf das Steuergerät überhaupt reagiert. Rein lesend.
        """
        self.prepare()
        self._target(ecu.tx, ecu.rx)
        self.out(f"Fehlerspeicher gründlich prüfen – {ecu.label}")
        self.out("Probiere mehrere Lese-Varianten durch (nur lesend) …")
        return self._run_dtc_probes(ecu)

    def _run_dtc_probes(self, ecu: Ecu) -> list[tuple[str, str, str]]:
        """Probiert alle Lese-Varianten aus ``DTC_PROBES`` durch und protokolliert."""
        hits: list[tuple[str, str, str]] = []
        for name, req in DTC_PROBES:
            try:
                check_safe(req)
            except UnsafeRequest:
                continue
            msgs = self._request(req, 3.0).get(ecu.rx, [])
            if not msgs:
                self.out(f"  {name}: keine Antwort")
                continue
            m = msgs[0]
            dtcs = parse_dtc_response(req, m)
            if dtcs:
                self.out(f"  {name}: {len(dtcs)} Fehler ✓")
                for code, status, desc in dtcs:
                    self.out(f"     {code}  [{status}]  {desc}")
                    sol = solution(code)
                    if sol:
                        self.out(f"       Lösungsvorschlag: {sol}")
                hits.extend(dtcs)
            elif m[:1] == b"\x7f":
                self.out(f"  {name}: {describe_response(req, m)}")
            else:
                self.out(f"  {name}: Antwort {m.hex(' ').upper()[:48]}")
        uniq = list(dict.fromkeys(hits))
        if uniq:
            self.out(f"→ {len(uniq)} Fehler gefunden.")
        else:
            self.out("→ Kein lesbarer Fehlerspeicher. Dieses Modul gibt seine Fehler über "
                     "keine der Standard-Anfragen heraus – entweder hat es keine, oder es "
                     "braucht das herstellereigene Protokoll (nicht öffentlich).")
        return uniq

    # --- 4c. ABS-Fehler in erweiterter Sitzung (ausdrückliches Opt-in) ----------------------
    def _open_session(self, ecu: Ecu) -> bool:
        """Öffnet die erweiterte Diagnosesitzung (10 03). True, wenn offen.

        Schaltet nur die Sitzung um (mehr Leserechte) – es wird nichts geschrieben.
        Das Ergebnis wird protokolliert.
        """
        req = b"\x10\x03"
        msgs = self._request(req, 2.0, allow_session=True).get(ecu.rx, [])
        if msgs and msgs[0][:1] == b"\x50":
            self.out("  Sitzung offen ✓")
            return True
        if msgs and msgs[0][:1] == b"\x7f":
            self.out(f"  Sitzung abgelehnt: {describe_response(req, msgs[0])}")
        else:
            self.out("  Keine Antwort auf die Sitzungsanfrage.")
        return False

    def _close_session(self, ecu: Ecu) -> None:
        """Zurück auf die Standardsitzung (10 01). Fehler werden geschluckt."""
        try:
            self._request(b"\x10\x01", 2.0, allow_session=True)
            self.out("Zurück auf Standardsitzung (10 01).")
        except (ELMError, UnsafeRequest):
            pass

    def read_dtcs_extended(self, ecu: Ecu) -> list[tuple[str, str, str]]:
        """Öffnet die erweiterte Diagnosesitzung (10 03) und liest dann den Fehlerspeicher.

        NUR für Module wie das ABS, die ihre Fehler in der Standardsitzung nicht
        herausgeben. Es wird NICHTS geschrieben, gelöscht oder angesteuert – nur
        die Sitzung umgeschaltet (das gibt mehr Leserechte frei) und am Ende
        zurück auf Standard. Fällt sowieso von selbst zurück, wenn die Sitzung
        ausläuft. Der Aufrufer muss das bewusst wollen (Warnabfrage im GUI).
        """
        self.prepare()
        self._target(ecu.tx, ecu.rx)
        self.out(f"ABS-Fehler in erweiterter Sitzung – {ecu.label}")
        self.out("Öffne erweiterte Diagnosesitzung (10 03) … (nur lesen, Sitzung läuft von selbst ab)")
        if not self._open_session(ecu):
            self.out("  → Dieses Steuergerät öffnet die erweiterte Sitzung nicht (oder nur "
                     "nach Freischaltung). Versuche es mit „ABS tief prüfen“ – sonst geht es "
                     "nur mit dem herstellereigenen Tool.")
            return []
        try:
            self.out("  lese Fehlerspeicher …")
            return self._run_dtc_probes(ecu)
        finally:
            self._close_session(ecu)

    # --- 4d. ABS tief prüfen (experimentell): andere Adressierung, Timing, Keepalive --------
    def deep_probe_dtcs(self, ecu: Ecu) -> list[tuple[str, str, str]]:
        """Letzter Leseversuch, wenn das Modul auf die Sitzung gar nicht reagiert.

        Billige ELM327-Klone bekommen die erweiterte Sitzung oder die Mehrfach­rahmen-
        Antwort eines Zusatzmoduls oft nicht sauber hin. Dieser Versuch probiert
        nacheinander funktionale Adressierung (7DF) und physische Adressierung –
        jeweils mit längerem Timing und TesterPresent-Keepalive. Alles rein lesend;
        nur die Sitzung wird umgeschaltet und am Ende zurückgestellt.
        """
        self.prepare()
        self.out(f"ABS tief prüfen (experimentell) – {ecu.label}")
        self.out("Probiere alternative Adressierung, längeres Timing und Sitzungs-Keepalive "
                 "(nur lesend) …")
        try:
            self.elm.command("ATST96")  # ~600 ms je Anfrage warten (statt ~200 ms)
        except ELMError:
            pass
        hits: list[tuple[str, str, str]] = []
        attempts = (
            ("A – funktionale Adressierung (7DF)", 0x7DF),
            ("B – physische Adressierung", ecu.tx),
        )
        try:
            for label, tx in attempts:
                if hits:
                    break
                self.out(f"  Versuch {label} …")
                for cmd in (f"ATCRA{ecu.rx:03X}", f"ATSH{tx:03X}",
                            f"ATFCSH{ecu.tx:03X}", "ATFCSD300000", "ATFCSM1"):
                    try:
                        self.elm.command(cmd)
                    except ELMError:
                        pass
                if not self._open_session(ecu):
                    continue
                try:
                    try:
                        self._request(b"\x3e\x00", 1.0)  # TesterPresent: Sitzung halten
                    except ELMError:
                        pass
                    hits = self._run_dtc_probes(ecu)
                finally:
                    self._close_session(ecu)
        finally:
            try:
                self.elm.command("ATST32")  # Timing zurücksetzen
            except ELMError:
                pass
        return hits

    # --- Auto-Scan: alle Steuergeräte suchen und auslesen (nur lesend) ----------------------
    def auto_scan(self, progress: Callable[[int, int], None] | None = None) -> AutoScan:
        """Sucht alle Steuergeräte und liest je Gerät Identifikation + Fehlerspeicher.
        Erzeugt einen Bericht im Auto-Scan-Stil (angelehnt an K-Line Studio)."""
        self.out("Auto-Scan läuft – alle Steuergeräte werden gesucht und ausgelesen "
                 "(nur lesend). Das dauert etwas …")
        real_out = self.out
        self.out = lambda _s: None  # Zwischenschritte stummschalten, Bericht kommt gesammelt
        try:
            ecus = self.scan(progress=progress)
            results: list[AutoScanEcu] = []
            for e in ecus:
                ident = self.identify(e)
                dtcs = self.read_dtcs(e)
                results.append(AutoScanEcu(e, ident, dtcs))
        finally:
            self.out = real_out
        found = {e.tx for e in ecus}
        missing = [(tx, name) for tx, name in KNOWN_ECUS.items() if tx not in found]
        scan = AutoScan(results, missing)
        self.last_autoscan = scan
        for line in scan.to_text().splitlines():
            self.out(line)
        return scan

    # --- 5. Speicher lesen (nur lesend) -----------------------------------------------------
    def read_memory(
        self,
        ecu: Ecu,
        start: int,
        length: int,
        chunk: int = 0x40,
        progress: Callable[[int, int], None] | None = None,
    ) -> bytes:
        """Liest einen Speicherbereich NUR LESEND (UDS 23 ReadMemoryByAddress).

        Es wird nichts geschrieben und keine Freischaltung versucht. Gibt das
        Steuergerät den Bereich freiwillig her, bekommst du die Bytes als
        Sicherung. Antwortet es mit „Sicherheitszugriff nötig“ (NRC 33), ist an
        dieser Stelle Schluss – mehr geht ohne ein passendes Tuning-Werkzeug nicht.
        """
        self.prepare()
        self._target(ecu.tx, ecu.rx)
        self.out(f"Lese Speicher {start:#010X}–{start + length:#010X} von {ecu.label} (nur lesend) …")
        data = bytearray()
        addr, remaining = start, length
        while remaining > 0:
            n = min(chunk, remaining)
            req = bytes([0x23, 0x14, (addr >> 24) & 0xFF, (addr >> 16) & 0xFF,
                         (addr >> 8) & 0xFF, addr & 0xFF, n])
            msgs = self._request(req, 3.0).get(ecu.rx, [])
            if not msgs:
                self.out(f"  {addr:#010X}: keine Antwort – Abbruch.")
                break
            m = msgs[0]
            if m[:1] == b"\x63" and len(m) > 1:
                block = m[1:]
                data += block
                addr += len(block)
                remaining -= len(block)
                if progress:
                    progress(length - remaining, length)
            elif m[:1] == b"\x7f":
                nrc = m[2] if len(m) > 2 else 0
                self.out(f"  {addr:#010X}: abgelehnt – {NRC.get(nrc, f'Code {nrc:02X}')}.")
                if nrc == 0x33:
                    self.out("  → Dieses Steuergerät gibt den Speicher nur nach Freischaltung her. "
                             "Das löst BikeFunk nicht; dafür braucht es ein passendes Tuning-Werkzeug.")
                break
            else:
                self.out(f"  {addr:#010X}: unerwartete Antwort {m.hex(' ').upper()[:40]} – Abbruch.")
                break
        self.out(f"  {len(data)} Bytes gelesen.")
        return bytes(data)

    # --- 6. Eigene Anfrage ------------------------------------------------------------------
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
