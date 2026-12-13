import io

import pytest

from bikefunk.elm327 import ELM327
from bikefunk.garage import Garage
from bikefunk.health import CsvLogger, battery_verdict, parse_voltage
from bikefunk.obd import OBD, Reading
from bikefunk.simulator import SimulatorTransport


# --- Batterie ----------------------------------------------------------------------

@pytest.mark.parametrize("text,volts", [("12.6V", 12.6), ("13,8 V", 13.8), ("ATRV=12.4", 12.4), ("x", None)])
def test_parse_voltage(text, volts):
    assert parse_voltage(text) == volts


@pytest.mark.parametrize(
    "v,running,level",
    [
        (12.7, False, "ok"), (12.3, False, "warn"), (11.5, False, "bad"),
        (14.2, True, "ok"), (13.2, True, "warn"), (12.5, True, "bad"), (15.0, True, "bad"),
    ],
)
def test_battery_verdict(v, running, level):
    assert battery_verdict(v, running).level == level


# --- CSV ---------------------------------------------------------------------------

def test_csv_logger_writes_header_and_rows():
    buf = io.StringIO()
    log = CsvLogger(buf, [(0x0C, "Drehzahl", "1/min"), (0x05, "Temp", "°C")])
    log.write([Reading(0x0C, "Drehzahl", 1234.5, "1/min", "1235"), Reading(0x05, "Temp", 88, "°C", "88")])
    log.write([Reading(0x0C, "Drehzahl", 1500, "1/min", "1500")])  # Temp fehlt
    lines = buf.getvalue().splitlines()
    assert lines[0] == "Zeit;Drehzahl [1/min];Temp [°C]"
    assert lines[1].endswith("1234,50;88,00")
    assert lines[2].endswith("1500,00;")  # fehlender Wert bleibt leer


# --- OBD-Erweiterungen -------------------------------------------------------------

def test_readiness_and_freeze_against_simulator():
    elm = ELM327(SimulatorTransport())
    elm.initialize()
    obd = OBD(elm)
    mons = obd.read_readiness()
    assert all(m.ready for m in mons) and len(mons) >= 5
    ff = obd.read_freeze_frame([0x0C, 0x05, 0x42])
    assert ff.dtc == "P0130"
    assert {r.pid for r in ff.readings} == {0x0C, 0x05, 0x42}
    obd.clear_dtcs()
    assert sum(m.ready for m in obd.read_readiness()) == 1  # nur noch "Zündaussetzer" bereit
    assert obd.read_freeze_frame([0x0C]) is None


# --- Garage ------------------------------------------------------------------------

def test_garage_persists_and_reloads(tmp_path):
    path = tmp_path / "garage.json"
    g = Garage(path)
    key = g.record_connection("SIMVOGE5250000001", "CAN", "ELM327", ["Drehzahl"])
    g.rename(key, "Meine Voge")
    g.record_session(key, mil=True, dtcs=[{"code": "P0130", "kind": "gespeichert", "description": "x"}])
    g.record_ecus(key, ["7E0 → 7E8 Motor"])
    g.record_ident(key, "7E0 → 7E8 Motor", {"F190": "SIMVOGE5250000001"})

    again = Garage(path)
    assert again.display_name(key) == "Meine Voge"
    assert len(again.history(key)) == 1
    assert again.vehicles[key]["ecus"]["7E0 → 7E8 Motor"]["F190"] == "SIMVOGE5250000001"


def test_garage_key_groups_by_vin_then_protocol():
    assert Garage.key_for("SIMVOGE5250000001", "CAN") == "SIMVOGE5250000001"
    assert Garage.key_for("", "ISO 15765-4 CAN").startswith("ohne FIN")
    assert Garage.key_for("ZU KURZ", "CAN").startswith("ohne FIN")


def test_remove_vehicle_also_removes_its_history(tmp_path):
    g = Garage(tmp_path / "g.json")
    k1 = g.record_connection("AAAAAAAAAAAAAAAAA", "CAN", "a", [])
    k2 = g.record_connection("BBBBBBBBBBBBBBBBB", "CAN", "a", [])
    g.record_session(k1, mil=False)
    g.record_session(k2, mil=True)
    g.remove_vehicle(k1)
    assert k1 not in g.vehicles
    assert g.history(k1) == []  # kein verwaister Verlauf
    assert len(g.history(k2)) == 1  # das andere Fahrzeug bleibt unberührt


def test_corrupt_garage_is_set_aside_not_crashing(tmp_path):
    path = tmp_path / "garage.json"
    path.write_text("{kaputt", encoding="utf-8")
    g = Garage(path)  # darf nicht abstürzen
    assert g.vehicles == {}
    assert list(tmp_path.glob("*.defekt-*.json"))  # Original beiseitegelegt
