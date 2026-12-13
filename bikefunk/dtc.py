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
