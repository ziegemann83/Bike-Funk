"""Grafische Oberfläche (Qt / PySide6) – läuft auf macOS, Windows und Linux."""

from __future__ import annotations

import os
import sys
from datetime import datetime

from collections import deque

from PySide6.QtCore import QObject, QPointF, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen


def _asset(name: str) -> str:
    """Pfad zu einer mitgelieferten Datei – funktioniert im Dev-Betrieb und in der
    gepackten App (PyInstaller legt Daten unter sys._MEIPASS ab)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = os.path.join(base, "assets", name)
        if os.path.exists(p):
            return p
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", name)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QSplitter,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .capture import parse_capture, report
from .garage import Garage
from .health import BatteryVerdict, CsvLogger, battery_verdict, parse_voltage
from .elm327 import ELM327, NoData
from .explorer import Ecu, Explorer, UnsafeRequest, check_safe
from .obd import OBD, PIDS
from .simulator import SimulatorTransport
from .transport import SerialTransport, TcpTransport, TransportTimeout, list_serial_ports

SIMULATOR = "__sim__"
WIFI = "__wifi__"
BLE_PREFIX = "ble:"  # gefolgt von der Geräteadresse
LIVE_ORDER = [0x0C, 0x0D, 0x11, 0x05, 0x5C, 0x0F, 0x04, 0x0B, 0x0E, 0x10, 0x42, 0x2F, 0x33, 0x46, 0x1F, 0x21]


class Worker(QObject):
    """Erledigt die gesamte Kommunikation im Hintergrund-Thread, damit die Oberfläche flüssig bleibt."""

    log = Signal(str)
    connected = Signal(dict)
    disconnected = Signal()
    failed = Signal(str)
    readings = Signal(list)
    dtcs = Signal(list)
    cleared = Signal()
    status = Signal(object)
    explore_out = Signal(str)
    explore_ecus = Signal(list)
    explore_progress = Signal(int, int)
    explore_done = Signal()
    explore_capture = Signal(object)
    explore_ident = Signal(str, dict)
    extras = Signal(dict)
    battery = Signal(object)
    ble_found = Signal(list)
    update_available = Signal(dict)
    update_none = Signal()
    update_error = Signal(str)
    update_downloaded = Signal(str)
    update_installed = Signal(str)

    def __init__(self):
        super().__init__()
        self.elm: ELM327 | None = None
        self.obd: OBD | None = None

    def _ts_log(self, msg: str) -> None:
        self.log.emit(f"{datetime.now():%H:%M:%S.%f}"[:-3] + "  " + msg)

    @Slot(dict)
    def connect_adapter(self, cfg: dict) -> None:
        try:
            if cfg["port"] == SIMULATOR:
                transport = SimulatorTransport()
            elif cfg["port"] == WIFI:
                host, _, port = cfg["wifi"].partition(":")
                transport = TcpTransport(host or "192.168.0.10", int(port or 35000))
            elif str(cfg["port"]).startswith(BLE_PREFIX):
                from .ble import BleTransport
                transport = BleTransport(cfg["port"][len(BLE_PREFIX):])
            else:
                transport = SerialTransport(cfg["port"], cfg["baud"])
            self.elm = ELM327(transport, self._ts_log)
            info = self.elm.initialize()
            self.obd = OBD(self.elm)
            supported = self.obd.supported_pids()
            result = {
                "is_sim": isinstance(transport, SimulatorTransport),
                "version": info.version,
                "protocol": info.protocol_name,
                "vin": self.obd.read_vin() or "– (nicht übermittelt)",
                "voltage": self.elm.battery_voltage(),
                "supported": sorted(p for p in supported if p in PIDS),
                "status": None,
            }
            try:
                result["status"] = self.obd.read_status()
            except NoData:
                pass
            self.connected.emit(result)
        except Exception as exc:  # Fehler verständlich an die Oberfläche melden
            self._shutdown()
            self.failed.emit(f"Verbindung fehlgeschlagen: {exc}")

    @Slot(list)
    def poll(self, pids: list) -> None:
        if not self.obd:
            return
        out = []
        for pid in pids:
            try:
                out.append(self.obd.read_pid(pid))
            except NoData:
                continue
            except TransportTimeout:
                # Kein harter Fehler: Motorrad antwortet gerade nicht (Zündung aus?)
                # oder der Adapter hat einen Rahmen verschluckt. Diese Runde abbrechen,
                # die Oberfläche zählt die Aussetzer und hält sauber an.
                break
            except Exception as exc:
                self.failed.emit(f"Live-Daten unterbrochen: {exc}")
                break
        self.readings.emit(out)

    @Slot()
    def read_dtcs(self) -> None:
        if not self.obd:
            return
        try:
            found = []
            for mode in (0x03, 0x07, 0x0A):
                found += self.obd.read_dtcs(mode)
            extras = {"readiness": None, "freeze": None, "status": None}
            for key, fn in (
                ("status", self.obd.read_status),
                ("readiness", self.obd.read_readiness),
                ("freeze", lambda: self.obd.read_freeze_frame(LIVE_ORDER) if found else None),
            ):
                try:
                    extras[key] = fn()
                except (NoData, IndexError):
                    pass
            self.dtcs.emit(found)
            self.extras.emit(extras)
            if extras["status"] is not None:
                self.status.emit(extras["status"])
        except Exception as exc:
            self.failed.emit(f"Fehlerspeicher lesen fehlgeschlagen: {exc}")

    @Slot()
    def check_battery(self) -> None:
        if not self.obd:
            return
        try:
            volts = parse_voltage(self.elm.battery_voltage())
            try:
                running = self.obd.read_pid(0x0C).value > 400
            except NoData:
                running = False
            if volts is None:
                raise ValueError("Adapter liefert keine Spannung")
            self.battery.emit(battery_verdict(volts, running))
        except Exception as exc:
            self.failed.emit(f"Batteriecheck fehlgeschlagen: {exc}")

    @Slot(str)
    def sim_action(self, action: str) -> None:
        """Nur im Simulator: Fehler einbauen oder schwache Batterie simulieren."""
        t = self.elm.transport if self.elm else None
        if not isinstance(t, SimulatorTransport):
            return
        if action == "fault":
            import random

            t.inject_fault(*random.choice([(0x03, 0x01), (0x01, 0x17), (0x05, 0x06), (0x01, 0x23), (0x03, 0x35)]))
        elif action == "battery_on":
            t.weak_battery = True
        elif action == "battery_off":
            t.weak_battery = False
        self.read_dtcs()

    @Slot()
    def clear_dtcs(self) -> None:
        if not self.obd:
            return
        try:
            self.obd.clear_dtcs()
            self.cleared.emit()
            try:
                self.status.emit(self.obd.read_status())
            except NoData:
                self.status.emit(None)
        except Exception as exc:
            self.failed.emit(f"Löschen fehlgeschlagen: {exc}")

    @Slot(dict)
    def explore(self, job: dict) -> None:
        """Testmodus-Aufgaben: nur lesende Anfragen, danach wird der Adapter zurückgestellt."""
        if not self.elm:
            return
        ex = Explorer(self.elm, self.explore_out.emit)
        try:
            op = job["op"]
            if op == "monitor":
                ex.monitor(job.get("seconds", 10))
                if ex.last_capture and ex.last_capture.frames:
                    self.explore_capture.emit(ex.last_capture)
            elif op == "scan":
                self.explore_ecus.emit(ex.scan(progress=self.explore_progress.emit))
            elif op == "autoscan":
                scan = ex.auto_scan(progress=self.explore_progress.emit)
                self.explore_ecus.emit([a.ecu for a in scan.ecus])
            elif op == "identify":
                ident = ex.identify(job["ecu"])
                self.explore_ident.emit(job["ecu"].label, {f"{k:04X}": v for k, v in ident.items()})
            elif op == "dtcs":
                ex.read_dtcs(job["ecu"])
            elif op == "probe":
                ex.probe_dtcs(job["ecu"])
            elif op == "extended":
                ex.read_dtcs_extended(job["ecu"])
            elif op == "deep":
                ex.deep_probe_dtcs(job["ecu"])
            elif op == "custom":
                ex.custom(job["ecu"], job["request"])
        except UnsafeRequest as exc:
            self.explore_out.emit("GESPERRT: " + str(exc))
        except Exception as exc:
            self.explore_out.emit(f"Fehler: {exc}")
        finally:
            ex.restore()
            self.explore_out.emit("")
            self.explore_done.emit()

    @Slot(bool)
    def check_update(self, quiet: bool = False) -> None:
        """Prüft im Hintergrund, ob eine neuere Version vorliegt."""
        try:
            from . import updater
            info = updater.check(token=updater.read_token())
            if info:
                self.update_available.emit(info)
            elif not quiet:
                self.update_none.emit()
        except Exception as exc:
            if not quiet:
                self.update_error.emit(str(exc))

    @Slot(dict)
    def download_update(self, asset: dict) -> None:
        """Lädt und entpackt das Update (ohne Quarantäne)."""
        try:
            from . import updater
            out = updater.download_and_extract(asset, token=updater.read_token())
            installed = None
            try:
                installed = updater.install_in_place(out)
            except Exception:
                installed = None  # Fallback: Ordner bleibt liegen, Nutzer verschiebt selbst
            if installed:
                self.update_installed.emit(str(installed))
            else:
                self.update_downloaded.emit(str(out))
        except Exception as exc:
            self.update_error.emit(f"Download fehlgeschlagen: {exc}")

    @Slot()
    def scan_ble(self) -> None:
        """Sucht BLE-Adapter in der Umgebung (läuft im Worker-Thread)."""
        try:
            from .ble import scan_ble as _scan
            self.ble_found.emit(_scan())
        except Exception as exc:
            self.failed.emit(f"Bluetooth-Suche fehlgeschlagen: {exc}")

    @Slot()
    def disconnect_adapter(self) -> None:
        self._shutdown()
        self.disconnected.emit()

    def _shutdown(self) -> None:
        if self.elm:
            self.elm.close()
        self.elm = self.obd = None


def _short(v: float) -> str:
    return f"{v:.0f}" if abs(v) >= 100 or v == int(v) else f"{v:.1f}"


class Sparkline(QWidget):
    """Kleiner Verlauf der letzten Werte (ohne Achsen), mit Min/Max-Beschriftung."""

    def __init__(self, size: int = 90):
        super().__init__()
        self.values: deque[float] = deque(maxlen=size)
        self.setMinimumHeight(38)
        self.setMaximumHeight(38)

    def add(self, value: float) -> None:
        self.values.append(value)
        self.update()

    def paintEvent(self, _event) -> None:
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        lo, hi = min(self.values), max(self.values)
        span = (hi - lo) or 1.0
        step = w / (self.values.maxlen - 1)
        x0 = w - step * (len(self.values) - 1)
        pts = [QPointF(x0 + i * step, h - 3 - (v - lo) / span * (h - 6)) for i, v in enumerate(self.values)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), h)
        area.lineTo(pts[0].x(), h)
        area.closeSubpath()
        p.fillPath(area, QColor(31, 111, 235, 28))
        p.setPen(QPen(QColor("#1f6feb"), 1.6))
        p.drawPath(line)
        p.setPen(QColor("#9ca3af"))
        f = p.font()
        f.setPointSize(8)
        p.setFont(f)
        p.drawText(2, 10, _short(hi))
        p.drawText(2, h - 2, _short(lo))
        p.end()


class Gauge(QFrame):
    def __init__(self, name: str, unit: str):
        super().__init__()
        self.setObjectName("gauge")
        lay = QVBoxLayout(self)
        title = QLabel(name)
        title.setObjectName("gaugeTitle")
        row = QHBoxLayout()
        self.value = QLabel("–")
        self.value.setObjectName("gaugeValue")
        unit_lbl = QLabel(unit)
        unit_lbl.setObjectName("gaugeUnit")
        row.addWidget(self.value)
        row.addWidget(unit_lbl, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addStretch()
        self.spark = Sparkline()
        lay.addWidget(title)
        lay.addLayout(row)
        lay.addWidget(self.spark)

    def show_reading(self, text: str, value: float) -> None:
        self.value.setText(text)
        self.spark.add(round(value, 2))


class MainWindow(QMainWindow):
    req_connect = Signal(dict)
    req_disconnect = Signal()
    req_poll = Signal(list)
    req_dtcs = Signal()
    req_clear = Signal()
    req_explore = Signal(dict)
    req_battery = Signal()
    req_sim = Signal(str)
    req_ble_scan = Signal()
    req_update_check = Signal(bool)
    req_update_download = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"BikeFunk {__version__} – OBD2")
        self.resize(1120, 760)
        self.supported: list[int] = []
        self.gauges: dict[int, Gauge] = {}
        self.polling = False
        self.busy = False
        self._live_misses = 0
        self.garage = Garage()
        self.vehicle_key: str | None = None
        self.csv_logger: CsvLogger | None = None
        self.last_extras: dict = {}
        self.last_dtcs: list = []

        self.thread = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.req_connect.connect(self.worker.connect_adapter)
        self.req_disconnect.connect(self.worker.disconnect_adapter)
        self.req_poll.connect(self.worker.poll)
        self.req_dtcs.connect(self.worker.read_dtcs)
        self.req_clear.connect(self.worker.clear_dtcs)
        self.worker.log.connect(self._append_log)
        self.worker.connected.connect(self._on_connected)
        self.worker.disconnected.connect(self._on_disconnected)
        self.worker.failed.connect(self._on_failed)
        self.worker.readings.connect(self._on_readings)
        self.worker.dtcs.connect(self._on_dtcs)
        self.worker.cleared.connect(self._on_cleared)
        self.worker.status.connect(self._show_status)
        self.req_explore.connect(self.worker.explore)
        self.worker.explore_out.connect(self._explore_print)
        self.worker.explore_ecus.connect(self._on_ecus)
        self.worker.explore_progress.connect(self._on_progress)
        self.worker.explore_done.connect(self._on_explore_done)
        self.worker.explore_capture.connect(self._on_capture)
        self.worker.explore_ident.connect(self._on_ident)
        self.worker.extras.connect(self._on_extras)
        self.worker.battery.connect(self._on_battery)
        self.req_battery.connect(self.worker.check_battery)
        self.req_sim.connect(self.worker.sim_action)
        self.req_ble_scan.connect(self.worker.scan_ble)
        self.worker.ble_found.connect(self._on_ble_found)
        self.req_update_check.connect(self.worker.check_update)
        self.req_update_download.connect(self.worker.download_update)
        self.worker.update_available.connect(self._on_update_available)
        self.worker.update_none.connect(self._on_update_none)
        self.worker.update_error.connect(self._on_update_error)
        self.worker.update_downloaded.connect(self._on_update_downloaded)
        self.worker.update_installed.connect(self._on_update_installed)
        self.thread.start()

        self.timer = QTimer(self)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self._tick)

        central = QWidget()
        root = QVBoxLayout(central)
        root.addLayout(self._build_connection_bar())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_overview(), "Übersicht")
        self.tabs.addTab(self._build_live(), "Live-Daten")
        self.tabs.addTab(self._build_dtcs(), "Fehlerspeicher")
        self.tabs.addTab(self._build_explorer(), "Testmodus")
        self.tabs.addTab(self._build_garage(), "Garage")
        self.tabs.addTab(self._build_log(), "Protokoll")
        root.addWidget(self.tabs)
        self.setCentralWidget(central)
        self._set_connected(False)
        self._refresh_ports()
        self._build_menu()
        # Leiser Update-Check kurz nach dem Start (stört nicht, meldet nur bei neuer Version).
        QTimer.singleShot(2500, lambda: self.req_update_check.emit(True))

    # --- Aufbau ----------------------------------------------------------------
    def _build_connection_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        self.port_box = QComboBox()
        self.port_box.setMinimumWidth(320)
        self.port_box.currentIndexChanged.connect(self._port_changed)
        self.baud_box = QComboBox()
        for b in (38400, 9600, 115200, 230400, 500000):
            self.baud_box.addItem(str(b), b)
        self.wifi_edit = QLineEdit("192.168.0.10:35000")
        self.wifi_edit.setMaximumWidth(170)
        refresh = QPushButton("↻")
        refresh.setToolTip("Anschlüsse neu suchen")
        refresh.clicked.connect(self._refresh_ports)
        self.ble_btn = QPushButton("🔵 Bluetooth")
        self.ble_btn.setToolTip("Bluetooth-Adapter (BLE) suchen – für Stecker, die am Mac nicht als Port erscheinen")
        self.ble_btn.clicked.connect(self._scan_ble)
        self.connect_btn = QPushButton("Verbinden")
        self.connect_btn.setObjectName("primary")
        self.connect_btn.clicked.connect(self._toggle_connection)
        self.status_lbl = QLabel("Nicht verbunden")
        self.status_lbl.setObjectName("status")
        bar.addWidget(QLabel("Adapter:"))
        bar.addWidget(self.port_box)
        bar.addWidget(refresh)
        bar.addWidget(self.ble_btn)
        bar.addWidget(QLabel("Baud:"))
        bar.addWidget(self.baud_box)
        bar.addWidget(self.wifi_edit)
        bar.addWidget(self.connect_btn)
        bar.addStretch()
        bar.addWidget(self.status_lbl)
        return bar

    def _build_overview(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.mil_lbl = QLabel("Motorkontrollleuchte: –")
        self.mil_lbl.setObjectName("mil")
        self.mil_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.mil_lbl)
        form = QFormLayout()
        self.info = {k: QLabel("–") for k in ("vehicle", "vin", "protocol", "version", "voltage", "supported")}
        for k, label in (
            ("vehicle", "Fahrzeug (Garage)"),
            ("vin", "Fahrzeug-Ident-Nr. (FIN)"),
            ("protocol", "Protokoll"),
            ("version", "Adapter"),
            ("voltage", "Bordspannung (Adapter)"),
            ("supported", "Unterstützte Live-Werte"),
        ):
            self.info[k].setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(label + ":", self.info[k])
        lay.addLayout(form)

        row = QHBoxLayout()
        bat_box = QGroupBox("Batterie und Ladung")
        bl = QVBoxLayout(bat_box)
        self.bat_btn = QPushButton("Batterie prüfen")
        self.bat_btn.clicked.connect(self.req_battery.emit)
        self.bat_lbl = QLabel("Motor aus: Ruhespannung · Motor an: Ladespannung")
        self.bat_lbl.setObjectName("verdict")
        self.bat_lbl.setWordWrap(True)
        bl.addWidget(self.bat_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        bl.addWidget(self.bat_lbl)
        rdy_box = QGroupBox("Bereitschaftstests (Readiness)")
        rl = QVBoxLayout(rdy_box)
        self.ready_lbl = QLabel("–")
        self.ready_lbl.setWordWrap(True)
        rl.addWidget(self.ready_lbl)
        row.addWidget(bat_box, 1)
        row.addWidget(rdy_box, 1)
        lay.addLayout(row)

        self.sim_box = QGroupBox("Simulator")
        sl = QHBoxLayout(self.sim_box)
        fault_btn = QPushButton("Zufälligen Fehler einbauen")
        fault_btn.clicked.connect(lambda: self.req_sim.emit("fault"))
        self.weak_chk = QCheckBox("Schwache Batterie")
        self.weak_chk.toggled.connect(lambda on: self.req_sim.emit("battery_on" if on else "battery_off"))
        sl.addWidget(fault_btn)
        sl.addWidget(self.weak_chk)
        sl.addStretch()
        self.sim_box.setVisible(False)
        lay.addWidget(self.sim_box)

        hint = QLabel(
            "Tipp: Zündung einschalten, Seitenständer/Notaus so, dass das Steuergerät aktiv ist. "
            "Der Motor muss für Fehlerspeicher und FIN nicht laufen."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        lay.addWidget(hint)
        lay.addStretch()
        return w

    def _build_live(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.live_btn = QPushButton("Live-Daten starten")
        self.live_btn.clicked.connect(self._toggle_live)
        top.addWidget(self.live_btn)
        self.rec_btn = QPushButton("● Aufzeichnen (CSV) …")
        self.rec_btn.setCheckable(True)
        self.rec_btn.toggled.connect(self._toggle_recording)
        self.rec_lbl = QLabel("")
        self.rec_lbl.setObjectName("hint")
        top.addWidget(self.rec_btn)
        top.addWidget(self.rec_lbl)
        top.addStretch()
        lay.addLayout(top)
        self.gauge_grid = QGridLayout()
        lay.addLayout(self.gauge_grid)
        lay.addStretch()
        return w

    def _build_dtcs(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.read_btn = QPushButton("Fehlerspeicher lesen")
        self.read_btn.clicked.connect(self._read_dtcs)
        self.clear_btn = QPushButton("Fehler löschen …")
        self.clear_btn.setObjectName("danger")
        self.clear_btn.clicked.connect(self._clear_dtcs)
        self.export_btn = QPushButton("Bericht speichern …")
        self.export_btn.clicked.connect(self._export_report)
        self.copy_btn = QPushButton("Kopieren")
        self.copy_btn.setToolTip("Bericht in die Zwischenablage kopieren (zum Einfügen in WhatsApp, E-Mail, Forum …)")
        self.copy_btn.clicked.connect(self._copy_report)
        for b in (self.read_btn, self.clear_btn, self.export_btn, self.copy_btn):
            top.addWidget(b)
        top.addStretch()
        lay.addLayout(top)
        self.dtc_table = QTableWidget(0, 3)
        self.dtc_table.setHorizontalHeaderLabels(["Code", "Art", "Bedeutung"])
        self.dtc_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.dtc_table.verticalHeader().setVisible(False)
        self.dtc_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.dtc_table)
        self.dtc_summary = QLabel("Noch nicht gelesen.")
        lay.addWidget(self.dtc_summary)
        ff_box = QGroupBox("Freeze Frame – Werte im Moment, als der Fehler gespeichert wurde")
        fl = QVBoxLayout(ff_box)
        self.ff_lbl = QLabel("–")
        self.ff_lbl.setWordWrap(True)
        self.ff_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        fl.addWidget(self.ff_lbl)
        lay.addWidget(ff_box)
        return w

    def _build_explorer(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        info = QLabel(
            "🔒 Nur lesend: Mithören, Steuergeräte suchen, Identifikation und Fehlerspeicher abfragen. "
            "Löschen, Schreiben, Aktortests, Freischalten und Flashen sind gesperrt. "
            "Zündung an, Motor aus (zum Mithören darf er laufen)."
        )
        info.setWordWrap(True)
        info.setObjectName("safe")
        lay.addWidget(info)

        row1 = QHBoxLayout()
        self.mon_btn = QPushButton("CAN mithören (10 s)")
        self.mon_btn.clicked.connect(lambda: self._explore({"op": "monitor", "seconds": 10}))
        self.scan_btn = QPushButton("Steuergeräte suchen")
        self.scan_btn.clicked.connect(lambda: self._explore({"op": "scan"}))
        self.auto_btn = QPushButton("Auto-Scan (alle Steuergeräte)")
        self.auto_btn.setObjectName("primary")
        self.auto_btn.setToolTip("Sucht alle Steuergeräte und liest je Gerät Identifikation + Fehlerspeicher – als ein Bericht (nur lesend).")
        self.auto_btn.clicked.connect(lambda: self._explore({"op": "autoscan"}))
        self.scan_progress = QProgressBar()
        self.scan_progress.setMaximumWidth(220)
        self.scan_progress.setVisible(False)
        for x in (self.mon_btn, self.scan_btn, self.auto_btn, self.scan_progress):
            row1.addWidget(x)
        row1.addStretch()
        self.cap_save_btn = QPushButton("Mitschnitt speichern …")
        self.cap_save_btn.setEnabled(False)
        self.cap_save_btn.clicked.connect(self._save_capture)
        cap_load_btn = QPushButton("Mitschnitt laden …")
        cap_load_btn.setToolTip("BikeFunk-, candump- oder ELM327-Mitschnitt offline auswerten – auch ohne Adapter")
        cap_load_btn.clicked.connect(self._load_capture)
        row1.addWidget(self.cap_save_btn)
        row1.addWidget(cap_load_btn)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        self.ecu_box = QComboBox()
        self.ecu_box.setMinimumWidth(340)
        self.ecu_box.setPlaceholderText("erst „Steuergeräte suchen“")
        self.id_btn = QPushButton("Identifikation lesen")
        self.id_btn.clicked.connect(lambda: self._explore({"op": "identify"}, needs_ecu=True))
        self.udsdtc_btn = QPushButton("Fehlerspeicher lesen")
        self.udsdtc_btn.clicked.connect(lambda: self._explore({"op": "dtcs"}, needs_ecu=True))
        self.probe_btn = QPushButton("Fehler gründlich suchen")
        self.probe_btn.setToolTip(
            "Probiert für dieses Steuergerät viele Lese-Varianten durch (UDS 19, KWP 18/17/13) "
            "– gut für ABS/Cockpit, die ihre Fehler nicht über die Standard-Anfrage herausgeben. Nur lesend."
        )
        self.probe_btn.clicked.connect(lambda: self._explore({"op": "probe"}, needs_ecu=True))
        self.ext_btn = QPushButton("ABS-Fehler (erweiterte Sitzung) …")
        self.ext_btn.setToolTip(
            "Öffnet kurz die erweiterte Diagnosesitzung (10 03), um den Fehlerspeicher von "
            "ABS/Cockpit zu lesen, der sonst gesperrt ist. Nur lesen – nichts wird geschrieben "
            "oder gelöscht. Mit Warnhinweis."
        )
        self.ext_btn.clicked.connect(self._read_abs_extended)
        self.deep_btn = QPushButton("ABS tief prüfen …")
        self.deep_btn.setToolTip(
            "Letzter Leseversuch, wenn das ABS auf die erweiterte Sitzung gar nicht reagiert: "
            "probiert andere Adressierung (7DF), längeres Timing und Keepalive. Experimentell, nur lesend."
        )
        self.deep_btn.clicked.connect(self._deep_probe)
        row2.addWidget(QLabel("Steuergerät:"))
        for x in (self.ecu_box, self.id_btn, self.udsdtc_btn):
            row2.addWidget(x)
        row2.addStretch()
        lay.addLayout(row2)

        row2b = QHBoxLayout()
        for x in (self.probe_btn, self.ext_btn, self.deep_btn):
            row2b.addWidget(x)
        row2b.addStretch()
        lay.addLayout(row2b)

        row3 = QHBoxLayout()
        self.req_edit = QLineEdit()
        self.req_edit.setPlaceholderText("Eigene Anfrage in Hex, z. B. 22 F1 87  (nur lesende Dienste)")
        self.req_edit.returnPressed.connect(self._send_custom)
        self.send_btn = QPushButton("Senden")
        self.send_btn.clicked.connect(self._send_custom)
        row3.addWidget(self.req_edit)
        row3.addWidget(self.send_btn)
        lay.addLayout(row3)

        self.explore_view = QPlainTextEdit()
        self.explore_view.setReadOnly(True)
        self.explore_view.setFont(QFont("Menlo" if sys.platform == "darwin" else "Consolas" if sys.platform == "win32" else "Monospace", 11))
        lay.addWidget(self.explore_view)
        save = QPushButton("Ergebnisse speichern …")
        save.clicked.connect(self._save_explore)
        lay.addWidget(save, alignment=Qt.AlignmentFlag.AlignLeft)
        self.explore_buttons = [self.mon_btn, self.scan_btn, self.auto_btn, self.id_btn, self.udsdtc_btn, self.probe_btn, self.ext_btn, self.deep_btn, self.send_btn]
        return w

    def _explore(self, job: dict, needs_ecu: bool = False) -> None:
        if needs_ecu:
            ecu = self.ecu_box.currentData()
            if ecu is None:
                QMessageBox.information(self, "Testmodus", "Bitte zuerst „Steuergeräte suchen“.")
                return
            job["ecu"] = ecu
        self._stop_live()
        for b in self.explore_buttons:
            b.setEnabled(False)
        self.explore_view.appendPlainText(f"── {datetime.now():%H:%M:%S} ──")
        self.req_explore.emit(job)

    def _send_custom(self) -> None:
        text = self.req_edit.text().strip()
        if not text:
            return
        try:
            check_safe(bytes.fromhex(text.replace(" ", "")))
        except ValueError as exc:  # auch UnsafeRequest
            msg = str(exc) if isinstance(exc, UnsafeRequest) else "Bitte nur Hex-Bytes eingeben, z. B. 22 F1 87"
            QMessageBox.warning(self, "Testmodus", msg)
            return
        self._explore({"op": "custom", "request": text}, needs_ecu=True)

    def _read_abs_extended(self) -> None:
        ecu = self.ecu_box.currentData()
        if ecu is None:
            QMessageBox.information(self, "Testmodus", "Bitte zuerst „Steuergeräte suchen“.")
            return
        answer = QMessageBox.warning(
            self,
            "Erweiterte Sitzung öffnen?",
            f"Für {ecu.label} wird kurz die erweiterte Diagnosesitzung geöffnet (10 03), "
            "um den Fehlerspeicher zu lesen.\n\n"
            "• Es wird NUR gelesen – nichts geschrieben, gelöscht oder angesteuert.\n"
            "• Die Sitzung ändert kurz den Zustand des Steuergeräts: Bei manchen ABS kann "
            "dabei die ABS-Warnlampe angehen oder das ABS kurz inaktiv sein.\n"
            "• Die Sitzung läuft automatisch wieder auf Standard zurück.\n\n"
            "Am besten im Stand ausführen (nicht während der Fahrt). Fortfahren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._explore({"op": "extended", "ecu": ecu})

    def _deep_probe(self) -> None:
        ecu = self.ecu_box.currentData()
        if ecu is None:
            QMessageBox.information(self, "Testmodus", "Bitte zuerst „Steuergeräte suchen“.")
            return
        answer = QMessageBox.warning(
            self,
            "ABS tief prüfen?",
            f"Letzter Leseversuch für {ecu.label}, wenn die normale erweiterte Sitzung nicht "
            "antwortet. Es wird mit anderer Adressierung (7DF), längerem Timing und Keepalive "
            "gearbeitet und dabei kurz die erweiterte Sitzung (10 03) geöffnet.\n\n"
            "• Es wird NUR gelesen – nichts geschrieben, gelöscht oder angesteuert.\n"
            "• Wie bei der erweiterten Sitzung kann die ABS-Warnlampe kurz angehen.\n"
            "• Experimentell: kann etwas länger dauern.\n\n"
            "Am besten im Stand ausführen. Fortfahren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._explore({"op": "deep", "ecu": ecu})

    @Slot(str)
    def _explore_print(self, text: str) -> None:
        self.explore_view.appendPlainText(text)

    @Slot(str, dict)
    def _on_ident(self, label: str, ident: dict) -> None:
        if self.vehicle_key and ident:
            self.garage.record_ident(self.vehicle_key, label, ident)
            self._refresh_garage(select=self.vehicle_key)

    @Slot(list)
    def _on_ecus(self, ecus: list) -> None:
        if self.vehicle_key and ecus:
            self.garage.record_ecus(self.vehicle_key, [e.label for e in ecus])
            self._refresh_garage(select=self.vehicle_key)
        self.ecu_box.clear()
        for e in ecus:
            self.ecu_box.addItem(e.label, e)

    @Slot(int, int)
    def _on_progress(self, n: int, total: int) -> None:
        self.scan_progress.setVisible(True)
        self.scan_progress.setMaximum(total)
        self.scan_progress.setValue(n)

    @Slot()
    def _on_explore_done(self) -> None:
        self.scan_progress.setVisible(False)
        connected = self.connect_btn.text() == "Trennen"
        for b in self.explore_buttons:
            b.setEnabled(connected)

    @Slot(object)
    def _on_capture(self, cap) -> None:
        self.capture = cap
        self.cap_save_btn.setEnabled(True)

    def _save_capture(self) -> None:
        cap = getattr(self, "capture", None)
        if not cap:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Mitschnitt speichern", f"mitschnitt-{datetime.now():%Y%m%d-%H%M}.log", "Mitschnitt (*.log *.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(cap.to_text())
            self.explore_view.appendPlainText(f"Mitschnitt gespeichert: {path}")

    def _load_capture(self, path: str | None = None) -> None:
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, "Mitschnitt laden", "", "Mitschnitte (*.log *.txt *.candump *.asc);;Alle Dateien (*)"
            )
        if not path:
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                cap = parse_capture(f.read(), path.replace("\\", "/").rsplit("/", 1)[-1])
        except OSError as exc:
            QMessageBox.warning(self, "Mitschnitt laden", f"Datei konnte nicht gelesen werden: {exc}")
            return
        self.tabs.setCurrentWidget(self.explore_view.parentWidget())
        self.explore_view.appendPlainText(f"── {datetime.now():%H:%M:%S} · offline ──")
        for line in report(cap):
            self.explore_view.appendPlainText(line)
        self.explore_view.appendPlainText("")
        if cap.frames:
            self._on_capture(cap)

    def _save_explore(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Ergebnisse speichern", f"testmodus-{datetime.now():%Y%m%d-%H%M}.txt", "Text (*.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.explore_view.toPlainText())

    def _build_garage(self) -> QWidget:
        split = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("Fahrzeuge"))
        self.garage_list = QListWidget()
        self.garage_list.currentItemChanged.connect(lambda *_: self._show_vehicle())
        ll.addWidget(self.garage_list)
        del_btn = QPushButton("Fahrzeug entfernen …")
        del_btn.setObjectName("danger")
        del_btn.clicked.connect(self._remove_vehicle)
        ll.addWidget(del_btn)

        right = QWidget()
        rl = QVBoxLayout(right)
        name_row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Name, z. B. „Meine 525 DSX“")
        name_btn = QPushButton("Umbenennen")
        name_btn.clicked.connect(self._rename_vehicle)
        self.name_edit.returnPressed.connect(self._rename_vehicle)
        name_row.addWidget(self.name_edit)
        name_row.addWidget(name_btn)
        rl.addLayout(name_row)
        self.vehicle_lbl = QLabel("Noch keine Fahrzeuge – einfach verbinden, dann landet das Motorrad hier.")
        self.vehicle_lbl.setWordWrap(True)
        self.vehicle_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rl.addWidget(self.vehicle_lbl)
        rl.addWidget(QLabel("Notizen (z. B. Wartung, Umbauten, was getestet wurde):"))
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(70)
        self.notes_edit.textChanged.connect(self._save_notes)
        rl.addWidget(self.notes_edit)
        rl.addWidget(QLabel("Verlauf:"))
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(["Zeit", "Warnlampe", "Batterie/Spannung", "Fehlercodes"])
        self.history_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        rl.addWidget(self.history_table)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([260, 740])
        self._refresh_garage()
        return split

    def _refresh_garage(self, select: str | None = None) -> None:
        current = select or (self.garage_list.currentItem().data(Qt.ItemDataRole.UserRole)
                             if self.garage_list.currentItem() else None)
        self.garage_list.blockSignals(True)
        self.garage_list.clear()
        for key in sorted(self.garage.vehicles, key=lambda k: self.garage.vehicles[k].get("last_seen", ""), reverse=True):
            item = QListWidgetItem(self.garage.display_name(key))
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.garage_list.addItem(item)
            if key == current:
                self.garage_list.setCurrentItem(item)
        if self.garage_list.currentItem() is None and self.garage_list.count():
            self.garage_list.setCurrentRow(0)
        self.garage_list.blockSignals(False)
        self._show_vehicle()

    def _selected_vehicle(self) -> str | None:
        item = self.garage_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _show_vehicle(self) -> None:
        key = self._selected_vehicle()
        if not key:
            self.history_table.setRowCount(0)
            return
        v = self.garage.vehicles[key]
        self.name_edit.setText(v.get("name", ""))
        self.notes_edit.blockSignals(True)
        self.notes_edit.setPlainText(v.get("notes", ""))
        self.notes_edit.blockSignals(False)
        ecus = "".join(
            f"<br>&nbsp;&nbsp;• {label}" + "".join(f"<br>&nbsp;&nbsp;&nbsp;&nbsp;{k}: {val}" for k, val in ident.items())
            for label, ident in v.get("ecus", {}).items()
        ) or " – (Testmodus → Steuergeräte suchen)"
        self.vehicle_lbl.setText(
            f"<b>FIN:</b> {v.get('vin') or '–'}<br><b>Protokoll:</b> {v.get('protocol', '–')}"
            f"<br><b>Zuerst gesehen:</b> {v.get('first_seen', '–').replace('T', ' ')}"
            f" · <b>zuletzt:</b> {v.get('last_seen', '–').replace('T', ' ')}"
            f"<br><b>Bestätigte Live-Werte:</b> {', '.join(v.get('supported', [])) or '–'}"
            f"<br><b>Steuergeräte:</b>{ecus}"
        )
        hist = self.garage.history(key)
        self.history_table.setRowCount(len(hist))
        for row, h in enumerate(hist):
            mil = "–" if h.get("mil") is None else ("AN" if h["mil"] else "aus")
            codes = ", ".join(d["code"] for d in h.get("dtcs", [])) if "dtcs" in h else ""
            if "dtcs" in h and not codes:
                codes = "keine ✓"
            cells = (h["time"].replace("T", " "), mil, h.get("battery") or h.get("voltage", ""), codes)
            for col, text in enumerate(cells):
                self.history_table.setItem(row, col, QTableWidgetItem(text))
        self.history_table.resizeColumnsToContents()

    def _rename_vehicle(self) -> None:
        key = self._selected_vehicle()
        if key:
            self.garage.rename(key, self.name_edit.text())
            if key == self.vehicle_key:
                self.info["vehicle"].setText(self.garage.display_name(key))
            self._refresh_garage(select=key)

    def _save_notes(self) -> None:
        key = self._selected_vehicle()
        if key:
            self.garage.set_notes(key, self.notes_edit.toPlainText())

    def _remove_vehicle(self) -> None:
        key = self._selected_vehicle()
        if not key:
            return
        answer = QMessageBox.question(
            self, "Fahrzeug entfernen",
            f"„{self.garage.display_name(key)}“ mit allen Verlaufseinträgen aus der Garage entfernen?\n"
            "Das lässt sich nicht rückgängig machen.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.garage.remove_vehicle(key)
            if key == self.vehicle_key:
                self.vehicle_key = None
            self._refresh_garage()

    def _build_log(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Menlo" if sys.platform == "darwin" else "Consolas" if sys.platform == "win32" else "Monospace", 11))
        self.log_view.setMaximumBlockCount(5000)
        lay.addWidget(self.log_view)
        save = QPushButton("Protokoll speichern …")
        save.clicked.connect(self._save_log)
        lay.addWidget(save, alignment=Qt.AlignmentFlag.AlignLeft)
        return w

    # --- Verbindung --------------------------------------------------------------
    def _refresh_ports(self) -> None:
        current = self.port_box.currentData()
        self.port_box.blockSignals(True)
        self.port_box.clear()
        for dev, desc in list_serial_ports():
            self.port_box.addItem(f"{dev}  –  {desc}" if desc and desc != "n/a" else dev, dev)
        self.port_box.addItem("WLAN-Adapter (TCP)", WIFI)
        self.port_box.addItem("Simulator (Demo-Motorrad)", SIMULATOR)
        idx = self.port_box.findData(current)
        self.port_box.setCurrentIndex(idx if idx >= 0 else 0)
        self.port_box.blockSignals(False)
        self._port_changed()

    def _port_changed(self) -> None:
        data = self.port_box.currentData()
        self.wifi_edit.setVisible(data == WIFI)
        is_ble = isinstance(data, str) and data.startswith(BLE_PREFIX)
        self.baud_box.setEnabled(data not in (WIFI, SIMULATOR) and not is_ble)

    def _scan_ble(self) -> None:
        self.ble_btn.setEnabled(False)
        self.status_lbl.setText("Bluetooth-Suche läuft … (ca. 6 s)")
        self._append_log("Bluetooth (BLE) wird gesucht …")
        self.req_ble_scan.emit()

    @Slot(list)
    def _on_ble_found(self, devices: list) -> None:
        self.ble_btn.setEnabled(True)
        added = 0
        for addr, name in devices:
            data = BLE_PREFIX + addr
            if self.port_box.findData(data) < 0:
                self.port_box.insertItem(0, f"🔵 {name}", data)
                added += 1
        if added:
            self.port_box.setCurrentIndex(0)
            self.status_lbl.setText(f"{added} Bluetooth-Gerät(e) gefunden – auswählen und „Verbinden“")
        else:
            self.status_lbl.setText("Kein Bluetooth-Gerät gefunden (Adapter mit Strom versorgt?)")
        self._append_log(f"Bluetooth-Suche fertig: {len(devices)} Gerät(e).")
        self._port_changed()

    # --- Menü & Updates ----------------------------------------------------------
    def _build_menu(self) -> None:
        bar = self.menuBar()
        hilfe = bar.addMenu("Hilfe")
        act_update = hilfe.addAction("Nach Updates suchen …")
        act_update.triggered.connect(lambda: self.req_update_check.emit(False))
        act_token = hilfe.addAction("GitHub-Token hinterlegen …")
        act_token.triggered.connect(self._set_token)
        act_models = hilfe.addAction("Motorrad-Modelle & Diagnose-Info …")
        act_models.triggered.connect(self._show_models)
        act_about = hilfe.addAction("Über BikeFunk")
        act_about.triggered.connect(self._show_about)

    def _set_token(self) -> None:
        from . import updater
        from PySide6.QtWidgets import QInputDialog, QLineEdit
        current = updater.read_token() or ""
        hint = (
            "Weil dein Repository privat ist, braucht die Update-Prüfung einen "
            "GitHub-Token mit Lesezugriff (Fine-grained Token → Contents: Read).\n\n"
            "Der Token wird nur lokal gespeichert in:\n"
            f"{updater.token_file()}\n\n"
            "Token hier einfügen (leer lassen zum Entfernen):")
        text, ok = QInputDialog.getText(
            self, "GitHub-Token hinterlegen", hint, QLineEdit.EchoMode.Password, current)
        if not ok:
            return
        updater.save_token(text)
        if text.strip():
            QMessageBox.information(self, "Token gespeichert",
                                    "Token gespeichert. Prüfe jetzt über »Nach Updates suchen«.")
        else:
            QMessageBox.information(self, "Token entfernt", "Der Token wurde entfernt.")

    def _show_models(self) -> None:
        from . import models
        dlg = QDialog(self)
        dlg.setWindowTitle("Motorrad-Modelle & Diagnose-Info")
        dlg.resize(640, 560)
        lay = QVBoxLayout(dlg)

        intro = QLabel(
            "Nicht jedes Motorrad lässt sich mit einem OBD-Adapter auslesen. "
            "Hier steht ehrlich, was bei welchem Modell geht:")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        lines = []
        for m in models.MODELS:
            lines.append(f"{m.brand} {m.model}  ({m.years})")
            lines.append(f"  Kraftstoff:  {m.fuel}")
            lines.append(f"  Diagnose:    {m.diagnosis}")
            lines.append(f"  {m.note}")
            lines.append("")
        txt.setPlainText("\n".join(lines))
        lay.addWidget(txt, 1)

        box = QGroupBox("Honda Blink-Code entschlüsseln (PGM-FI, z. B. Transalp XL700V)")
        row = QHBoxLayout(box)
        row.addWidget(QLabel("Code (lange Blinks ×10 + kurze):"))
        spin = QSpinBox()
        spin.setRange(1, 99)
        row.addWidget(spin)
        result = QLabel("–")
        result.setWordWrap(True)
        result.setObjectName("monoValue")

        def _lookup() -> None:
            result.setText(models.decode_honda_blink(spin.value()))

        btn = QPushButton("Nachschlagen")
        btn.clicked.connect(_lookup)
        spin.valueChanged.connect(lambda _=0: _lookup())
        row.addWidget(btn)
        row.addWidget(result, 1)
        lay.addWidget(box)
        _lookup()

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject)
        bb.accepted.connect(dlg.accept)
        lay.addWidget(bb)
        dlg.exec()

    def _show_about(self) -> None:
        QMessageBox.information(
            self, "Über BikeFunk",
            f"BikeFunk {__version__}\n\nOBD2-Diagnose fürs Motorrad (Voge & Co.)\n"
            "über ELM327 – USB, Bluetooth (klassisch & BLE) oder WLAN.\n\n"
            "Läuft auf macOS, Windows und Linux. MIT-Lizenz.",
        )

    @Slot(dict)
    def _on_update_available(self, info: dict) -> None:
        from . import updater
        notes = info.get("notes", "")
        if len(notes) > 400:
            notes = notes[:400] + " …"
        box = QMessageBox(self)
        box.setWindowTitle("Update verfügbar")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"Neue Version <b>{info['version']}</b> ist verfügbar "
                    f"(installiert: {__version__}).")
        if notes:
            box.setInformativeText(notes)
        asset = updater.asset_for_platform(info.get("assets", []))
        dl = box.addButton("Herunterladen", QMessageBox.ButtonRole.AcceptRole) if asset else None
        page = box.addButton("Zur Download-Seite", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Später", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if dl is not None and clicked is dl:
            self.status_lbl.setText(f"Update {info['version']} wird geladen …")
            self._append_log(f"Update {info['version']} wird heruntergeladen …")
            self.req_update_download.emit(asset)
        elif clicked is page:
            import webbrowser
            webbrowser.open(info.get("url", f"https://github.com/{updater.REPO}/releases/latest"))

    @Slot()
    def _on_update_none(self) -> None:
        QMessageBox.information(self, "Kein Update",
                               f"BikeFunk {__version__} ist bereits aktuell.")

    @Slot(str)
    def _on_update_error(self, msg: str) -> None:
        self._append_log(f"Update-Prüfung: {msg}")
        QMessageBox.warning(self, "Update", f"Update-Prüfung nicht möglich:\n{msg}")

    @Slot(str)
    def _on_update_downloaded(self, path: str) -> None:
        from . import updater
        self.status_lbl.setText("Update heruntergeladen")
        updater.reveal(path)
        QMessageBox.information(
            self, "Update heruntergeladen",
            f"Die neue Version liegt hier:\n{path}\n\n"
            "Sie ist ohne Sperre startklar. Beende BikeFunk und starte die neue "
            "App aus diesem Ordner (die alte kannst du danach löschen).",
        )

    @Slot(str)
    def _on_update_installed(self, path: str) -> None:
        from . import updater
        from PySide6.QtWidgets import QApplication
        QMessageBox.information(
            self, "Update installiert",
            "Das Update wurde installiert. BikeFunk startet jetzt mit der neuen "
            "Version neu.",
        )
        updater.relaunch(path)
        QApplication.quit()

    def _toggle_connection(self) -> None:
        if self.connect_btn.text() == "Trennen":
            self._stop_live()
            self.req_disconnect.emit()
            return
        self.connect_btn.setEnabled(False)
        self.status_lbl.setText("Verbinde … (Protokollsuche kann bis zu 20 s dauern)")
        self.req_connect.emit(
            {"port": self.port_box.currentData(), "baud": self.baud_box.currentData(), "wifi": self.wifi_edit.text()}
        )

    def _set_connected(self, on: bool) -> None:
        self.connect_btn.setEnabled(True)
        self.connect_btn.setText("Trennen" if on else "Verbinden")
        for wdg in (self.port_box, self.baud_box, self.wifi_edit, self.ble_btn):
            wdg.setEnabled(not on)
        if not on:
            self._port_changed()
        for b in (self.live_btn, self.read_btn, self.clear_btn, self.bat_btn, self.rec_btn,
                  *getattr(self, "explore_buttons", [])):
            b.setEnabled(on)

    @Slot(dict)
    def _on_connected(self, r: dict) -> None:
        self._set_connected(True)
        self.status_lbl.setText("● Verbunden")
        self.status_lbl.setProperty("ok", True)
        self.status_lbl.style().polish(self.status_lbl)
        self.info["vin"].setText(r["vin"])
        self.info["protocol"].setText(r["protocol"])
        self.info["version"].setText(r["version"])
        self.info["voltage"].setText(r["voltage"])
        self.supported = [p for p in LIVE_ORDER if p in r["supported"]]
        self.info["supported"].setText(f"{len(self.supported)} ({', '.join(PIDS[p].name for p in self.supported)})")
        self.info["supported"].setWordWrap(True)
        self._show_status(r["status"])
        self._build_gauges()
        self.sim_box.setVisible(r.get("is_sim", False))
        vin = r["vin"] if not r["vin"].startswith("–") else None
        self.vehicle_key = self.garage.record_connection(
            vin, r["protocol"], r["version"], [PIDS[p].name for p in self.supported]
        )
        self.info["vehicle"].setText(self.garage.display_name(self.vehicle_key))
        self._refresh_garage(select=self.vehicle_key)
        self.req_dtcs.emit()

    def _show_status(self, status) -> None:
        if status is None:
            self.mil_lbl.setText("Motorkontrollleuchte: unbekannt")
            on = None
        else:
            on = status.mil_on
            self.mil_lbl.setText(
                f"Motorkontrollleuchte: {'AN' if on else 'aus'}  ·  {status.dtc_count} gespeicherte(r) Fehler"
            )
        self.mil_lbl.setProperty("state", "on" if on else "off" if on is False else "")
        self.mil_lbl.style().polish(self.mil_lbl)

    @Slot()
    def _on_disconnected(self) -> None:
        if self.rec_btn.isChecked():
            self.rec_btn.setChecked(False)
        self._set_connected(False)
        self.status_lbl.setText("Nicht verbunden")
        self.status_lbl.setProperty("ok", False)
        self.status_lbl.style().polish(self.status_lbl)

    @Slot(str)
    def _on_failed(self, msg: str) -> None:
        self.busy = False
        self._append_log("FEHLER: " + msg)
        if self.connect_btn.text() == "Verbinden":
            self._set_connected(False)
            self.status_lbl.setText("Nicht verbunden")
        self._stop_live()
        QMessageBox.warning(self, "BikeFunk", msg)

    # --- Live-Daten ------------------------------------------------------------------
    def _build_gauges(self) -> None:
        while self.gauge_grid.count():
            self.gauge_grid.takeAt(0).widget().deleteLater()
        self.gauges = {}
        for i, pid in enumerate(self.supported):
            g = Gauge(PIDS[pid].name, PIDS[pid].unit)
            self.gauges[pid] = g
            self.gauge_grid.addWidget(g, i // 4, i % 4)

    def _toggle_live(self) -> None:
        if self.polling:
            self._stop_live()
        else:
            self.polling = True
            self._live_misses = 0
            self.live_btn.setText("Live-Daten stoppen")
            self.timer.start()

    def _stop_live(self) -> None:
        self.polling = False
        self.timer.stop()
        self.live_btn.setText("Live-Daten starten")

    def _tick(self) -> None:
        if not self.busy and self.supported:
            self.busy = True
            self.req_poll.emit(self.supported)

    @Slot(list)
    def _on_readings(self, readings: list) -> None:
        self.busy = False
        if readings:
            self._live_misses = 0
        elif self.polling:
            # Mehrere leere Runden hintereinander = Fahrzeug antwortet nicht mehr.
            self._live_misses += 1
            if self._live_misses >= 4:
                self._stop_live()
                self.status_lbl.setText("Fahrzeug antwortet nicht – Zündung an?")
                self._append_log(
                    "Live-Daten angehalten: keine Antwort mehr vom Fahrzeug "
                    "(Zündung aus, Motor abgestellt oder Adapter kurz weg). "
                    "Verbindung bleibt bestehen – einfach wieder auf „Live-Daten starten“."
                )
                return
        for r in readings:
            if r.pid in self.gauges:
                self.gauges[r.pid].show_reading(r.text, r.value)
        if self.csv_logger and readings:
            self.csv_logger.write(readings)
            self.rec_lbl.setText(f"{self.csv_logger.rows} Zeilen aufgezeichnet")

    def _toggle_recording(self, on: bool) -> None:
        if not on:
            if self.csv_logger:
                self.csv_logger.close()
                self.rec_lbl.setText(f"Gespeichert ({self.csv_logger.rows} Zeilen)")
            self.csv_logger = None
            self.rec_btn.setText("● Aufzeichnen (CSV) …")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Aufzeichnung speichern", f"fahrt-{datetime.now():%Y%m%d-%H%M}.csv", "CSV (*.csv)"
        )
        if not path:
            self.rec_btn.blockSignals(True)
            self.rec_btn.setChecked(False)
            self.rec_btn.blockSignals(False)
            return
        cols = [(p, PIDS[p].name, PIDS[p].unit) for p in self.supported]
        self.csv_logger = CsvLogger(open(path, "w", encoding="utf-8-sig", newline=""), cols)
        self.rec_btn.setText("■ Aufzeichnung stoppen")
        if not self.polling:
            self._toggle_live()

    # --- Fehlerspeicher -------------------------------------------------------------------
    def _read_dtcs(self) -> None:
        self.dtc_summary.setText("Lese Fehlerspeicher …")
        self.req_dtcs.emit()

    @Slot(dict)
    def _on_extras(self, ex: dict) -> None:
        self.last_extras = ex
        mons = ex.get("readiness")
        if mons:
            done = sum(m.ready for m in mons)
            self.ready_lbl.setText(
                f"{done} von {len(mons)} bereit<br>" +
                "<br>".join(f"{'✅' if m.ready else '⏳'} {m.name}" for m in mons)
            )
        else:
            self.ready_lbl.setText("Nicht verfügbar")
        ff = ex.get("freeze")
        if ff:
            vals = "  ·  ".join(f"{r.name}: {r.text} {r.unit}" for r in ff.readings) or "keine Werte übermittelt"
            self.ff_lbl.setText(f"<b>{ff.dtc}</b> – {ff.description}<br>{vals}")
        else:
            self.ff_lbl.setText("Kein Freeze Frame gespeichert.")
        if self.vehicle_key:
            st = ex.get("status")
            self.garage.record_session(
                self.vehicle_key,
                mil=None if st is None else st.mil_on,
                voltage=self.info["voltage"].text(),
                dtcs=[{"code": d.code, "kind": d.kind, "description": d.description} for d in self.last_dtcs],
                readiness=None if not mons else {m.name: m.ready for m in mons},
                freeze=None if not ff else {"dtc": ff.dtc, **{r.name: r.text for r in ff.readings}},
            )
            self._refresh_garage(select=self.vehicle_key)

    @Slot(object)
    def _on_battery(self, v: BatteryVerdict) -> None:
        icon = {"ok": "✅", "warn": "⚠️", "bad": "❌"}[v.level]
        mode = "Motor läuft" if v.engine_running else "Motor aus"
        self.bat_lbl.setText(f"{icon} {v.voltage:.1f} V ({mode}): {v.text}")
        self.bat_lbl.setProperty("level", v.level)
        self.bat_lbl.style().polish(self.bat_lbl)
        if self.vehicle_key:
            self.garage.record_session(self.vehicle_key, battery=f"{v.voltage:.1f} V – {v.text}")
            self._refresh_garage(select=self.vehicle_key)

    @Slot(list)
    def _on_dtcs(self, dtcs: list) -> None:
        self.last_dtcs = dtcs
        self.dtc_table.setRowCount(len(dtcs))
        for row, d in enumerate(dtcs):
            for col, text in enumerate((d.code, d.kind, d.description)):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setFont(QFont(item.font().family(), weight=QFont.Weight.Bold))
                self.dtc_table.setItem(row, col, item)
        self.dtc_table.resizeColumnToContents(0)
        self.dtc_table.resizeColumnToContents(1)
        stored = sum(d.kind == "gespeichert" for d in dtcs)
        self.dtc_summary.setText(
            "Keine Fehler gespeichert. ✓" if not dtcs
            else f"{stored} gespeicherte, {len(dtcs) - stored} ausstehende/permanente Fehler – gelesen um {datetime.now():%H:%M:%S}"
        )

    def _clear_dtcs(self) -> None:
        answer = QMessageBox.question(
            self,
            "Fehler löschen",
            "Fehlerspeicher wirklich löschen?\n\n"
            "• Zündung an, Motor AUS.\n"
            "• Die Motorkontrollleuchte geht aus und alle Bereitschaftstests werden zurückgesetzt.\n"
            "• Ist die Ursache nicht behoben, kommt der Fehler wieder.\n\n"
            "Tipp: Vorher „Bericht speichern“, damit die Codes nicht verloren gehen.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.req_clear.emit()

    @Slot()
    def _on_cleared(self) -> None:
        self._append_log("Fehlerspeicher gelöscht.")
        self.req_dtcs.emit()

    def _export_report(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Bericht speichern", f"diagnose-{datetime.now():%Y%m%d-%H%M}.txt", "Text (*.txt)"
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(self._report_text())

    def _report_text(self) -> str:
        lines = [f"BikeFunk – Bericht vom {datetime.now():%d.%m.%Y %H:%M}", ""]
        for key, label in (("vehicle", "Fahrzeug"), ("vin", "FIN"), ("protocol", "Protokoll"), ("voltage", "Bordspannung")):
            lines.append(f"{label}: {self.info[key].text()}")
        lines += ["", self.mil_lbl.text(), "", "Fehlercodes:"]
        lines += [f"  {d.code}  ({d.kind})  {d.description}" for d in self.last_dtcs] or ["  keine"]
        ff = self.last_extras.get("freeze")
        if ff:
            lines += ["", f"Freeze Frame zu {ff.dtc}:"] + [f"  {r.name}: {r.text} {r.unit}" for r in ff.readings]
        mons = self.last_extras.get("readiness")
        if mons:
            lines += ["", "Bereitschaftstests:"] + [f"  {'bereit' if m.ready else 'NICHT bereit'}: {m.name}" for m in mons]
        if self.bat_lbl.text() and "V (" in self.bat_lbl.text():
            lines += ["", "Batterie: " + self.bat_lbl.text()[2:]]
        return "\n".join(lines) + "\n"

    def _copy_report(self) -> None:
        QApplication.clipboard().setText(self._report_text())
        self.dtc_summary.setText(self.dtc_summary.text().split("  ·  ")[0] + "  ·  Bericht kopiert ✓")

    # --- Protokoll ----------------------------------------------------------------------
    @Slot(str)
    def _append_log(self, msg: str) -> None:
        self.log_view.appendPlainText(msg)

    def _save_log(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Protokoll speichern", "protokoll.txt", "Text (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.log_view.toPlainText())

    def closeEvent(self, event) -> None:
        self._stop_live()
        self.req_disconnect.emit()
        self.thread.quit()
        self.thread.wait(2000)
        super().closeEvent(event)


# Farben und Konventionen orientieren sich an K-Line Studio (Schwester-App des Nutzers):
# Akzent #0A84FF, weiße Karten mit Rand #E1E3E8, graue Nebentexte #6B7280,
# Buttons mit klar sichtbarer Kante, Messwerte in Monospace.
STYLE = """
QMainWindow, QWidget { font-size: 14px; color: #1d2026; }
QMainWindow { background: #F2F3F5; }
QMenuBar { background: #F2F3F5; }
QTabWidget::pane { border: 1px solid #E1E3E8; border-radius: 10px; top: -1px; background: #ffffff; }
QTabBar::tab { padding: 9px 18px; margin-right: 2px; font-size: 14px; min-height: 18px; color: #6B7280;
               background: #E4E7EC; border: 1px solid #E1E3E8; border-bottom: none;
               border-top-left-radius: 8px; border-top-right-radius: 8px; }
QTabBar::tab:selected { color: #1d2026; font-weight: 600; background: #ffffff; }
QTabBar::tab:hover { color: #1d2026; }
QPushButton { padding: 7px 16px; border-radius: 6px; border: 1.5px solid #8A93A3; background: #ffffff; }
QPushButton:hover { border-color: #0A84FF; background: #f6f9ff; }
QPushButton:disabled { color: #a0a4aa; border-color: #E1E3E8; background: #f4f5f7; }
QPushButton#primary { background: #0A84FF; color: white; border-color: #0A84FF; font-weight: 600; }
QPushButton#primary:hover { background: #0a76e4; border-color: #0a76e4; }
QPushButton#danger { color: white; background: #D92D20; border-color: #D92D20; font-weight: 600; }
QPushButton#danger:hover { background: #c42015; border-color: #c42015; }
QComboBox, QLineEdit { padding: 6px 10px; border: 1px solid #c3c8cf; border-radius: 6px;
                       background: #ffffff; min-height: 22px; }
QComboBox:focus, QLineEdit:focus { border-color: #0A84FF; }
QLabel#status { color: #6B7280; font-size: 14px; }
QLabel#status[ok="true"] { color: #12A150; font-weight: 600; }
QLabel#mil { font-size: 20px; font-weight: 600; padding: 16px; border-radius: 10px; background: #E4E7EC; }
QLabel#mil[state="on"] { background: #FDECEC; color: #D92D20; border: 1px solid #F5C26B; }
QLabel#mil[state="off"] { background: #E8F7EE; color: #12A150; border: 1px solid #9BE3BC; }
QLabel#hint { color: #6B7280; font-size: 13px; }
QLabel#verdict[level="ok"] { color: #12A150; font-weight: 600; }
QLabel#verdict[level="warn"] { color: #B54708; font-weight: 600; }
QLabel#verdict[level="bad"] { color: #D92D20; font-weight: 600; }
QGroupBox { font-weight: 600; font-size: 15px; border: 1px solid #E1E3E8; border-radius: 10px;
            margin-top: 12px; padding: 14px 12px 12px 12px; background: #ffffff; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; color: #1d2026; }
QLabel#safe { background: #E8F1FF; border: 1px solid #bcd7ff; border-radius: 10px; padding: 12px; color: #1e3a8a; }
QFrame#gauge { background: #ffffff; border: 1px solid #E1E3E8; border-radius: 10px; min-width: 200px; }
QLabel#gaugeTitle { color: #6B7280; font-size: 13px; }
QLabel#gaugeValue { font-family: "Menlo","Consolas",monospace; font-size: 34px; font-weight: 600; color: #1d2026; }
QLabel#gaugeUnit { color: #6B7280; font-size: 13px; }
QLabel#monoValue { font-family: "Menlo","Consolas",monospace; font-size: 14px; color: #1d2026; }
QTableWidget, QTableView { gridline-color: #E1E3E8; background: #ffffff; alternate-background-color: #F7F8FA;
                           selection-background-color: #E8F1FF; selection-color: #1d2026; }
QTableWidget::item, QTableView::item { padding: 2px 4px; }
QHeaderView::section { background: #F2F3F5; padding: 6px 8px; border: none;
                       border-bottom: 1px solid #E1E3E8; font-weight: 600; color: #1d2026; }
QListWidget { background: #ffffff; border: 1px solid #E1E3E8; border-radius: 10px; }
QListWidget::item { padding: 5px 6px; }
QListWidget::item:selected { background: #E8F1FF; color: #1d2026; }
QTextEdit, QPlainTextEdit { border: 1px solid #E1E3E8; border-radius: 10px; background: #ffffff; }
QDialog, QMessageBox { background: #F2F3F5; }
QMessageBox QLabel, QDialog QLabel { color: #1d2026; }
QMenu { background: #ffffff; color: #1d2026; border: 1px solid #E1E3E8; }
QMenu::item { padding: 6px 22px; }
QMenu::item:selected { background: #E8F1FF; color: #1d2026; }
"""


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BikeFunk")
    app.setStyle("Fusion")
    # Festes helles Thema – unabhängig vom macOS/Windows-Dark-Mode. Sonst erben
    # Dialoge und Menüs den dunklen System-Hintergrund, während der Text dunkel
    # bleibt ("schwarz auf schwarz").
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#F2F3F5"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#1d2026"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#F7F8FA"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#1d2026"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#1d2026"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#1d2026"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#6B7280"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#0A84FF"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(pal)
    base = app.font()
    base.setPointSize(max(base.pointSize(), 13))
    app.setFont(base)
    app.setStyleSheet(STYLE)
    icon_path = _asset("icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    win = MainWindow()
    win.show()
    return app.exec()
