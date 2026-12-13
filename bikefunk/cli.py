"""Kommandozeile – praktisch auf Linux-Rechnern ohne Bildschirm oder zum schnellen Testen."""

from __future__ import annotations

import argparse
import time

from .elm327 import ELM327, NoData
from .obd import OBD, PIDS
from .simulator import SimulatorTransport
from .transport import SerialTransport, TcpTransport, list_serial_ports


def _open(args) -> tuple[ELM327, OBD]:
    if args.port == "sim":
        t = SimulatorTransport()
    elif ":" in args.port and not args.port.upper().startswith("COM"):
        host, _, port = args.port.partition(":")
        t = TcpTransport(host, int(port))
    else:
        t = SerialTransport(args.port, args.baud)
    elm = ELM327(t, print if args.verbose else None)
    info = elm.initialize()
    print(f"Verbunden: {info.version} · {info.protocol_name}")
    return elm, OBD(elm)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="bikefunk", description="BikeFunk – OBD2-Motorrad-Diagnose (ELM327)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports", help="serielle Anschlüsse auflisten")
    for name, hlp in (("scan", "FIN, Status und Fehlerspeicher lesen"), ("live", "Live-Daten anzeigen"), ("clear", "Fehlerspeicher löschen")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("port", help="z. B. /dev/cu.usbserial-1, COM3, /dev/ttyUSB0, 192.168.0.10:35000 oder 'sim'")
        p.add_argument("--baud", type=int, default=38400)
        p.add_argument("-v", "--verbose", action="store_true", help="Adapter-Kommunikation anzeigen")
    args = ap.parse_args(argv)

    if args.cmd == "ports":
        for dev, desc in list_serial_ports():
            print(f"{dev:30} {desc}")
        return 0

    elm, obd = _open(args)
    try:
        if args.cmd == "scan":
            print("FIN:", obd.read_vin() or "–")
            print("Bordspannung:", elm.battery_voltage())
            try:
                st = obd.read_status()
                print(f"Motorkontrollleuchte: {'AN' if st.mil_on else 'aus'} ({st.dtc_count} Fehler)")
            except NoData:
                pass
            dtcs = obd.read_dtcs(0x03) + obd.read_dtcs(0x07) + obd.read_dtcs(0x0A)
            for d in dtcs:
                print(f"  {d.code}  [{d.kind}]  {d.description}")
            if not dtcs:
                print("Keine Fehler gespeichert.")
        elif args.cmd == "clear":
            if input("Fehlerspeicher löschen? Zündung an, Motor aus. [j/N] ").strip().lower() == "j":
                obd.clear_dtcs()
                print("Gelöscht.")
        elif args.cmd == "live":
            pids = [p for p in sorted(obd.supported_pids()) if p in PIDS]
            print("Strg+C zum Beenden")
            while True:
                parts = []
                for p in pids:
                    try:
                        r = obd.read_pid(p)
                        parts.append(f"{r.name}: {r.text} {r.unit}")
                    except NoData:
                        pass
                print(" | ".join(parts))
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        elm.close()
    return 0
