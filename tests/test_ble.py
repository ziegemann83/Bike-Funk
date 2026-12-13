"""Tests für den BLE-Transport – ohne echte Hardware oder bleak-Verbindung.

Die riskanten Teile sind die Charakteristik-Auswahl und das Zusammensetzen der
Antworten aus BLE-Benachrichtigungen. Beides wird hier mit Attrappen geprüft.
"""

from bikefunk.ble import BleTransport, select_characteristics


class FakeChar:
    def __init__(self, uuid: str, properties):
        self.uuid = uuid
        self.properties = list(properties)


def _full(u16: str) -> str:
    return f"0000{u16}-0000-1000-8000-00805f9b34fb"


def test_select_fff0_family():
    notify = FakeChar(_full("fff1"), ["notify"])
    write = FakeChar(_full("fff2"), ["write", "write-without-response"])
    other = FakeChar(_full("2a00"), ["read"])
    n, w = select_characteristics([other, write, notify])
    assert n is notify and w is write


def test_select_hm10_single_characteristic():
    # HM-10: eine Charakteristik kann Lesen und Schreiben zugleich.
    ffe1 = FakeChar(_full("ffe1"), ["notify", "write", "write-without-response"])
    n, w = select_characteristics([ffe1])
    assert n is ffe1 and w is ffe1


def test_select_nothing_suitable():
    only_read = FakeChar(_full("2a19"), ["read"])
    n, w = select_characteristics([only_read])
    assert n is None and w is None


def _fake_transport(responses):
    """Ein BleTransport ohne BLE-Verbindung; der 'Adapter' antwortet aus dict."""
    t = BleTransport.__new__(BleTransport)
    t._init_buffers()
    t.timeout = 2.0

    def fake_write(data: bytes):
        cmd = data.decode("ascii").strip()
        if cmd == "":
            return
        answer = responses.get(cmd, "NO DATA")
        t._feed((answer + "\r>").encode("ascii"))

    t._write_bytes = fake_write
    return t


def test_query_reads_until_prompt():
    t = _fake_transport({"ATZ": "ELM327 v1.5", "0100": "41 00 BE 3E B8 11"})
    assert "ELM327 v1.5" in t.query("ATZ")
    assert "41 00" in t.query("0100")


def test_query_handles_chunked_notifications():
    # Antwort kommt in mehreren Benachrichtigungen (wie bei kleiner BLE-MTU).
    t = BleTransport.__new__(BleTransport)
    t._init_buffers()
    t.timeout = 2.0

    def fake_write(data: bytes):
        for part in (b"41 0C ", b"1A ", b"F8\r", b">"):
            t._feed(part)

    t._write_bytes = fake_write
    assert "41 0C 1A F8" in t.query("010C")


def test_monitor_collects_then_stops():
    t = BleTransport.__new__(BleTransport)
    t._init_buffers()
    t.timeout = 2.0

    def fake_write(data: bytes):
        cmd = data.decode("ascii").strip()
        if cmd == "ATMA":
            t._feed(b"7E8 03 41 0C 1A F8\r")
        else:  # das Stopp-Zeichen beendet den Monitor
            t._feed(b">")

    t._write_bytes = fake_write
    out = t.monitor("ATMA", 0.1)
    assert "7E8" in out and ">" not in out
