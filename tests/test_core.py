import pytest

from bikefunk.dtc import decode_dtc, describe
from bikefunk.elm327 import ELM327, ELMError, NoData
from bikefunk.obd import OBD, assemble_messages
from bikefunk.simulator import VIN, SimulatorTransport


class Scripted:
    """Gibt vorgegebene Rohantworten zurück, wie sie echte Adapter senden."""

    def __init__(self, answers: dict[str, str]):
        self.answers = answers

    def query(self, cmd, timeout=None):
        return self.answers[cmd]

    def close(self):
        pass


def make_obd(answers, protocol="6"):
    base = {"ATZ": "ATZ\r\rELM327 v1.5\r\r", "ATDPN": f"A{protocol}\r\r", "0100": "SEARCHING...\r41 00 BE 1F A8 13\r\r"}
    for c in ("ATE0", "ATL0", "ATS0", "ATH0", "ATAT1", "ATSP0"):
        base[c] = "OK\r\r"
    base.update(answers)
    elm = ELM327(Scripted(base))
    elm.initialize()
    return OBD(elm)


@pytest.mark.parametrize(
    "b1,b2,code",
    [(0x01, 0x30, "P0130"), (0x05, 0x62, "P0562"), (0x41, 0x23, "C0123"), (0xC1, 0x00, "U0100"), (0x92, 0x34, "B1234"), (0x21, 0x35, "P2135")],
)
def test_decode_dtc(b1, b2, code):
    assert decode_dtc(b1, b2) == code


def test_describe_known_manufacturer_and_group():
    assert "Lambdasonde" in describe("P0130")
    assert "Herstellerspezifisch" in describe("P1A20")
    assert "Zündsystem" in describe("P0399")


def test_assemble_single_and_multi_ecu():
    assert assemble_messages(["41 0C 1A F8"]) == [bytes.fromhex("410C1AF8")]
    assert len(assemble_messages(["410C1AF8", "410C1AF0"])) == 2


def test_assemble_isotp_truncates_padding():
    lines = ["014", "0: 49 02 01 31 44 34", "1: 47 50 30 30 52 35 35", "2: 42 31 32 33 34 35 36"]
    msg = assemble_messages(lines)[0]
    assert len(msg) == 0x14
    assert msg[3:].decode() == "1D4GP00R55B123456"


def test_rpm_with_spaces_and_echo():
    obd = make_obd({"010C": "010C\r41 0C 1A F8\r\r"})
    assert obd.read_pid(0x0C).value == pytest.approx(1726)


def test_no_data_and_errors():
    obd = make_obd({"015C": "NO DATA\r\r", "0105": "UNABLE TO CONNECT\r\r"})
    with pytest.raises(NoData):
        obd.read_pid(0x5C)
    with pytest.raises(ELMError, match="Zündung"):
        obd.read_pid(0x05)


def test_can_dtcs_with_count_byte():
    obd = make_obd({"03": "43 02 01 30 05 62\r\r"})
    assert [d.code for d in obd.read_dtcs(0x03)] == ["P0130", "P0562"]


def test_can_no_dtcs():
    obd = make_obd({"03": "43 00\r\r"})
    assert obd.read_dtcs(0x03) == []


def test_kline_dtcs_padded_and_multiline():
    obd = make_obd({"03": "43 01 30 05 62 01 71\r43 03 00 00 00 00 00\r\r"}, protocol="5")
    assert [d.code for d in obd.read_dtcs(0x03)] == ["P0130", "P0562", "P0171", "P0300"]


def test_clear_requires_confirmation():
    obd = make_obd({"04": "?\r\r"})
    with pytest.raises(ELMError):
        obd.clear_dtcs()


@pytest.mark.parametrize("proto", ["6", "5"])
def test_simulator_roundtrip(proto):
    elm = ELM327(SimulatorTransport(proto))
    info = elm.initialize()
    assert info.is_can == (proto == "6")
    obd = OBD(elm)
    assert obd.read_vin() == VIN
    assert {0x0C, 0x05, 0x42} <= obd.supported_pids()
    assert obd.read_status().mil_on
    assert len(obd.read_dtcs(0x03)) == 2
    obd.clear_dtcs()
    assert obd.read_dtcs(0x03) == [] and not obd.read_status().mil_on
