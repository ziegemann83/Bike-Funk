"""Fahrzeug-Wissen: was bei welchem Motorrad an Diagnose überhaupt möglich ist.

Nicht jedes Motorrad lässt sich mit einem OBD-Adapter auslesen. Ältere Modelle
sind vergasergespeist und haben gar kein Steuergerät; manche Honda-Einspritzer
melden Fehler nur über **Blink-Codes** der Motorkontrollleuchte (kein OBD/ELM327);
OBD2 gibt es bei Motorrädern erst ab ca. 2015 (Euro 4/5). Dieses Modul sagt
ehrlich, was geht – damit niemand vergeblich einen Adapter ansteckt.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ModelInfo:
    brand: str
    model: str
    years: str
    fuel: str          # "Vergaser" | "Einspritzung (PGM-FI)" | "Einspritzung"
    diagnosis: str     # kurze Einordnung
    note: str          # was konkret zu tun ist


# Kleine, ehrliche Wissensbasis. Kein Anspruch auf Vollständigkeit – die Angaben
# sind nach bestem Wissen recherchiert; im Zweifel das Werkstatthandbuch prüfen.
MODELS: list[ModelInfo] = [
    ModelInfo(
        "Honda", "Transalp XL600V", "1987–2000", "Vergaser",
        "Kein Diagnoseanschluss, kein Fehlerspeicher.",
        "Vergaser-Modell ohne Motorsteuergerät – ein OBD-Adapter findet hier nichts. "
        "Diagnose nur manuell: Vergaser synchronisieren, Zündspulen/Sensoren mit dem "
        "Multimeter prüfen, CDI-Zündbox kontrollieren.",
    ),
    ModelInfo(
        "Honda", "Transalp XL650V", "2000–2007", "Vergaser",
        "Kein Diagnoseanschluss, kein Fehlerspeicher.",
        "Ebenfalls Vergaser (647 cm³) ohne Steuergerät – mit OBD nicht auslesbar. "
        "Diagnose manuell wie beim XL600V.",
    ),
    ModelInfo(
        "Honda", "Transalp XL700V", "2008–2013", "Einspritzung (PGM-FI)",
        "Blink-Codes der Motorkontrollleuchte – kein OBD/ELM327.",
        "Erste Einspritz-Transalp. Fehler werden über die blinkende MIL ausgegeben "
        "(Service-Stecker unter der Sitzbank brücken, Zündung an, Blinks zählen). "
        "Kein genormtes OBD2. Nutze den Blink-Code-Entschlüssler in BikeFunk.",
    ),
    ModelInfo(
        "Honda", "Transalp XL750", "2023+", "Einspritzung",
        "Moderne Elektronik, OBD2-nah.",
        "Neue Generation mit moderner Diagnose – über den Diagnosestecker meist per "
        "CAN auslesbar. Im Testmodus »Steuergeräte suchen« probieren.",
    ),
    ModelInfo(
        "Honda", "Africa Twin CRF1000L/1100L", "2016+", "Einspritzung",
        "Honda-Diagnose über CAN am Diagnosestecker.",
        "Moderne Honda mit CAN-Diagnose. Mit OBD-Adapter meist Fehler/Live-Daten lesbar; "
        "im Testmodus »Steuergeräte suchen« probieren. Voller Umfang nur mit Honda HDS.",
    ),
    ModelInfo(
        "Honda", "NC700/NC750, CB500F, CBR500R u. a.", "2012+", "Einspritzung",
        "PGM-FI; je nach Baujahr Blink-Codes oder CAN-Diagnose.",
        "Vor ca. 2016 oft nur Blink-Codes (Service-Stecker), danach zunehmend CAN. "
        "OBD2 genormt erst ab Euro-4/5. Blink-Code-Entschlüssler unten nutzen.",
    ),
    ModelInfo(
        "Honda", "ältere Vergaser-Modelle (CB, XL, Africa Twin RD04/07 …)", "bis ~2005", "Vergaser",
        "Kein Steuergerät, keine Diagnose.",
        "Vergaser-Hondas haben kein Motorsteuergerät – mit OBD nichts auslesbar. "
        "Nur manuelle Prüfungen (Vergaser, Zündung, Sensoren mit Multimeter).",
    ),
    ModelInfo(
        "Yamaha", "allgemein (Einspritzer)", "ca. 2006–2019", "Einspritzung",
        "Eigener Diagnose-Modus im Display (Fehlercodes), kein OBD.",
        "Viele FI-Yamahas zeigen Codes über den »Diagnostic Mode« des Kombiinstruments "
        "oder einen Werkstatt-Stecker. Erst Euro-5-Modelle (ab ~2020) sprechen OBD2.",
    ),
    ModelInfo(
        "Suzuki", "allgemein (Einspritzer)", "ca. 2005–2019", "Einspritzung",
        "»Dealer Mode« über Kupplung – FI-Leuchte blinkt Codes; kein OBD.",
        "Bei vielen EFI-Suzukis brückt man eine Diagnose-Kupplung, dann blinkt die "
        "FI-Lampe den Code. Echtes OBD2 erst bei Euro-5-Modellen (ab ~2020).",
    ),
    ModelInfo(
        "Kawasaki", "allgemein (Einspritzer)", "ca. 2008–2019", "Einspritzung",
        "Werkstatt-Tool (KDS); Euro-5-Modelle OBD2.",
        "Ältere FI-Kawasakis brauchen das Händler-Tool (KDS). Euro-5-Modelle (ab ~2020) "
        "sind über den Diagnosestecker per OBD2 auslesbar – im Testmodus probieren.",
    ),
    ModelInfo(
        "KTM / Husqvarna", "allgemein (Einspritzer)", "ca. 2008+", "Einspritzung",
        "CAN-Diagnose; teils OBD2-kompatibel.",
        "Diagnose über CAN; voller Umfang nur mit dem Händler-Tool. Fehlercodes/Live-Daten "
        "oft per OBD-Adapter lesbar – im Testmodus »Steuergeräte suchen«.",
    ),
    ModelInfo(
        "BMW Motorrad", "allgemein", "K-Line bis ~2010, danach CAN", "Einspritzung",
        "Runder 10-poliger Stecker oder OBD; eigenes BMW-Protokoll.",
        "Ältere BMW über K-Line (10-poliger Rundstecker), neuere über CAN. Voller Umfang "
        "nur mit GS-911/BMW-Tool; Basisdaten teils per OBD-Adapter.",
    ),
    ModelInfo(
        "Voge", "525 / 300 / 650 (Euro 5)", "ab 2021", "Einspritzung",
        "OBD2 über CAN (ISO 15765-4) am Motorsteuergerät.",
        "Motorsteuergerät spricht normales OBD2 – voll von BikeFunk unterstützt. "
        "ABS ist Bosch mit eigenem Protokoll (nur im Testmodus ansprechbar).",
    ),
    ModelInfo(
        "Allgemein", "jedes Euro-5-Motorrad", "ab 2020", "Einspritzung",
        "OBD2 über CAN gesetzlich vorgeschrieben.",
        "Seit Euro 5 muss das Motorsteuergerät genormtes OBD2 können – diese Bikes sind "
        "von BikeFunk voll unterstützt. Zubehör (ABS, TFT) spricht oft eigene Protokolle.",
    ),
]


# Verbreitete Honda-PGM-FI-Blink-Codes (MIL). Lange Blinks zählen 10, kurze 1
# (2 lang + 1 kurz = 21). Die genaue Bedeutung kann je Modell abweichen – im
# Zweifel das Werkstatthandbuch des Modells prüfen.
HONDA_BLINK: dict[int, str] = {
    1: "MAP-Sensor (Saugrohrdruck) – Leitung/Signal",
    2: "MAP-Sensor – Signalbereich",
    7: "Kühlmitteltemperatur-Sensor (ECT)",
    8: "Drosselklappensensor (TP)",
    9: "Ansauglufttemperatur-Sensor (IAT)",
    11: "Geschwindigkeitssensor (VSS)",
    12: "Einspritzventil Zylinder 1",
    13: "Einspritzventil Zylinder 2",
    14: "Einspritzventil Zylinder 3",
    15: "Einspritzventil Zylinder 4",
    18: "Nockenwellensensor (Cam-Impulsgeber)",
    19: "Zündimpulsgeber (Kurbelwelle)",
    21: "Lambdasonde (HO2S)",
    23: "Lambdasonden-Heizung",
    25: "Klopfsensor",
    29: "Leerlaufsteller (IACV)",
    33: "Motorsteuergerät (ECM/PCM, E2PROM-Speicher)",
    34: "Abgasregelklappe/Luftansaugventil (EGCV) – Servo-Spannung",
    35: "Abgasregelklappe/Luftansaugventil (EGCV) – Servomotor",
    48: "Lambdasonde – Gemisch zu mager oder fett",
    54: "Schräglagensensor (Bank Angle)",
}


def decode_honda_blink(code: int) -> str:
    """Bedeutung eines Honda-Blink-Codes – oder ein ehrlicher Hinweis."""
    if code in HONDA_BLINK:
        return HONDA_BLINK[code]
    return ("Unbekannter/modellspezifischer Code – bitte im Werkstatthandbuch des "
            "Modells nachsehen. (Lange Blinks = 10, kurze = 1.)")


def find_models(query: str) -> list[ModelInfo]:
    """Sucht Modelle nach Marke/Name (Teiltext, Groß-/Kleinschreibung egal)."""
    q = query.strip().lower()
    if not q:
        return list(MODELS)
    return [m for m in MODELS if q in f"{m.brand} {m.model} {m.years}".lower()]
