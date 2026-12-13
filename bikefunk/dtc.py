"""Fehlercodes (DTC) dekodieren und erklären – generische Codes nach SAE J2012."""

from __future__ import annotations


def decode_dtc(b1: int, b2: int) -> str:
    letter = "PCBU"[b1 >> 6]
    return f"{letter}{(b1 >> 4) & 0x3}{b1 & 0xF:X}{b2:02X}"


DESCRIPTIONS = {
    "P0010": "Nockenwellenversteller Stromkreis (Bank 1)",
    "P0030": "Lambdasonde 1 Heizung Stromkreis",
    "P0031": "Lambdasonde 1 Heizung – Spannung zu niedrig",
    "P0032": "Lambdasonde 1 Heizung – Spannung zu hoch",
    "P0100": "Luftmassenmesser Stromkreis",
    "P0105": "Saugrohrdrucksensor (MAP) Stromkreis",
    "P0106": "Saugrohrdrucksensor (MAP) Messbereich/Funktion",
    "P0107": "Saugrohrdrucksensor (MAP) – Signal zu niedrig",
    "P0108": "Saugrohrdrucksensor (MAP) – Signal zu hoch",
    "P0110": "Ansauglufttemperatursensor Stromkreis",
    "P0112": "Ansauglufttemperatursensor – Signal zu niedrig",
    "P0113": "Ansauglufttemperatursensor – Signal zu hoch",
    "P0115": "Kühlmitteltemperatursensor Stromkreis",
    "P0116": "Kühlmitteltemperatursensor Messbereich/Funktion",
    "P0117": "Kühlmitteltemperatursensor – Signal zu niedrig",
    "P0118": "Kühlmitteltemperatursensor – Signal zu hoch",
    "P0120": "Drosselklappensensor (TPS) Stromkreis",
    "P0121": "Drosselklappensensor (TPS) Messbereich/Funktion",
    "P0122": "Drosselklappensensor (TPS) – Signal zu niedrig",
    "P0123": "Drosselklappensensor (TPS) – Signal zu hoch",
    "P0130": "Lambdasonde 1 Stromkreis",
    "P0131": "Lambdasonde 1 – Spannung zu niedrig",
    "P0132": "Lambdasonde 1 – Spannung zu hoch",
    "P0133": "Lambdasonde 1 – Reaktion zu langsam",
    "P0134": "Lambdasonde 1 – keine Aktivität",
    "P0135": "Lambdasonde 1 Heizung Stromkreis",
    "P0136": "Lambdasonde 2 Stromkreis",
    "P0037": "Lambdasonde 2 Heizung – Spannung zu niedrig",
    "P0038": "Lambdasonde 2 Heizung – Spannung zu hoch",
    "P0141": "Lambdasonde 2 Heizung Stromkreis",
    "P0170": "Gemischregelung (Bank 1)",
    "P0171": "Gemisch zu mager (Bank 1)",
    "P0172": "Gemisch zu fett (Bank 1)",
    "P0201": "Einspritzventil Zylinder 1 Stromkreis",
    "P0202": "Einspritzventil Zylinder 2 Stromkreis",
    "P0203": "Einspritzventil Zylinder 3 Stromkreis",
    "P0204": "Einspritzventil Zylinder 4 Stromkreis",
    "P0261": "Einspritzventil Zylinder 1 – Signal zu niedrig",
    "P0262": "Einspritzventil Zylinder 1 – Signal zu hoch",
    "P0264": "Einspritzventil Zylinder 2 – Signal zu niedrig",
    "P0265": "Einspritzventil Zylinder 2 – Signal zu hoch",
    "P0267": "Einspritzventil Zylinder 3 – Signal zu niedrig",
    "P0268": "Einspritzventil Zylinder 3 – Signal zu hoch",
    "P0270": "Einspritzventil Zylinder 4 – Signal zu niedrig",
    "P0271": "Einspritzventil Zylinder 4 – Signal zu hoch",
    "P0230": "Kraftstoffpumpe Primärstromkreis",
    "P0300": "Zündaussetzer erkannt (mehrere/zufällige Zylinder)",
    "P0301": "Zündaussetzer Zylinder 1",
    "P0302": "Zündaussetzer Zylinder 2",
    "P0303": "Zündaussetzer Zylinder 3",
    "P0304": "Zündaussetzer Zylinder 4",
    "P0320": "Kurbelwellensensor / Drehzahlgeber Stromkreis",
    "P0325": "Klopfsensor 1 Stromkreis",
    "P0335": "Kurbelwellenpositionssensor Stromkreis",
    "P0336": "Kurbelwellenpositionssensor Messbereich/Funktion",
    "P0340": "Nockenwellenpositionssensor Stromkreis",
    "P0351": "Zündspule A Primär-/Sekundärstromkreis",
    "P0352": "Zündspule B Primär-/Sekundärstromkreis",
    "P0420": "Katalysator Wirkungsgrad unter Schwellwert",
    "P0440": "Kraftstoffverdunstungssystem (EVAP)",
    "P0443": "Tankentlüftungsventil Stromkreis",
    "P0500": "Geschwindigkeitssensor",
    "P0501": "Geschwindigkeitssensor Messbereich/Funktion",
    "P0505": "Leerlaufregelung",
    "P0506": "Leerlaufdrehzahl niedriger als erwartet",
    "P0507": "Leerlaufdrehzahl höher als erwartet",
    "P0508": "Leerlaufregelventil – Signal zu niedrig",
    "P0509": "Leerlaufregelventil – Signal zu hoch",
    "P0560": "Systemspannung",
    "P0562": "Systemspannung zu niedrig (Batterie/Laderegler prüfen)",
    "P0563": "Systemspannung zu hoch (Laderegler prüfen)",
    "P0600": "Kommunikationsfehler serieller Datenbus",
    "P0601": "Steuergerät Speicher-Prüfsummenfehler",
    "P0604": "Steuergerät RAM-Fehler",
    "P0605": "Steuergerät ROM-Fehler",
    "P0606": "Steuergerät Prozessorfehler",
    "P0627": "Kraftstoffpumpe Steuerkreis offen",
    "P0650": "Motorkontrollleuchte (MIL) Steuerkreis",
    "P0700": "Getriebesteuerung – Fehler gespeichert",
    "P0705": "Gangsensor / Getriebebereichssensor Stromkreis",
    "P0850": "Leerlauf-/Neutralschalter Eingangskreis",
    "P2100": "Drosselklappenantrieb Steuerkreis offen",
    "P2135": "Drosselklappen-/Gasgriffsensor Signale unplausibel",
    "P2138": "Gasgriffsensor (APP) Signale unplausibel",
    "P2195": "Lambdasonde 1 Signal hängt mager",
    "P2196": "Lambdasonde 1 Signal hängt fett",
    "C0035": "Raddrehzahlsensor vorn – Stromkreis/Signal",
    "C0040": "Raddrehzahlsensor hinten – Stromkreis/Signal",
    "C0110": "ABS-Hydraulikpumpe / Motor – Stromkreis",
    "C0121": "ABS-Magnetventil – Stromkreis",
    "C0200": "Raddrehzahlsensor – Signal unplausibel",
    "U0001": "CAN-Bus Hochgeschwindigkeit Kommunikationsfehler",
    "U0100": "Keine Kommunikation mit dem Motorsteuergerät",
    "U0121": "Keine Kommunikation mit dem ABS-Steuergerät",
    "U0155": "Keine Kommunikation mit dem Kombiinstrument",
}

_GROUPS = {
    "P00": "Luft-/Kraftstoffzumessung, Zusatz-Emissionskontrolle",
    "P01": "Luft-/Kraftstoffzumessung",
    "P02": "Luft-/Kraftstoffzumessung (Einspritzkreis)",
    "P03": "Zündsystem oder Zündaussetzer",
    "P04": "Zusätzliche Emissionskontrolle",
    "P05": "Geschwindigkeit, Leerlaufregelung, Hilfseingänge",
    "P06": "Steuergerät und Ausgänge",
    "P07": "Getriebe",
    "P08": "Getriebe",
    "P2": "Antriebsstrang (generisch, erweitert)",
    "C": "Fahrwerk (z. B. ABS)",
    "B": "Karosserie",
    "U": "Netzwerk/Kommunikation",
}


def describe(code: str) -> str:
    if code in DESCRIPTIONS:
        return DESCRIPTIONS[code]
    if len(code) == 5 and code[1] in "13":
        return "Herstellerspezifischer Code – Bedeutung im Voge-/Loncin-Werkstatthandbuch nachschlagen"
    for prefix in (code[:3], code[:2], code[:1]):
        if prefix in _GROUPS:
            return f"Nicht in der Datenbank – Bereich: {_GROUPS[prefix]}"
    return "Unbekannter Code"


# Lösungsvorschläge (Reparaturhinweise) nach Fehler-Familie – wie bei K-Line Studio.
# Bewusst nach Teilsystem gruppiert statt je Code, damit die Hinweise gepflegt
# bleiben. Ein Vorschlag ersetzt keine Fehlersuche: er sagt, wo man anfängt.
def solution(code: str) -> str:
    """Kurzer Reparaturhinweis zu einem DTC – wo die Fehlersuche beginnt."""
    code = code.strip().upper().split("-")[0]
    if not code:
        return ""

    def _in(start: str, end: str) -> bool:
        return start <= code <= end

    # Spannung / Bordnetz – passt zu schwacher Batterie
    if code in ("P0560", "P0562", "P0563"):
        return ("Batterie, Laderegler und Masseverbindungen prüfen. Low-Codes treten oft "
                "zusammen bei schwacher Batterie auf – erst laden, dann neu auslesen.")
    # Lambdasonden-Heizung
    if code in ("P0030", "P0031", "P0032", "P0135", "P0037", "P0038", "P0141"):
        return "Lambdasonde, Heizungskabel und Stecker prüfen; Sicherung/Spannungsversorgung kontrollieren."
    # Lambdasonden-Signal / Gemisch
    if _in("P0130", "P0134") or code in ("P0170", "P0171", "P0172", "P2195", "P2196"):
        return "Lambdasonde, Kabel und Masse prüfen; auf Falschluft und Gemisch (mager/fett) achten."
    # MAP
    if _in("P0105", "P0108"):
        return "MAP-Sensor, Unterdruckschlauch und Stecker prüfen."
    # Ansaugluft
    if _in("P0110", "P0113"):
        return "Ansauglufttemperatur-Sensor und Stecker prüfen."
    # Kühlmittel
    if _in("P0115", "P0118"):
        return "Kühlmitteltemperatur-Sensor und Stecker prüfen; Kühlmittelstand kontrollieren."
    # Drosselklappe / Gasgriff
    if _in("P0120", "P0123") or code in ("P2100", "P2135", "P2138"):
        return "Drosselklappen-/Gasgriffsensor und Stecker prüfen, ggf. Grundeinstellung durchführen."
    # Einspritzventile
    if _in("P0201", "P0204") or _in("P0261", "P0271"):
        return "Einspritzventil, Stecker und Kabel prüfen; Spulenwiderstand messen."
    # Zündung / Aussetzer
    if _in("P0300", "P0304") or code in ("P0351", "P0352"):
        return "Zündkerzen, Zündspulen und Stecker prüfen; Benzinqualität und Kompression beachten."
    # Kurbel-/Nockenwelle
    if code in ("P0320", "P0335", "P0336", "P0340"):
        return "Impulsgeber (Kurbel-/Nockenwelle), Luftspalt und Stecker prüfen."
    # Klopfsensor
    if code == "P0325":
        return "Klopfsensor, Anzugsmoment und Stecker prüfen."
    # Kraftstoffpumpe
    if code in ("P0230", "P0627"):
        return "Kraftstoffpumpe, Relais und Förderdruck prüfen."
    # Leerlauf
    if _in("P0505", "P0509"):
        return "Leerlaufsteller reinigen/prüfen; auf Falschluft achten."
    # Abgas / Tankentlüftung
    if code in ("P0420", "P0440", "P0443"):
        return "Abgas-/Tankentlüftungssystem prüfen; fürs Fahren meist unkritisch."
    # Geschwindigkeit
    if code in ("P0500", "P0501"):
        return "Geschwindigkeitssensor und Stecker prüfen."
    # Steuergerät
    if _in("P0600", "P0606"):
        return "Masse und Spannungsversorgung des Steuergeräts prüfen; ECU-Defekt ist selten."
    # Getriebe / Gang
    if code in ("P0700", "P0705", "P0850"):
        return "Gang-/Leerlaufsensor und Stecker prüfen."
    # ABS
    if code.startswith("C"):
        return "Raddrehzahlsensor, Polrad/Luftspalt und Stecker prüfen; Sensorkabel auf Scheuern kontrollieren."
    # Kommunikation / Netzwerk
    if code.startswith("U"):
        return "CAN-Verkabelung, Stecker und Massepunkte prüfen; Spannungsversorgung der Steuergeräte kontrollieren."
    # Herstellerspezifisch
    if len(code) == 5 and code[1] in "13":
        return "Herstellerspezifisch – Vorgehen im Voge-/Loncin-Werkstatthandbuch nachschlagen."
    return ""
