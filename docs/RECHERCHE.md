# Recherche: andere Diagnose-Software & Voge-Besonderheiten (Stand 12/2026)

## Was andere Programme können

| Programm | Plattform | Voge? | Besonderheiten |
|---|---|---|---|
| Car Scanner ELM OBD2 | iOS/Android | generisch | Freeze Frame, Readiness-Monitore, Mode 06, kostenlos + Pro |
| OBD Auto Doctor | iOS/Android/Desktop | generisch | Freeze Frame, Readiness |
| Torque Pro | Android | generisch | frei gestaltbare Dashboards, Logging |
| Biketune | iPad | generisch (CAN) | speziell für Motorräder |
| SDPROG | iOS/Android | **ja** (Lizenz) | Motorrad-Lizenz mit Voge-Abdeckung |
| MotoScan | Android | nein (BMW) | Herstellerfunktionen BMW, Lite-Version zum Testen |
| TuneECU | Android | nein | Aprilia, Ducati, KTM, Triumph: Mapping/Flashen |
| OBDSTAR MS80 / MotoMaster | eigenes Gerät | **ja** | China-Marken (CFMoto, QJ, Zontes, Loncin, Voge), Codierung, Programmierung |
| TOPDON TopScan Moto / Launch X431 Moto | Gerät/App | unklar | Aktortests, Sonderfunktionen |
| TEXA IDC5 Bike | Werkstatt-PC | unklar | Profi-Werkstattsoftware |
| AutoTuner / XECU | Tuning-Hardware | **ja** (Bosch MSE9.0, 525 DSX) | ECU auslesen/flashen, Remaps |

## Was uns noch fehlt (Ideen für später)

1. **Freeze Frame** (Mode 02): Werte im Moment, als der Fehler gespeichert wurde
2. **Readiness-Monitore** (PID 01 komplett): Kat, Lambda, Zündaussetzer bereit/nicht bereit
3. **Mode 06**: Testergebnisse der Eigendiagnose
4. **Datenlogger + Diagramme**: Fahrt aufzeichnen, als CSV exportieren
5. **ABS-Steuergerät** (Bosch) – nicht über generisches OBD erreichbar
6. Herstellerfunktionen (Service-Reset, Anlernen) – nur mit Voge-spezifischen Befehlen

## Voge-Erkenntnisse

- Voge = chinesisch **无极 (Wuji)**, Marke von **隆鑫 Loncin**.
- Motorsteuerung bei neueren Modellen: **Bosch MSE** (AutoTuner nennt MSE9.0 für Voge/Loncin/CFMoto/Zontes).
- Chinesisches Werkstattvideo (无极 525): Diagnosestecker **unter der Sitzbank**; am Tester für die ECU
  „摩托车 OBD“ (generisches Motorrad-OBD) wählen, für ABS „博世 ABS 诊断“ (Bosch-ABS-Diagnose).
  → Die **Motorsteuerung spricht generisches OBD2** (passt zu unserem Programm), **ABS ist Bosch-eigen**.
- Händler verkaufen Code-Leser als „Voge 16 Pin“ → vermutlich normaler 16-poliger OBD-Stecker (am Motorrad prüfen).
- Community-Projekt zum Bosch MSE 6.0 (CFMoto NK250): github.com/zexigg/mse6-nk250-toolkit (Auslesen/Tuning, nicht Diagnose).
- Öffentliche Doku zu Voges Herstellerprotokoll: **keine gefunden**.

## Open-Source-Projekte auf GitHub (Stand 13.12.2026)

**Wichtig:** Keines der Projekte hat eine Lizenz. Code daraus darf nicht übernommen werden, nur Ideen.

| Projekt | Was es ist | Für BikeFunk interessant |
|---|---|---|
| [ahardkore/GuzziOnBoard](https://github.com/ahardkore/GuzziOnBoard) (Python, sehr aktiv) | Multi-Marken-Werkstattprogramm: Diagnose, Simulator, Kennfeld-Recherche, Ducati/Honda/Kawasaki/Suzuki/Triumph/BMW/Harley | Offline-Auswertung von Mitschnitten (ELM327-Protokoll, candump), Fahrzeugprofile, ehrliche „was ist getestet“-Hinweise. Kein Voge. |
| [nitanasgauseda/TriumphDiag](https://github.com/nitanasgauseda/TriumphDiag) (Android) | Triumph-Diagnose per ELM327: Fehler, Live-Daten, Service-Reset | Mini-Diagramme bei Live-Daten, „Bericht teilen“, automatische Protokollerkennung |
| [sferro387/openmoto](https://github.com/sferro387/openmoto) (Arduino) | BMW-R18-CAN/UDS: vom passiven Mithören zum Service-Reset | Vorbild für Voge: erst mithören → nur lesen → Schreiben nur mit Bestätigung und Rücklesen |
| [vincenzobpt/MOTO-HUB](https://github.com/vincenzobpt/MOTO-HUB) (Android) | Android Auto auf EasyConn/Carbit-TFTs, auch **Voge**, CFMoto, Zontes, QJ | Zeigt, dass Voge-Cockpits EasyConn nutzen. Die Version ADV-SOLO hat OBD, ist aber nicht offen. |
| [zexigg/mse6-nk250-toolkit](https://github.com/zexigg/mse6-nk250-toolkit) (chinesisch) | Bosch MSE 6.0 der CFMoto NK250 auslesen und abstimmen | Gleiche Steuergerätefamilie wie bei Voge; Flashen über J2534 (Scanmatik), keine Diagnose |
| [NetworkDir/moto-ecu-checksum](https://github.com/NetworkDir/moto-ecu-checksum) | Prüfsummen für Bosch MSE6/MSE8/MG1 u. a. | Nur fürs Tuning relevant |
| [aster94/Keyword-Protocol-2000](https://github.com/aster94/Keyword-Protocol-2000) (336★) | KWP2000 über K-Line für Suzuki/Kawasaki/Yamaha/Honda (Arduino) | Referenz, falls ältere K-Line-Motorräder dazukommen |
| [fpoussin/MotoLink](https://github.com/fpoussin/MotoLink) (101★, seit 2020 ruhig) | K-Line/CAN-Interface + Benzin-Mapping für Honda/Kawasaki | Historisch |

**Fazit:** Ein offenes Diagnoseprogramm für **Voge** (oder Loncin) gibt es auf GitHub nicht. Genau diese Lücke kann BikeFunk füllen.

**Ideen, die wir übernehmen könnten (selbst geschrieben):**
1. Mini-Diagramme zu den Live-Werten
2. Gespeicherte Testmodus-Mitschnitte wieder laden und offline auswerten
3. Fahrzeugprofile (z. B. „Voge 525 DSX“) mit dem, was bestätigt funktioniert
4. Später, nur mit Belegen vom echten Motorrad: Service-Reset nach dem openmoto-Muster
   (Schreiben nur mit Bestätigung und Rücklesen)

## Quellen

- https://us.autotuner.com/blogs/news/bosch-mse9-0-cfmoto-loncin-voge-zontes-and-zxmoto
- https://www.douyin.com/shipin/7533061289242495022
- https://etechtools.co.uk/en-gb/product/maxidiagnosis-xp421-voge-scanner
- https://premium-diagnostics.com.au/collections/motorcycle-scan-tools/products/obdstar-ms80-intelligent-motorcycle-diagnostic-scan-tool
- https://sdprog.com/en/produkt/motorcycle-obd2-diagnostics-software-sdprog/
- https://support.obdlink.com/support/solutions/articles/43000701308-do-obdlink-adapters-work-on-motorcycles-
- https://obdadvisor.com/car-scanner-elm-obd2-review/
- https://github.com/zexigg/mse6-nk250-toolkit
- https://2wheelshero.com/en-us/products/xecu-voge-valico-525-dsx-23-24-ecu-racing-remap-including-4-maps

---

## Echte Voge-Messung + Recherche (13.12.2026)

**Erste echte Auslesung einer Voge (via BLE-ELM327, Motor lief):**
- Protokoll automatisch erkannt: `ATDPN → A6` = ISO 15765-4 **CAN, 11 Bit, 500 kBit/s**.
- Motorsteuergerät antwortet auf Standard-OBD2 (Adresse 7E8). Live-Daten plausibel:
  Drehzahl ~1650–1710 U/min, Kühlmittel 25→27 °C, Saugrohrdruck 53 kPa (Leerlauf),
  Zündung ~13° v. OT, Luftdruck 97 kPa, Spannung 11,1 V (Zündung) → 13,5 V (Motor, lädt).
- Unterstützte PIDs laut Bitmaske (0100/0120/0140/0160 = BE3EB813 / 80022001 / 00088001 / 00000002):
  01,03,04,05,06,07,0B,0C,0D,0E,0F,11,13,14,15,1C,1F,20,21,2F,33,4D,51,60,7F.
  → Gemischkorrektur (06/07) und Lambda-Spannung (14) werden unterstützt, fehlten in der App → ergänzt.
- 3 gespeicherte Fehler (`43 03 0031 0261 1138`): **P0031** (Lambda-Heizung Spannung zu niedrig,
  per Freeze-Frame als Auslöser bestätigt), **P0261** (Einspritzventil Zyl. 1 Signal zu niedrig),
  **P1138** (herstellerspezifisch).
- **CAN mithören (ATMA) = 0 Rahmen.** Normal: Der OBD-Diagnose-CAN ist Frage-Antwort und sendet
  im Leerlauf nichts. Der „lebendige" Fahrzeug-CAN liegt bei Motorrädern meist auf einem eigenen Bus,
  nicht am OBD-Stecker.

**Recherche-Ergebnisse:**
- **P1138** ist herstellerspezifisch und nicht öffentlich für Loncin/Voge dokumentiert. Bei anderen
  Herstellern uneinheitlich (Paccar: „Lambdasonden-Heizung – Spannung zu niedrig/Kurzschluss nach Masse";
  PSA-Diesel: Kraftstoffdruck-Magnetventil; Nissan: Drallklappe). Auffällig: P0031 und P1138 traten
  zusammen auf und zeigen beide Richtung Lambdasonde-1-Heizung – aber ohne Voge-Unterlagen nicht bestätigt.
- **Voge-ABS** ist laut Handbuch ein Bosch-System (unter der Batterie), mit eigenem Diagnosestecker.
  Kein öffentliches Protokoll gefunden. Erreichbarkeit über den OBD-Stecker nur per aktivem
  „Steuergeräte suchen" (Adressen 700–7F7) testbar, nicht durch Mithören.
- Hinweis: Manche größeren Voge (500DS/900DSX) nutzen BMW-F-Serie-abgeleitete Technik; die 525 basiert
  auf Loncin mit Bosch-MSE.

Quellen: Voge 525 DSX Handbuch (vogefrance.fr), Wikipedia „Voge (motorcycle brand)",
Bosch ADS 525X Guide, diverse P1138-Foreneinträge (markenübergreifend).

---

## Steuergeräte-Recherche + K-Line-Studio-Orientierung (13.12.2026)

**Motorrad-Steuergeräte & Adressen:** Nur die OBD-Adressen 0x7E0–0x7E7 (Anfrage) /
0x7E8–0x7EF (Antwort) und 0x7DF (Broadcast) sind genormt. Alles Weitere (ABS, Cockpit,
Wegfahrsperre, IMU/Schräglage, TPMS, Quickshifter) ist herstellerabhängig – teils auf
eigenen Bussen, die nicht am OBD-Stecker liegen. Beispiele aus Foren: Triumph-Immobilizer
auf ID 0x591, ABS auf 0xD0 – also außerhalb des OBD-Bereichs. Konsequenz: BikeFunk benennt
die bekannten Adressen (mit „häufig"-Hinweis) und findet per aktiver Suche alles, was im
Bereich 0x700–0x7F7 antwortet; einen markenübergreifenden festen Adressplan gibt es nicht.

**K-Line Studio als Vorbild (Avalonia/.NET-App des Nutzers):** Zeigt einen klassischen
**Auto-Scan** im VAG-Stil – je Steuergerät Nummer + Name (z. B. „01 Motorelektronik",
„03 ABS/ESP", „17 Kombiinstrument"), Teilenummer, Protokoll, Codierung, und je Fehler:
Code + Klartext + Fehlerart + sporadisch-Kennzeichnung + **Lösungsvorschlag**. Fehlende
Steuergeräte: „antwortet nicht". Übernehmenswert für BikeFunk:
1. Testmodus-Ergebnis als Auto-Scan darstellen (Steuergerät → Antwort/Fehler, sonst „antwortet nicht").
2. **Lösungsvorschlag** je Fehlercode ergänzen (kurzer Reparaturhinweis).
3. Begriffe angleichen: „Steuergeräte", „gespeichert/sporadisch", „Codierung", „Lösungsvorschlag".

Quellen: Pulse Security (Ducati CAN), Triumph-Tiger-Forum, FXTUL-M4-Produktseite,
nimbustan CAN-Bus-Guide, Wikipedia „CAN bus".

---

## Honda-PGM-FI-Blink-Codes + Modell-Datenbank erweitert (13.12.2026)

Honda-Blink-Codes gegen das Werkstatthandbuch der CBR954RR (2002) abgeglichen
(manualslib, Abschnitt „PGM-FI Self-Diagnosis MIL Failure Codes"): bestätigt
1/2 MAP, 7 ECT, 8 TP, 9 IAT, 11 VSS, 12–15 Einspritzventile, 18 Nockenwelle,
19 Zündimpuls, 21 Lambdasonde, 23 Lambda-Heizung, 33 E2PROM, 34/35 EGCV.
Ergänzt (modellübergreifend verbreitet, mit Vorbehalt): 25 Klopfsensor,
29 IACV, 48 Lambda mager/fett, 54 Schräglagensensor. Lange Blinks = 10, kurze = 1.
Die genaue Bedeutung variiert je Modell/Baujahr – im Zweifel das modellspezifische
Handbuch prüfen.

Modell-Datenbank (models.py) auf 14 Einträge erweitert: Honda (Transalp-Reihe,
Africa Twin, NC/CB/CBR, ältere Vergaser), Yamaha/Suzuki/Kawasaki/KTM/BMW
(allgemeine Diagnose-Einordnung) und „jedes Euro-5-Motorrad = OBD2". Kernaussage
überall ehrlich: Vergaser = keine Diagnose, FI vor Euro 5 = meist markeneigene
Blink-/Werkstatt-Diagnose, Euro 5 (ab 2020) = genormtes OBD2.
