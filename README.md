# BikeFunk – OBD2-Diagnose fürs Motorrad

> Dein Motorrad funkt dir, was los ist.

Diagnoseprogramm für Euro-5-Motorräder mit OBD2, z. B. **Voge** (300/500/525/900 …), über einen
**ELM327-Adapter**. Läuft auf **macOS, Windows und Linux** (Python + Qt).

![Plattform: macOS · Windows · Linux](https://img.shields.io/badge/Plattform-macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-blue)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-green)
![Nur lesend im Testmodus](https://img.shields.io/badge/Testmodus-nur%20lesend-success)
![101 Tests](https://img.shields.io/badge/Tests-101%20gr%C3%BCn-success)

![Live-Daten mit Mini-Diagrammen](docs/live.png)

<table>
  <tr>
    <td><img src="docs/uebersicht.png" alt="Übersicht mit Batteriecheck und Readiness"></td>
    <td><img src="docs/fehler.png" alt="Fehlerspeicher mit Klartext"></td>
  </tr>
  <tr>
    <td align="center"><b>Übersicht</b> – Warnlampe, Batterie, Bereitschaftstests</td>
    <td align="center"><b>Fehlerspeicher</b> – Codes im Klartext</td>
  </tr>
  <tr>
    <td><img src="docs/testmodus.png" alt="Testmodus: Steuergeräte erkunden"></td>
    <td><img src="docs/garage.png" alt="Garage mit Fahrzeugen und Verlauf"></td>
  </tr>
  <tr>
    <td align="center"><b>Testmodus</b> – Steuergeräte erkunden (nur lesend)</td>
    <td align="center"><b>Garage</b> – Fahrzeuge, Steuergeräte, Verlauf</td>
  </tr>
</table>

## Was es kann

- **Garage:** merkt sich jedes Motorrad (nach FIN), was daran bestätigt funktioniert, die gefundenen
  Steuergeräte samt Identifikation und einen Verlauf jeder Diagnose. Lokal gespeichert, nichts geht ins Netz.
- **Batterie- und Ladecheck** in Klartext (Ruhe- und Ladespannung, mit Ampel)
- **Bereitschaftstests (Readiness)** und **Freeze Frame** (Messwerte im Moment des Fehlers)
- **Live-Daten als CSV aufzeichnen** (öffnet direkt in Excel/LibreOffice)
- **Bericht kopieren** für WhatsApp, E-Mail oder Forum
- **Mini-Diagramme** bei den Live-Werten
- Verbindung per **USB**, **Bluetooth** (klassisch *und* BLE/Bluetooth 4.0) oder **WLAN**-ELM327
- Automatische Protokollerkennung: **CAN** (ISO 15765-4) und **K-Line** (ISO 9141 / KWP2000)
- **Fehlerspeicher**: gespeicherte, ausstehende und permanente Codes mit deutscher Beschreibung
  (ca. 200 genormte Codes nach SAE J2012 plus Lösungsvorschlag je Fehler; unbekannte zeigen das Teilsystem)
- **Fehler löschen** (mit Sicherheitsabfrage), **Bericht speichern** als Textdatei
- **Live-Daten**: Drehzahl, Geschwindigkeit, Drosselklappe, Temperaturen, Spannung, Last, Gemischkorrektur, Lambdasonden-Spannung … (nur die Werte,
  die das Steuergerät meldet)
- Status der Motorkontrollleuchte, FIN, Bordspannung
- **Automatische Update-Suche** (Menü „Hilfe → Nach Updates suchen"): lädt die neue Version
  selbst herunter – ohne macOS-Sperre, also ohne `xattr`-Schritt
- **Fahrzeug-Wissen** (Menü „Hilfe → Motorrad-Modelle & Diagnose-Info"): sagt ehrlich, was bei
  welchem Modell geht (z. B. Honda Transalp XL600V/650V = Vergaser, kein OBD), plus
  **Honda-Blink-Code-Entschlüssler** für PGM-FI-Modelle (XL700V)
- Oberflächen-Design angelehnt an **K-Line Studio** (Schwester-App), eigenes Motorrad-App-Icon
- **Simulator** (Demo-Motorrad) zum Ausprobieren ohne Adapter
- Protokoll der gesamten Adapter-Kommunikation (zur Fehlersuche speicherbar)

## Testmodus (Steuergeräte erkunden, nur lesend)

Für Motorräder ohne öffentliche Doku, z. B. Voge, gibt es den Tab **Testmodus**:

![Testmodus](docs/testmodus.png)

- **CAN mithören:** passiv 10 s mitschneiden. Zeigt jede CAN-ID mit Häufigkeit und welche Bytes sich ändern
  (am Gasgriff drehen, Gang einlegen … und schauen, was sich bewegt). Sendet nichts.
- **Steuergeräte suchen:** fragt die Adressen 700–7F7 mit „Tester Present“ und OBD ab und listet,
  wer antwortet (z. B. Motor, ABS, Cockpit).
- **Auto-Scan (alle Steuergeräte):** sucht alle Steuergeräte und liest je Gerät Identifikation und
  Fehlerspeicher in einem Durchgang – als zusammenhängender Bericht im Stil von K-Line Studio
  (je Fehler ein **Lösungsvorschlag**; nicht antwortende Adressen als „Keine Antwort“ aufgeführt).
- **Identifikation lesen:** Standard-Kennungen (UDS 22 F18x/F19x, sonst KWP 1A): Teilenummer,
  Software-Version, Zulieferer, FIN …
- **Fehlerspeicher lesen:** UDS 19 02 bzw. KWP 18, auch für Steuergeräte ohne OBD, z. B. das ABS.
- **Fehler gründlich suchen:** probiert für ein Steuergerät mehrere Lese-Varianten durch
  (UDS 19 mit verschiedenen Status-Masken, KWP 18/17/13) und protokolliert, worauf es reagiert –
  für ABS/Cockpit, die ihre Fehler nicht über die Standard-Anfrage herausgeben. Rein lesend.
- **ABS-Fehler (erweiterte Sitzung):** ausdrückliches Opt-in mit Warnabfrage. Öffnet kurz die
  erweiterte Diagnosesitzung (`10 03`), um den Fehlerspeicher von Modulen zu lesen, die ihn in der
  Standardsitzung sperren (typisch beim Bosch-ABS), und schaltet danach auf `10 01` zurück. Es wird
  weiterhin **nur gelesen**; `check_safe` gibt genau `10 03`/`10 01` frei, sonst nichts.
- **ABS tief prüfen (experimentell):** letzter Leseversuch, wenn ein Modul auf die erweiterte Sitzung
  gar nicht reagiert. Probiert nacheinander funktionale Adressierung (`7DF`) und physische
  Adressierung – jeweils mit längerem Timing und TesterPresent-Keepalive. Hilft gegen billige
  ELM327-Klone, die Mehrfachrahmen oder die Sitzung von Zusatzmodulen nicht sauber hinbekommen.
  Rein lesend; schaltet am Ende Sitzung und Timing zurück.
- **Eigene Anfrage:** Hex-Bytes an das gewählte Steuergerät senden.

**Sicherheitssperre:** Jede Anfrage läuft durch `check_safe` in `bikefunk/explorer.py`. Erlaubt sind nur
lesende Dienste (OBD 01/02/03/06/07/09/0A, UDS 22/19/3E, KWP 1A/21/18/17/13). Gesperrt sind unter anderem
Löschen (04/14), Sitzungswechsel (10), Reset (11), Freischaltung (27), Schreiben (2E/3B/3D),
Aktortests (2F/30/31) und Flashen (34–37). Danach wird der Adapter automatisch auf OBD zurückgestellt.
Ergebnisse lassen sich als Text speichern, um sie später auszuwerten.

## Wo werden die Daten gespeichert?

Die Garage (Fahrzeuge, Verlauf, Notizen) liegt als `garage.json` lokal:
`~/Library/Application Support/BikeFunk` (macOS), `%APPDATA%\\BikeFunk` (Windows),
`~/.local/share/bikefunk` (Linux). Mit der Umgebungsvariable `BIKEFUNK_HOME` lässt sich ein
anderer Ordner wählen (z. B. ein USB-Stick). BikeFunk sendet nichts ins Internet.

## Kennfeld / ECU-Tuning – bewusst nicht enthalten

BikeFunk **liest** nur. Das Motorkennfeld (die Abstimmung im Steuergerät) auszulesen oder zu
verändern ist etwas grundlegend anderes als Diagnose: Es braucht Zugriff auf den Flash-Speicher
des Bosch-MSE-Steuergeräts, läuft über eigene Werkzeuge und Hardware (z. B. J2534/Scanmatik),
kann das Steuergerät unbrauchbar machen und berührt Garantie, Abgas- und Zulassungsrecht.
Das ist nicht das Ziel dieses Programms und ist durch die Sicherheitssperre im Testmodus
ausgeschlossen. Wer in diese Richtung will, findet in [docs/RECHERCHE.md](docs/RECHERCHE.md)
Hinweise auf die passenden (nicht-diagnostischen) Projekte.

## Grenzen

Generisches OBD2 liefert nur die gesetzlich vorgeschriebenen Daten. Herstellerfunktionen wie
Serviceintervall zurücksetzen, ABS-Diagnose, Drosselklappen-Anlernen oder Codierungen gehen nur mit
Voge-/Loncin-spezifischen Protokollen und sind hier **nicht** enthalten. Herstellerspezifische Fehlercodes
(P1xxx, P3xxx) werden angezeigt, aber nur als solche gekennzeichnet.

## Hardware

1. **ELM327-Adapter.** Empfehlung: ein Adapter mit **echtem ELM327- oder STN-Chip** (z. B. OBDLink SX/EX
   per USB, vLinker FS USB). Billige „v2.1“-Klone können bei CAN und K-Line Probleme machen.
   Bluetooth: **klassische** Adapter (SPP) erscheinen als serieller Port; **BLE-Adapter**
   (Bluetooth 4.0, erscheinen am Mac *nicht* als Port) werden über den Knopf **🔵 Bluetooth**
   gefunden und direkt angesprochen.
2. **Adapterkabel zum Motorrad.** Viele Motorräder haben **keinen** 16-poligen OBD-Stecker, sondern
   einen eigenen Diagnosestecker (meist unter der Sitzbank). Prüfe bei deiner Voge, welcher Stecker
   verbaut ist, und besorge das passende Adapterkabel auf 16-polig OBD (mit Pinbelegung von CAN-H/CAN-L
   bzw. K-Line, Masse und 12 V).

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m bikefunk                 # startet die Oberfläche
```

**Linux:** Dein Benutzer braucht Zugriff auf den seriellen Port:
`sudo usermod -aG dialout $USER` (danach ab- und wieder anmelden). USB-Adapter heißen meist `/dev/ttyUSB0`.
**Windows:** Der Adapter erscheint als `COM3`, `COM4` … (ggf. FTDI- oder CH340-Treiber installieren).
**macOS:** `/dev/cu.usbserial-…` bzw. `/dev/cu.<Bluetooth-Name>`.

## Benutzung

1. Adapter anstecken, **Zündung an** (Notaus auf „Run“, Seitenständer so, dass das Steuergerät aktiv ist).
2. Programm starten, Adapter wählen (Baudrate meist 38400, bei manchen Adaptern 115200), **Verbinden**.
   Bluetooth-Stecker (BLE): auf **🔵 Bluetooth** klicken, kurz warten, Gerät oben in der Liste wählen.
3. Übersicht → Fehlerspeicher → Live-Daten.

## Kommandozeile

```bash
python -m bikefunk ports                       # Anschlüsse auflisten
python -m bikefunk scan /dev/ttyUSB0           # FIN, Status, Fehlercodes
python -m bikefunk live COM3                   # Live-Daten
python -m bikefunk clear 192.168.0.10:35000    # Fehler löschen (WLAN)
python -m bikefunk scan sim                    # mit Simulator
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
| `bikefunk/transport.py` | Seriell (USB/Bluetooth klassisch) und TCP (WLAN) |
| `bikefunk/ble.py` | Bluetooth Low Energy (BLE) – Suche und GATT-Verbindung |
| `bikefunk/elm327.py` | ELM327-Befehle, Initialisierung, Fehlermeldungen |
| `bikefunk/obd.py` | OBD2-Dienste: Live-Daten, Fehlercodes, FIN, CAN-Mehrfachrahmen |
| `bikefunk/dtc.py` | Fehlercode-Dekodierung und deutsche Beschreibungen |
| `bikefunk/explorer.py` | Testmodus mit Sicherheitssperre |
| `bikefunk/capture.py` | CAN-Mitschnitte lesen/schreiben/auswerten |
| `bikefunk/garage.py` | Fahrzeuge und Diagnose-Verlauf (lokal) |
| `bikefunk/health.py` | Batteriecheck und CSV-Aufzeichnung |
| `bikefunk/uds.py` | UDS-Namen (Ablehnungscodes, Kennungen) |
| `bikefunk/simulator.py` | Simulierter Adapter + Motorrad (Motor, ABS, Cockpit) |
| `bikefunk/gui.py` | Qt-Oberfläche |
| `bikefunk/cli.py` | Kommandozeile |

## Haftung

BikeFunk ist ein privates Hobbyprojekt, kein geprüftes Werkzeug. Nutzung auf eigene Gefahr.
Die Autoren haften nicht für Schäden an Fahrzeug, Steuergerät oder Batterie. „Fehler löschen"
quittiert nur den Speicher – es behebt keine Ursache und setzt die Abgas-Bereitschaftstests
zurück. Bei sicherheitsrelevanten Systemen (ABS, Bremse) im Zweifel in die Werkstatt.

## Lizenz

[MIT](LICENSE) – frei nutzbar, verändern und weitergeben erlaubt, ohne Gewähr.
