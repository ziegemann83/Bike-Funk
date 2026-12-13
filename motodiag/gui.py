"""Grafische Oberfläche (Qt / PySide6) – läuft auf macOS, Windows und Linux."""

from __future__ import annotations

import sys
from datetime import datetime

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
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
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .elm327 import ELM327, NoData
from .obd import OBD, PIDS
from .simulator import SimulatorTransport
from .transport import SerialTransport, TcpTransport, list_serial_ports

SIMULATOR = "__sim__"
WIFI = "__wifi__"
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
            else:
                transport = SerialTransport(cfg["port"], cfg["baud"])
            self.elm = ELM327(transport, self._ts_log)
            info = self.elm.initialize()
            self.obd = OBD(self.elm)
            supported = self.obd.supported_pids()
            result = {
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
            self.dtcs.emit(found)
        except Exception as exc:
            self.failed.emit(f"Fehlerspeicher lesen fehlgeschlagen: {exc}")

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

    @Slot()
    def disconnect_adapter(self) -> None:
        self._shutdown()
        self.disconnected.emit()

    def _shutdown(self) -> None:
        if self.elm:
            self.elm.close()
        self.elm = self.obd = None


class Gauge(QFrame):
    def __init__(self, name: str, unit: str):
        super().__init__()
        self.setObjectName("gauge")
        lay = QVBoxLayout(self)
        title = QLabel(name)
        title.setObjectName("gaugeTitle")
        self.value = QLabel("–")
        self.value.setObjectName("gaugeValue")
        unit_lbl = QLabel(unit)
        unit_lbl.setObjectName("gaugeUnit")
        for w in (title, self.value, unit_lbl):
            lay.addWidget(w)


class MainWindow(QMainWindow):
    req_connect = Signal(dict)
    req_disconnect = Signal()
    req_poll = Signal(list)
    req_dtcs = Signal()
    req_clear = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Motorrad-Diagnose {__version__} – OBD2")
        self.resize(1000, 680)
        self.supported: list[int] = []
        self.gauges: dict[int, Gauge] = {}
        self.polling = False
        self.busy = False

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
        self.tabs.addTab(self._build_log(), "Protokoll")
        root.addWidget(self.tabs)
        self.setCentralWidget(central)
        self._set_connected(False)
        self._refresh_ports()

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
        self.connect_btn = QPushButton("Verbinden")
        self.connect_btn.setObjectName("primary")
        self.connect_btn.clicked.connect(self._toggle_connection)
        self.status_lbl = QLabel("Nicht verbunden")
        self.status_lbl.setObjectName("status")
        bar.addWidget(QLabel("Adapter:"))
        bar.addWidget(self.port_box)
        bar.addWidget(refresh)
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
        self.info = {k: QLabel("–") for k in ("vin", "protocol", "version", "voltage", "supported")}
        for k, label in (
            ("vin", "Fahrzeug-Ident-Nr. (FIN)"),
            ("protocol", "Protokoll"),
            ("version", "Adapter"),
            ("voltage", "Bordspannung (Adapter)"),
            ("supported", "Unterstützte Live-Werte"),
        ):
            self.info[k].setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(label + ":", self.info[k])
        lay.addLayout(form)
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
        for b in (self.read_btn, self.clear_btn, self.export_btn):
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
        return w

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
        self.baud_box.setEnabled(data not in (WIFI, SIMULATOR))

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
        for wdg in (self.port_box, self.baud_box, self.wifi_edit):
            wdg.setEnabled(not on)
        if not on:
            self._port_changed()
        for b in (self.live_btn, self.read_btn, self.clear_btn):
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
        QMessageBox.warning(self, "Motorrad-Diagnose", msg)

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
        for r in readings:
            if r.pid in self.gauges:
                self.gauges[r.pid].value.setText(r.text)

    # --- Fehlerspeicher -------------------------------------------------------------------
    def _read_dtcs(self) -> None:
        self.dtc_summary.setText("Lese Fehlerspeicher …")
        self.req_dtcs.emit()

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
        lines = [f"Motorrad-Diagnose – Bericht vom {datetime.now():%d.%m.%Y %H:%M}", ""]
        for key, label in (("vin", "FIN"), ("protocol", "Protokoll"), ("voltage", "Bordspannung")):
            lines.append(f"{label}: {self.info[key].text()}")
        lines += ["", self.mil_lbl.text(), "", "Fehlercodes:"]
        dtcs = getattr(self, "last_dtcs", [])
        lines += [f"  {d.code}  ({d.kind})  {d.description}" for d in dtcs] or ["  keine"]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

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


STYLE = """
QWidget { font-size: 13px; }
QPushButton { padding: 6px 14px; border-radius: 6px; border: 1px solid #c8ccd2; background: #f6f7f9; }
QPushButton:hover { background: #eceef2; }
QPushButton:disabled { color: #a0a4aa; }
QPushButton#primary { background: #1f6feb; color: white; border-color: #1f6feb; font-weight: 600; }
QPushButton#danger { color: #b42318; }
QLabel#status { color: #6b7280; }
QLabel#status[ok="true"] { color: #15803d; font-weight: 600; }
QLabel#mil { font-size: 18px; font-weight: 600; padding: 14px; border-radius: 8px; background: #eef0f3; }
QLabel#mil[state="on"] { background: #fff4e5; color: #b54708; border: 1px solid #f79009; }
QLabel#mil[state="off"] { background: #ecfdf3; color: #067647; border: 1px solid #75e0a7; }
QLabel#hint { color: #6b7280; }
QFrame#gauge { background: #ffffff; border: 1px solid #e2e5e9; border-radius: 10px; min-width: 190px; }
QLabel#gaugeTitle { color: #6b7280; font-size: 12px; }
QLabel#gaugeValue { font-size: 30px; font-weight: 600; color: #111827; }
QLabel#gaugeUnit { color: #6b7280; }
"""


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Motorrad-Diagnose")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    return app.exec()
