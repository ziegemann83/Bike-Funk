import pytest

from bikefunk.capture import Capture, Frame, analyze, diagnostic_messages, parse_capture, parse_line, report
from bikefunk.elm327 import ELM327
from bikefunk.explorer import Explorer
from bikefunk.simulator import SimulatorTransport


@pytest.mark.parametrize(
    "line,t,cid,data",
    [
        ("0A0#1E9F964E0000002B", None, 0x0A0, "1E9F964E0000002B"),
        ("(1700000000.123456) can0 0A0#1E9F", 1700000000.123456, 0x0A0, "1E9F"),
        ("  can0  0A0   [8]  1E 9F 96 4E 00 00 00 2B", None, 0x0A0, "1E9F964E0000002B"),
        (" (1700000000.5)  can0  7E8   [3]  02 7E 00", 1700000000.5, 0x7E8, "027E00"),
        ("0A0 1E 9F 96 4E 00 00 00 2B", None, 0x0A0, "1E9F964E0000002B"),
        ("0A01E9F964E0000002B", None, 0x0A0, "1E9F964E0000002B"),
        ("18DAF110037E00AAAA", None, 0x18DAF110, "037E00AAAA"),
        ("7e8#027e00", None, 0x7E8, "027E00"),
    ],
)
def test_parse_formats(line, t, cid, data):
    f = parse_line(line)
    assert f == Frame(t, cid, bytes.fromhex(data))


@pytest.mark.parametrize("line", ["", "# Kommentar", "SEARCHING...", "STOPPED", "Hallo Welt", "OK"])
def test_ignores_non_frames(line):
    assert parse_line(line) is None


def test_roundtrip_keeps_frames_and_duration():
    cap = Capture([Frame(None, 0x0A0, b"\x01\x02"), Frame(None, 0x7E8, b"\x02\x7e\x00")], duration=12.5)
    back = parse_capture(cap.to_text())
    assert back.frames == cap.frames
    assert back.duration == 12.5


def test_duration_from_timestamps_and_skipped_lines():
    text = "(10.0) can0 0A0#01\n(12.5) can0 0A0#02\nMüll\n"
    cap = parse_capture(text)
    assert cap.duration == pytest.approx(2.5)
    assert "1 Zeilen" in cap.note


def test_analyze_ranges_and_changing():
    cap = parse_capture("0A0#0010FF\n0A0#0020FF\n0A0#0005FF\n")
    s = analyze(cap)[0]
    assert s.count == 3
    assert s.changing == {1}
    assert (s.mins[1], s.maxs[1]) == (0x05, 0x20)


def test_diagnostic_traffic_decoded():
    text = "\n".join([
        "7E0#0322F190AAAAAAAA",
        "7E8#100A62F190534D41",
        "7E8#2153484F5250AAAA",
        "710#0314FFFFFFAAAAAA",
        "718#037F1433AAAAAAAA",
    ])
    msgs = diagnostic_messages(parse_capture(text))
    assert msgs[0][2].startswith("Anfrage Kennung F190")
    assert msgs[1][1] == b"\x62\xf1\x90SMASHORP"[:10]
    assert "Fehler löschen" in msgs[2][2]
    assert "Sicherheitszugriff nötig" in msgs[3][2]


def test_report_without_duration():
    lines = report(parse_capture("0A0 01 02\n0A0 01 03\n"))
    assert "Dauer unbekannt" in lines[0]
    assert any("B1:02–03" in ln for ln in lines)


def test_explorer_monitor_capture_roundtrip():
    elm = ELM327(SimulatorTransport())
    elm.initialize()
    ex = Explorer(elm)
    live = analyze_ids = {s.can_id for s in ex.monitor(1)}
    reloaded = parse_capture(ex.last_capture.to_text())
    assert {s.can_id for s in analyze(reloaded)} == live == analyze_ids
    assert reloaded.duration == 1.0
