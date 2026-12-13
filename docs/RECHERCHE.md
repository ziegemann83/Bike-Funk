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
