"""Tests für den Auto-Scan und die Lösungsvorschläge."""

from bikefunk.dtc import solution
from bikefunk.elm327 import ELM327
from bikefunk.explorer import Explorer
from bikefunk.simulator import SimulatorTransport


def _explorer() -> Explorer:
    e = ELM327(SimulatorTransport())
    e.initialize()
    return Explorer(e)


def test_autoscan_finds_multiple_ecus_with_faults():
    scan = _explorer().auto_scan()
    assert len(scan.ecus) >= 2           # Motor + ABS/Cockpit im Simulator
    assert scan.total_faults >= 1
    txts = {a.ecu.tx for a in scan.ecus}
    assert 0x7E0 in txts                 # Motorsteuergerät antwortet


def test_autoscan_report_is_kline_style():
    txt = _explorer().auto_scan().to_text()
    assert "Auto-Scan" in txt
    assert "Lösungsvorschlag:" in txt
    assert "Keine Antwort" in txt        # fehlende Adressen werden aufgeführt


def test_solution_hints():
    assert "Batterie" in solution("P0562")
    assert "Batterie" in solution("P0562-00")      # mit Status-Suffix
    assert "Einspritzventil" in solution("P0201")
    assert "Raddrehzahl" in solution("C0035")
    assert "CAN" in solution("U0100")
    assert "Lambdasonde" in solution("P0131")
    assert solution("") == ""
    # unbekannter generischer Code ohne Familie -> kein erfundener Hinweis
    assert solution("P0999") == ""
