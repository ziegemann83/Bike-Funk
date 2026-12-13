"""Kommandozeile – praktisch auf Linux-Rechnern ohne Bildschirm oder zum schnellen Testen."""

from __future__ import annotations

import argparse
import time

from .backup import save_backup, verify_backup
from .elm327 import ELM327, NoData
from .explorer import Ecu, Explorer
from .obd import OBD, PIDS
from .simulator import SimulatorTransport
from .transport import SerialTransport, TcpTransport, list_serial_ports


def _int(text: str) -> int:
    """Nimmt Dezimal oder Hex (0x…) an."""
    return int(text, 0)


def _canid(text: str) -> int:
    """CAN-Adressen sind immer hexadezimal, z. B. 7E0 oder 0x710."""
    return int(text, 16)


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
    for name, hlp in (
        ("scan", "FIN, Status und Fehlerspeicher lesen"),
        ("live", "Live-Daten anzeigen"),
        ("clear", "Fehlerspeicher löschen"),
        ("ecus", "Steuergeräte suchen (Motor, ABS, Cockpit …)"),
    ):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("port", help="z. B. /dev/cu.usbserial-1, COM3, /dev/ttyUSB0, 192.168.0.10:35000 oder 'sim'")
        p.add_argument("--baud", type=int, default=38400)
        p.add_argument("-v", "--verbose", action="store_true", help="Adapter-Kommunikation anzeigen")

    rm = sub.add_parser("readmem", help="Speicher eines Steuergeräts NUR LESEND auslesen und sichern")
    rm.add_argument("port", help="Adapter-Port oder 'sim'")
    rm.add_argument("ecu", help="Steuergerät als CAN-Sendeadresse, z. B. 7E0 (Motor) oder 710 (ABS)")
    rm.add_argument("start", help="Startadresse, z. B. 0x140000")
    rm.add_argument("length", help="Länge in Bytes, z. B. 0x400 oder 1024")
    rm.add_argument("-o", "--out", help="Sicherung hierhin schreiben (.bin + .json mit Prüfsumme)")
    rm.add_argument("--rx", help="Antwortadresse, falls nicht Sendeadresse+8")
    rm.add_argument("--chunk", type=lambda s: int(s, 0), default=0x40, help="Bytes je Anfrage (Standard 64)")
    rm.add_argument("--baud", type=int, default=38400)
    rm.add_argument("-v", "--verbose", action="store_true", help="Adapter-Kommunikation anzeigen")
    args = ap.parse_args(argv)

    if args.cmd == "ports":
        for dev, desc in list_serial_ports():
            print(f"{dev:30} {desc}")
        return 0

    elm, obd = _open(args)
    try:
        if args.cmd == "ecus":
            Explorer(elm, print).scan()
        elif args.cmd == "readmem":
            tx = _canid(args.ecu)
            ecu = Ecu(tx, _canid(args.rx) if args.rx else tx + 8, "")
            ex = Explorer(elm, print)
            data = ex.read_memory(ecu, _int(args.start), _int(args.length), chunk=args.chunk)
            if data and args.out:
                bk = save_backup(args.out, data, ecu=f"{tx:03X}", start=_int(args.start),
                                 note="BikeFunk readmem")
                print(f"Gesichert: {bk.path}  (+ {bk.sidecar.name})")
                ok, msg = verify_backup(bk.path)
                print(("✓ " if ok else "✗ ") + msg)
            elif data:
                print("Tipp: mit -o datei.bin speichern, um eine Sicherung mit Prüfsumme anzulegen.")
        elif args.cmd == "scan":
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
