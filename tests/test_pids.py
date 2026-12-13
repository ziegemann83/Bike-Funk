"""Tests für die neu ergänzten Messwerte und Fehlercodes."""

from bikefunk.dtc import describe
from bikefunk.elm327 import ELM327
from bikefunk.obd import PIDS, OBD
from bikefunk.simulator import SimulatorTransport


def test_new_pid_decode_formulas():
    assert abs(PIDS[0x06].decode(bytes([128])) - 0.0) < 1e-9        # 0 % Korrektur
    assert abs(PIDS[0x06].decode(bytes([192])) - 50.0) < 1e-9       # +50 %
    assert abs(PIDS[0x07].decode(bytes([64])) + 50.0) < 1e-9        # -50 %
    assert abs(PIDS[0x14].decode(bytes([90, 0xFF])) - 0.45) < 1e-9  # Lambda-Spannung
    assert PIDS[0x4D].decode(bytes([0x00, 0x0C])) == 12             # 12 min MIL


def test_fuel_trim_format_has_sign():
    assert PIDS[0x06].fmt.format(3.1).startswith("+")
    assert PIDS[0x07].fmt.format(-2.0).startswith("-")


def test_simulator_reports_and_reads_new_pids():
    e = ELM327(SimulatorTransport())
    e.initialize()
    obd = OBD(e)
    supported = obd.supported_pids()
    for pid in (0x06, 0x07, 0x14, 0x4D):
        assert pid in supported, f"PID {pid:#04x} fehlt in der Unterstützungsmaske"
        reading = obd.read_pid(pid)
        assert reading.value is not None


def test_new_dtc_descriptions():
    assert "Zylinder 1" in describe("P0261")
    assert "zu hoch" in describe("P0262")
    assert "Lambdasonde 2 Heizung" in describe("P0037")
    assert "ABS" in describe("C0110")
