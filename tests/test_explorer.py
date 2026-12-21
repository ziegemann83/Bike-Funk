import pytest

from bikefunk.elm327 import ELM327, ELMError
from bikefunk.explorer import (
    BLOCKED,
    Ecu,
    Explorer,
    UnsafeRequest,
    check_safe,
    decode_status,
    parse_can_lines,
)
from bikefunk.obd import OBD
from bikefunk.simulator import ABS, DASH, ENGINE, VIN, SimulatorTransport


class Spy(SimulatorTransport):
    """Simulator, der jeden gesendeten Befehl mitschreibt."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.sent: list[str] = []

    def query(self, cmd, timeout=None):
        self.sent.append(cmd)
        return super().query(cmd, timeout)


def explorer(protocol="6"):
    t = Spy(protocol)
    elm = ELM327(t)
    elm.initialize()
    out: list[str] = []
    return Explorer(elm, out.append), t, out


# --- Sicherheitssperre --------------------------------------------------------------

@pytest.mark.parametrize("sid", sorted(BLOCKED))
def test_blocked_services_rejected(sid):
    with pytest.raises(UnsafeRequest):
        check_safe(bytes([sid, 0x01, 0x02]))


@pytest.mark.parametrize(
    "req", ["0100", "03", "0902", "22F190", "22F187F18C", "1902FF", "190A", "3E00", "1A80", "2101", "1800FF00"]
)
def test_read_services_allowed(req):
    check_safe(bytes.fromhex(req))


@pytest.mark.parametrize("req", ["1985", "3E01", "22F1", "", "04", "1401FFFF", "2EF19000", "3101FF00"])
def test_edge_cases_rejected(req):
    with pytest.raises(UnsafeRequest):
        check_safe(bytes.fromhex(req))


def test_custom_blocked_request_never_reaches_adapter():
    ex, t, _ = explorer()
    before = list(t.sent)
    with pytest.raises(UnsafeRequest):
        ex.custom(Ecu(ENGINE, ENGINE + 8, ""), "14 FF FF FF")
    assert t.sent == before


def test_whole_session_sends_only_safe_requests():
    ex, t, _ = explorer()
    ex.monitor(0.5)
    for ecu in ex.scan():
        ex.identify(ecu)
        ex.read_dtcs(ecu)
    ex.restore()
    for cmd in t.sent:
        if not cmd.startswith("AT"):
            check_safe(bytes.fromhex(cmd))
    assert t.stored, "Fehler im Motorsteuergerät dürfen nicht gelöscht worden sein"


# --- Parser -------------------------------------------------------------------------

def test_parse_single_and_multiframe_with_headers():
    lines = [
        "7E8 02 7E 00 AA AA AA AA AA",
        "7E8 10 14 62 F1 90 53 49 4D",
        "7E8 21 56 4F 47 45 35 32 35",
        "7E8 22 30 30 30 30 30 30 31",
        "718 03 7F 22 31 AA AA AA AA",
    ]
    msgs = parse_can_lines(lines)
    assert msgs[0x7E8][0] == b"\x7e\x00"
    assert msgs[0x7E8][1] == b"\x62\xf1\x90" + VIN.encode()
    assert msgs[0x718] == [b"\x7f\x22\x31"]


# --- Ablauf mit Simulator ---------------------------------------------------------------

def test_monitor_reports_ids_and_changing_bytes():
    ex, _, out = explorer()
    stats = {s.can_id: s for s in ex.monitor(1)}
    assert {0x0A0, 0x1A0, 0x2B0, 0x3C0} <= set(stats)
    assert stats[0x0A0].count == 100
    assert 7 in stats[0x0A0].changing  # Zähler-Byte
    assert not stats[0x3C0].changing


def test_scan_finds_all_ecus():
    ex, _, _ = explorer()
    found = {(e.tx, e.rx) for e in ex.scan()}
    assert found == {(ENGINE, 0x7E8), (ABS, 0x718), (DASH, 0x728)}


def test_identify_and_dtcs_abs():
    ex, _, _ = explorer()
    abs_ecu = Ecu(ABS, ABS + 8, "")
    ident = ex.identify(abs_ecu)
    assert ident[0xF187] == "„SIM-ABS-0710“"
    dtcs = ex.read_dtcs(abs_ecu)
    assert dtcs[0][0] == "C1014-31"
    assert "bestätigt" in dtcs[0][1]


def test_unsupported_dtc_service_falls_back_gracefully():
    ex, _, out = explorer()
    assert ex.read_dtcs(Ecu(DASH, DASH + 8, "")) == []
    assert any("KWP" in line for line in out)


def test_obd_works_again_after_restore():
    ex, t, _ = explorer()
    ex.scan()
    ex.identify(Ecu(ABS, ABS + 8, ""))
    ex.restore()
    obd = OBD(ex.elm)
    assert obd.read_vin() == VIN
    assert len(obd.read_dtcs(0x03)) == 2


def test_requires_can():
    ex, _, _ = explorer("5")
    with pytest.raises(ELMError, match="CAN"):
        ex.scan()


# --- Scan-Dedup: billiger Klon antwortet überall (echter Voge-Fall) -----------------

class _CloneElm:
    """Fake-ELM wie ein billiger Klon: das Motorsteuergerät (7E8) antwortet auf
    JEDE Sendeadresse; ein zweites Modul (712) antwortet nur einmal."""

    def __init__(self):
        self.info = type("I", (), {"is_can": True, "protocol_id": "6"})()
        self._hdr = "7DF"

    def command(self, cmd, timeout=None):
        c = cmd.replace(" ", "").upper()
        if c.startswith("ATSH"):
            self._hdr = c[4:]
            return []
        if c.startswith("AT"):
            return []
        if c == "3E00":  # Tester Present
            lines = ["7E8027E00"]
            if self._hdr == "7B3":
                lines.append("712027E00")
            return lines
        return []

    def monitor(self, seconds):
        return []


def test_scan_dedupes_broadcasting_engine_into_real_ecus():
    exp = Explorer(_CloneElm())
    ecus = exp.scan()
    rxs = sorted(e.rx for e in ecus)
    # Trotz 247 Sendeadressen nur ZWEI echte Antwortende – nicht hunderte Geister.
    assert rxs == [0x712, 0x7E8]
    by_rx = {e.rx: e for e in ecus}
    assert by_rx[0x7E8].tx == 0x7E0       # genormtes Motorsteuergerät
    assert by_rx[0x712].tx == 0x710       # zweites Modul (ABS-typische Adresse)
    assert "ABS" in by_rx[0x712].label


# --- Fehler gründlich suchen (probe_dtcs) -------------------------------------------

class _ModuleElm:
    """Fake-ELM mit EINEM Nicht-OBD-Modul (rx 712). Antwortet nur auf eine
    bestimmte Lese-Variante positiv, auf den Rest mit 7F (nicht unterstützt)."""

    def __init__(self, answers: dict[str, str]):
        self.info = type("I", (), {"is_can": True, "protocol_id": "6"})()
        self.answers = answers  # request-hex -> response-frame-hex (ohne CAN-ID)

    def command(self, cmd, timeout=None):
        c = cmd.replace(" ", "").upper()
        if c.startswith("AT"):
            return []
        frame = self.answers.get(c)
        if frame is None:
            # unbekannt -> 7F <sid> 11 (serviceNotSupported)
            sid = c[:2]
            frame = f"037F{sid}11"
        return [f"712{frame}"]

    def monitor(self, seconds):
        return []


def _ecu():
    return Ecu(0x710, 0x712, "gefunden")


def test_probe_finds_dtcs_via_uds():
    # UDS 19 02 FF positiv: 59 02 FF  + 1 DTC (3 Byte) + Status 08
    elm = _ModuleElm({"1902FF": "075902FFC0123408"})
    hits = Explorer(elm).probe_dtcs(_ecu())
    assert len(hits) == 1
    assert hits[0][1] == decode_status(0x08)  # "bestätigt"


def test_probe_falls_back_to_kwp():
    # UDS scheitert, KWP 18 00 FF 00 liefert: 58 01 + DTC(12 34) + Status 08
    elm = _ModuleElm({"1800FF00": "0558011234 08".replace(" ", "")})
    hits = Explorer(elm).probe_dtcs(_ecu())
    assert len(hits) == 1


def test_probe_reports_nothing_when_module_is_silent():
    elm = _ModuleElm({})  # alles 7F
    assert Explorer(elm).probe_dtcs(_ecu()) == []


def test_kwp13_read_allowed_but_writes_still_blocked():
    check_safe(b"\x13")            # Fehlercodes lesen (KWP) – erlaubt
    check_safe(b"\x17\xff\x00")    # Fehlerstatus lesen – erlaubt
    for bad in (b"\x14\xff\xff\xff", b"\x2e\xf1\x90\x00", b"\x31\x01\x02\x03", b"\x10\x03"):
        with pytest.raises(UnsafeRequest):
            check_safe(bad)


# --- Erweiterte Sitzung (Opt-in) ----------------------------------------------------

def test_session_gate_only_opens_10_03_and_10_01():
    # Mit Opt-in erlaubt: genau diese zwei
    check_safe(b"\x10\x03", allow_session=True)
    check_safe(b"\x10\x01", allow_session=True)
    # Ohne Opt-in weiterhin gesperrt
    with pytest.raises(UnsafeRequest):
        check_safe(b"\x10\x03")
    # Auch MIT Opt-in bleibt alles andere gesperrt – inkl. anderer Sitzungen
    for bad in (b"\x10\x02", b"\x10\x40", b"\x2e\xf1\x90\x00", b"\x14\xff\xff\xff",
                b"\x31\x01\x02\x03", b"\x27\x01"):
        with pytest.raises(UnsafeRequest):
            check_safe(bad, allow_session=True)


class _SessionElm:
    """Fake-ABS: liefert Fehler NUR in erweiterter Sitzung (nach 10 03)."""

    def __init__(self, open_ok=True):
        self.info = type("I", (), {"is_can": True, "protocol_id": "6"})()
        self.open_ok = open_ok
        self.in_session = False
        self.sent: list[str] = []

    def command(self, cmd, timeout=None):
        c = cmd.replace(" ", "").upper()
        if c.startswith("AT"):
            return []
        self.sent.append(c)
        if c == "1003":
            if not self.open_ok:
                return ["712037F1011"]      # 7F 10 11 (abgelehnt)
            self.in_session = True
            return ["71203500332"]          # 50 03 00 32 (positiv)
        if c == "1001":
            self.in_session = False
            return ["712035001"]            # 50 01 (positiv)
        if c == "1902FF":
            if self.in_session:              # nur in Sitzung: 1 Fehler
                return ["712075902FFC0123408"]
            return []                        # sonst Schweigen (wie die echte Voge)
        return [f"712037F{c[:2]}11"]         # sonst 7F .. 11

    def monitor(self, seconds):
        return []


def test_extended_read_opens_session_reads_and_closes():
    elm = _SessionElm(open_ok=True)
    hits = Explorer(elm).read_dtcs_extended(_ecu())
    assert len(hits) == 1
    assert "1003" in elm.sent and "1001" in elm.sent      # geöffnet UND wieder geschlossen
    assert elm.sent.index("1003") < elm.sent.index("1902FF") < elm.sent.index("1001")


def test_extended_read_aborts_if_session_refused():
    elm = _SessionElm(open_ok=False)
    assert Explorer(elm).read_dtcs_extended(_ecu()) == []
    assert "1902FF" not in elm.sent        # ohne Sitzung wird gar nicht erst gelesen


class _DeepElm:
    """Fake-ABS: erweiterte Sitzung öffnet NUR über funktionale Adressierung (7DF).

    Bildet die echte Voge nach: physische Adressierung bekommt keine Antwort auf
    10 03, funktionale schon. Verfolgt Header und Timing, um die Versuchslogik zu prüfen.
    """

    def __init__(self, open_header="7DF"):
        self.info = type("I", (), {"is_can": True, "protocol_id": "6"})()
        self.open_header = open_header
        self.header = None
        self.in_session = False
        self.st = None
        self.sent: list[tuple] = []

    def command(self, cmd, timeout=None):
        c = cmd.replace(" ", "").upper()
        if c.startswith("ATSH"):
            self.header = c[4:]
            return []
        if c.startswith("ATST"):
            self.st = c[4:]
            return []
        if c.startswith("AT"):
            return []
        self.sent.append((self.header, c))
        if c == "1003":
            if self.header == self.open_header:
                self.in_session = True
                return ["71203500332"]       # 50 03 … (positiv)
            return []                         # falsche Adressierung: Schweigen
        if c == "1001":
            self.in_session = False
            return ["712035001"]
        if c == "3E00":
            return ["712037E00"]
        if c == "1902FF":
            if self.in_session:
                return ["712075902FFC0123408"]   # 1 Fehler, nur in Sitzung
            return []
        return []                              # sonst keine Antwort

    def monitor(self, seconds):
        return []


def test_deep_probe_opens_via_functional_addressing():
    elm = _DeepElm(open_header="7DF")
    hits = Explorer(elm).deep_probe_dtcs(_ecu())
    assert len(hits) == 1
    headers_1003 = [h for (h, c) in elm.sent if c == "1003"]
    assert "7DF" in headers_1003                 # funktional wurde probiert und öffnete
    assert any(c == "3E00" for (_h, c) in elm.sent)   # Keepalive gesendet
    assert any(c == "1001" for (_h, c) in elm.sent)   # Sitzung wieder geschlossen
    assert elm.st == "32"                        # Timing am Ende zurückgesetzt


def test_deep_probe_empty_when_module_never_opens():
    elm = _DeepElm(open_header="NONE")           # öffnet unter keiner Adressierung
    assert Explorer(elm).deep_probe_dtcs(_ecu()) == []
    assert elm.st == "32"                         # Timing trotzdem zurückgesetzt
    assert "1902FF" not in [c for (_h, c) in elm.sent]   # ohne Sitzung kein Lesen
