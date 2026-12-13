import pytest

from bikefunk.backup import save_backup, sha256, verify_backup
from bikefunk.elm327 import ELM327
from bikefunk.explorer import Ecu, Explorer, UnsafeRequest, _is_memory_read, check_safe
from bikefunk.simulator import ABS, ENGINE, SimulatorTransport


def explorer():
    elm = ELM327(SimulatorTransport())
    elm.initialize()
    return Explorer(elm)


# --- Sicherheitssperre: Lesen erlaubt, Schreiben weiter gesperrt -----------------------

@pytest.mark.parametrize("req", ["23140001400040", "2312001000", "2324000140000100"])
def test_memory_read_wellformed_allowed(req):
    check_safe(bytes.fromhex(req))


@pytest.mark.parametrize("req", ["23", "2314", "2314000140", "2300", "231400014000"])
def test_memory_read_malformed_rejected(req):
    with pytest.raises(UnsafeRequest):
        check_safe(bytes.fromhex(req))


@pytest.mark.parametrize("req", ["3D14000140000401", "2EF19001", "2703", "3401000140"])
def test_writes_and_unlock_still_blocked(req):
    with pytest.raises(UnsafeRequest):
        check_safe(bytes.fromhex(req))


def test_is_memory_read_helper():
    assert _is_memory_read(bytes.fromhex("23140001400040"))
    assert not _is_memory_read(bytes.fromhex("3D14000140000401"))


# --- Lesen am Simulator ---------------------------------------------------------------

def test_read_memory_from_engine_matches_source():
    sim = SimulatorTransport()
    elm = ELM327(sim)
    elm.initialize()
    ex = Explorer(elm)
    data = ex.read_memory(Ecu(ENGINE, ENGINE + 8, ""), sim.mem_start, 256, chunk=0x40)
    assert data == sim.mem[:256]


def test_read_memory_stops_cleanly_when_locked():
    msgs = []
    sim = SimulatorTransport()
    elm = ELM327(sim)
    elm.initialize()
    ex = Explorer(elm, msgs.append)
    data = ex.read_memory(Ecu(ABS, ABS + 8, ""), 0x0, 64)
    assert data == b""
    assert any("Freischaltung" in m for m in msgs)


def test_read_memory_only_sends_read_requests():
    class Spy(SimulatorTransport):
        def __init__(self):
            super().__init__()
            self.sent = []

        def query(self, cmd, timeout=None):
            self.sent.append(cmd)
            return super().query(cmd, timeout)

    sim = Spy()
    elm = ELM327(sim)
    elm.initialize()
    Explorer(elm).read_memory(Ecu(ENGINE, ENGINE + 8, ""), sim.mem_start, 128)
    for cmd in sim.sent:
        if not cmd.startswith("AT"):
            check_safe(bytes.fromhex(cmd))  # jede gesendete Anfrage ist lesend


# --- Sicherung mit Prüfsumme ----------------------------------------------------------

def test_backup_roundtrip_and_tamper_detection(tmp_path):
    data = bytes(range(256))
    bk = save_backup(tmp_path / "ecu", data, vehicle="Voge", ecu="7E0", start=0x140000)
    assert bk.path.suffix == ".bin"
    assert bk.sidecar.exists()
    assert bk.meta["sha256"] == sha256(data)
    assert bk.meta["laenge"] == 256

    ok, msg = verify_backup(bk.path)
    assert ok and "heil" in msg

    raw = bytearray(bk.path.read_bytes())
    raw[100] ^= 0xFF
    bk.path.write_bytes(raw)
    ok, msg = verify_backup(bk.path)
    assert not ok and "Prüfsumme" in msg


def test_verify_reports_missing_files(tmp_path):
    ok, msg = verify_backup(tmp_path / "fehlt.bin")
    assert not ok and "fehlt" in msg.lower()
