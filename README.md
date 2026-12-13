# Motorrad-Diagnose (OBD2)

Diagnoseprogramm für Euro-5-Motorräder mit OBD2, z. B. **Voge** (300/500/525/900 …), über einen
**ELM327-Adapter**. Läuft auf **macOS, Windows und Linux** (Python + Qt).

![Live-Daten](docs/live.png)

## Was es kann

- Verbindung per **USB**, **Bluetooth** (klassisch, erscheint als serieller Port) oder **WLAN**-ELM327
- Automatische Protokollerkennung: **CAN** (ISO 15765-4) und **K-Line** (ISO 9141 / KWP2000)
- **Fehlerspeicher**: gespeicherte, ausstehende und permanente Codes mit deutscher Beschreibung
- **Fehler löschen** (mit Sicherheitsabfrage), **Bericht speichern** als Textdatei
- **Live-Daten**: Drehzahl, Geschwindigkeit, Drosselklappe, Temperaturen, Spannung, Last … (nur die Werte,
  die das Steuergerät meldet)
- Status der Motorkontrollleuchte, FIN, Bordspannung
- **Simulator** (Demo-Motorrad) zum Ausprobieren ohne Adapter
- Protokoll der gesamten Adapter-Kommunikation (zur Fehlersuche speicherbar)

## Grenzen

Generisches OBD2 liefert nur die gesetzlich vorgeschriebenen Daten. Herstellerfunktionen wie
Serviceintervall zurücksetzen, ABS-Diagnose, Drosselklappen-Anlernen oder Codierungen gehen nur mit
Voge-/Loncin-spezifischen Protokollen und sind hier **nicht** enthalten. Herstellerspezifische Fehlercodes
(P1xxx, P3xxx) werden angezeigt, aber nur als solche gekennzeichnet.

## Hardware

1. **ELM327-Adapter.** Empfehlung: ein Adapter mit **echtem ELM327- oder STN-Chip** (z. B. OBDLink SX/EX
   per USB, vLinker FS USB). Billige „v2.1“-Klone können bei CAN und K-Line Probleme machen.
   Für Bluetooth auf dem Mac nur Adapter mit **klassischem Bluetooth** (SPP); reine BLE-Adapter
   erscheinen nicht als serieller Port.
2. **Adapterkabel zum Motorrad.** Viele Motorräder haben **keinen** 16-poligen OBD-Stecker, sondern
   einen eigenen Diagnosestecker (meist unter der Sitzbank). Prüfe bei deiner Voge, welcher Stecker
   verbaut ist, und besorge das passende Adapterkabel auf 16-polig OBD (mit Pinbelegung von CAN-H/CAN-L
   bzw. K-Line, Masse und 12 V).

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m motodiag                 # startet die Oberfläche
```

**Linux:** Dein Benutzer braucht Zugriff auf den seriellen Port:
`sudo usermod -aG dialout $USER` (danach ab- und wieder anmelden). USB-Adapter heißen meist `/dev/ttyUSB0`.
**Windows:** Der Adapter erscheint als `COM3`, `COM4` … (ggf. FTDI- oder CH340-Treiber installieren).
**macOS:** `/dev/cu.usbserial-…` bzw. `/dev/cu.<Bluetooth-Name>`.

## Benutzung

1. Adapter anstecken, **Zündung an** (Notaus auf „Run“, Seitenständer so, dass das Steuergerät aktiv ist).
2. Programm starten, Adapter wählen (Baudrate meist 38400, bei manchen Adaptern 115200), **Verbinden**.
3. Übersicht → Fehlerspeicher → Live-Daten.

## Kommandozeile

```bash
python -m motodiag ports                       # Anschlüsse auflisten
python -m motodiag scan /dev/ttyUSB0           # FIN, Status, Fehlercodes
python -m motodiag live COM3                   # Live-Daten
python -m motodiag clear 192.168.0.10:35000    # Fehler löschen (WLAN)
python -m motodiag scan sim                    # mit Simulator
```

## Eigenständige App bauen

Auf **jedem Zielsystem einmal** ausführen (PyInstaller baut nicht systemübergreifend):

```bash
pip install pyinstaller
python build.py
```

## Tests

```bash
pip install pytest
pytest
```

## Aufbau

| Datei | Aufgabe |
|---|---|
| `motodiag/transport.py` | Seriell (USB/Bluetooth) und TCP (WLAN) |
| `motodiag/elm327.py` | ELM327-Befehle, Initialisierung, Fehlermeldungen |
| `motodiag/obd.py` | OBD2-Dienste: Live-Daten, Fehlercodes, FIN, CAN-Mehrfachrahmen |
| `motodiag/dtc.py` | Fehlercode-Dekodierung und deutsche Beschreibungen |
| `motodiag/simulator.py` | Simulierter Adapter + Motorrad |
| `motodiag/gui.py` | Qt-Oberfläche |
| `motodiag/cli.py` | Kommandozeile |
