"""Fehlercodes (DTC) dekodieren und erklären – generische Codes nach SAE J2012.

Abgedeckt sind die genormten Codes (P0…, C0…, U0…), die bei jedem Hersteller
dieselbe Bedeutung haben. Herstellerspezifische Codes (P1/P3/C1/U1 …) sind NICHT
öffentlich genormt und je Marke verschieden – dafür gibt es nur einen ehrlichen
Hinweis aufs Werkstatthandbuch.
"""

from __future__ import annotations


def decode_dtc(b1: int, b2: int) -> str:
    letter = "PCBU"[b1 >> 6]
    return f"{letter}{(b1 >> 4) & 0x3}{b1 & 0xF:X}{b2:02X}"


DESCRIPTIONS = {
    # --- P00xx: Luft-/Kraftstoffzumessung, Zusatz-Emissionskontrolle ---
    "P0010": "Nockenwellenversteller A Stromkreis (Bank 1)",
    "P0011": "Nockenwelle A Steuerzeiten zu weit vor (Bank 1)",
    "P0012": "Nockenwelle A Steuerzeiten zu weit nach (Bank 1)",
    "P0013": "Nockenwellenversteller B Stromkreis (Bank 1)",
    "P0014": "Nockenwelle B Steuerzeiten zu weit vor (Bank 1)",
    "P0016": "Kurbelwelle/Nockenwelle Zuordnung (Bank 1, Sensor A)",
    "P0017": "Kurbelwelle/Nockenwelle Zuordnung (Bank 1, Sensor B)",
    "P0030": "Lambdasonde 1 Heizung Stromkreis (Bank 1)",
    "P0031": "Lambdasonde 1 Heizung – Spannung zu niedrig (Bank 1)",
    "P0032": "Lambdasonde 1 Heizung – Spannung zu hoch (Bank 1)",
    "P0036": "Lambdasonde 2 Heizung Stromkreis (Bank 1)",
    "P0037": "Lambdasonde 2 Heizung – Spannung zu niedrig (Bank 1)",
    "P0038": "Lambdasonde 2 Heizung – Spannung zu hoch (Bank 1)",
    "P0050": "Lambdasonde 1 Heizung Stromkreis (Bank 2)",
    "P0053": "Lambdasonde 1 Heizung Widerstand (Bank 1)",
    "P0068": "MAP/MAF gegen Drosselklappe unplausibel",
    "P0070": "Umgebungslufttemperatur-Sensor Stromkreis",
    "P0071": "Umgebungslufttemperatur-Sensor Messbereich/Funktion",
    # --- P01xx: Luft-/Kraftstoffzumessung ---
    "P0100": "Luftmassenmesser (MAF) Stromkreis",
    "P0101": "Luftmassenmesser (MAF) Messbereich/Funktion",
    "P0102": "Luftmassenmesser (MAF) – Signal zu niedrig",
    "P0103": "Luftmassenmesser (MAF) – Signal zu hoch",
    "P0105": "Saugrohrdrucksensor (MAP) Stromkreis",
    "P0106": "Saugrohrdrucksensor (MAP) Messbereich/Funktion",
    "P0107": "Saugrohrdrucksensor (MAP) – Signal zu niedrig",
    "P0108": "Saugrohrdrucksensor (MAP) – Signal zu hoch",
    "P0109": "Saugrohrdrucksensor (MAP) – Signal aussetzend",
    "P0110": "Ansauglufttemperatursensor Stromkreis",
    "P0111": "Ansauglufttemperatursensor Messbereich/Funktion",
    "P0112": "Ansauglufttemperatursensor – Signal zu niedrig",
    "P0113": "Ansauglufttemperatursensor – Signal zu hoch",
    "P0114": "Ansauglufttemperatursensor – Signal aussetzend",
    "P0115": "Kühlmitteltemperatursensor Stromkreis",
    "P0116": "Kühlmitteltemperatursensor Messbereich/Funktion",
    "P0117": "Kühlmitteltemperatursensor – Signal zu niedrig",
    "P0118": "Kühlmitteltemperatursensor – Signal zu hoch",
    "P0119": "Kühlmitteltemperatursensor – Signal aussetzend",
    "P0120": "Drosselklappensensor (TPS) A Stromkreis",
    "P0121": "Drosselklappensensor (TPS) A Messbereich/Funktion",
    "P0122": "Drosselklappensensor (TPS) A – Signal zu niedrig",
    "P0123": "Drosselklappensensor (TPS) A – Signal zu hoch",
    "P0124": "Drosselklappensensor (TPS) A – Signal aussetzend",
    "P0125": "Kühlmitteltemperatur zu niedrig für Regelbetrieb",
    "P0128": "Kühlmittelthermostat (Temperatur unter Sollwert)",
    "P0130": "Lambdasonde 1 Stromkreis (Bank 1)",
    "P0131": "Lambdasonde 1 – Spannung zu niedrig (Bank 1)",
    "P0132": "Lambdasonde 1 – Spannung zu hoch (Bank 1)",
    "P0133": "Lambdasonde 1 – Reaktion zu langsam (Bank 1)",
    "P0134": "Lambdasonde 1 – keine Aktivität (Bank 1)",
    "P0135": "Lambdasonde 1 Heizung Stromkreis (Bank 1)",
    "P0136": "Lambdasonde 2 Stromkreis (Bank 1)",
    "P0137": "Lambdasonde 2 – Spannung zu niedrig (Bank 1)",
    "P0138": "Lambdasonde 2 – Spannung zu hoch (Bank 1)",
    "P0140": "Lambdasonde 2 – keine Aktivität (Bank 1)",
    "P0141": "Lambdasonde 2 Heizung Stromkreis (Bank 1)",
    "P0150": "Lambdasonde 1 Stromkreis (Bank 2)",
    "P0160": "Lambdasonde 2 – keine Aktivität (Bank 2)",
    "P0170": "Gemischregelung (Bank 1)",
    "P0171": "Gemisch zu mager (Bank 1)",
    "P0172": "Gemisch zu fett (Bank 1)",
    "P0173": "Gemischregelung (Bank 2)",
    "P0174": "Gemisch zu mager (Bank 2)",
    "P0175": "Gemisch zu fett (Bank 2)",
    "P0190": "Kraftstoffdrucksensor Stromkreis",
    "P0191": "Kraftstoffdrucksensor Messbereich/Funktion",
    "P0192": "Kraftstoffdrucksensor – Signal zu niedrig",
    "P0193": "Kraftstoffdrucksensor – Signal zu hoch",
    # --- P02xx: Einspritzkreis ---
    "P0201": "Einspritzventil Zylinder 1 Stromkreis",
    "P0202": "Einspritzventil Zylinder 2 Stromkreis",
    "P0203": "Einspritzventil Zylinder 3 Stromkreis",
    "P0204": "Einspritzventil Zylinder 4 Stromkreis",
    "P0205": "Einspritzventil Zylinder 5 Stromkreis",
    "P0206": "Einspritzventil Zylinder 6 Stromkreis",
    "P0219": "Motor-Überdrehzahl",
    "P0220": "Drosselklappensensor (TPS) B Stromkreis",
    "P0222": "Drosselklappensensor (TPS) B – Signal zu niedrig",
    "P0223": "Drosselklappensensor (TPS) B – Signal zu hoch",
    "P0230": "Kraftstoffpumpe Primärstromkreis",
    "P0231": "Kraftstoffpumpe Sekundärkreis – Signal zu niedrig",
    "P0232": "Kraftstoffpumpe Sekundärkreis – Signal zu hoch",
    "P0261": "Einspritzventil Zylinder 1 – Signal zu niedrig",
    "P0262": "Einspritzventil Zylinder 1 – Signal zu hoch",
    "P0264": "Einspritzventil Zylinder 2 – Signal zu niedrig",
    "P0265": "Einspritzventil Zylinder 2 – Signal zu hoch",
    "P0267": "Einspritzventil Zylinder 3 – Signal zu niedrig",
    "P0268": "Einspritzventil Zylinder 3 – Signal zu hoch",
    "P0270": "Einspritzventil Zylinder 4 – Signal zu niedrig",
    "P0271": "Einspritzventil Zylinder 4 – Signal zu hoch",
    "P0273": "Einspritzventil Zylinder 5 – Signal zu niedrig",
    "P0276": "Einspritzventil Zylinder 6 – Signal zu niedrig",
    # --- P03xx: Zündsystem / Zündaussetzer ---
    "P0300": "Zündaussetzer erkannt (mehrere/zufällige Zylinder)",
    "P0301": "Zündaussetzer Zylinder 1",
    "P0302": "Zündaussetzer Zylinder 2",
    "P0303": "Zündaussetzer Zylinder 3",
    "P0304": "Zündaussetzer Zylinder 4",
    "P0305": "Zündaussetzer Zylinder 5",
    "P0306": "Zündaussetzer Zylinder 6",
    "P0313": "Zündaussetzer bei niedrigem Kraftstoffstand",
    "P0315": "Kurbelwellenposition – Variation nicht gelernt",
    "P0320": "Zündung/Drehzahlgeber Eingangskreis",
    "P0321": "Drehzahlgeber Messbereich/Funktion",
    "P0322": "Drehzahlgeber kein Signal",
    "P0325": "Klopfsensor 1 Stromkreis",
    "P0326": "Klopfsensor 1 Messbereich/Funktion",
    "P0327": "Klopfsensor 1 – Signal zu niedrig",
    "P0328": "Klopfsensor 1 – Signal zu hoch",
    "P0335": "Kurbelwellenpositionssensor Stromkreis",
    "P0336": "Kurbelwellenpositionssensor Messbereich/Funktion",
    "P0337": "Kurbelwellenpositionssensor – Signal zu niedrig",
    "P0340": "Nockenwellenpositionssensor Stromkreis",
    "P0341": "Nockenwellenpositionssensor Messbereich/Funktion",
    "P0342": "Nockenwellenpositionssensor – Signal zu niedrig",
    "P0343": "Nockenwellenpositionssensor – Signal zu hoch",
    "P0351": "Zündspule A Primär-/Sekundärstromkreis",
    "P0352": "Zündspule B Primär-/Sekundärstromkreis",
    "P0353": "Zündspule C Primär-/Sekundärstromkreis",
    "P0354": "Zündspule D Primär-/Sekundärstromkreis",
    "P0355": "Zündspule E Primär-/Sekundärstromkreis",
    "P0356": "Zündspule F Primär-/Sekundärstromkreis",
    # --- P04xx: Zusätzliche Emissionskontrolle ---
    "P0400": "Abgasrückführung (AGR) – Durchfluss",
    "P0401": "Abgasrückführung (AGR) – Durchfluss zu gering",
    "P0402": "Abgasrückführung (AGR) – Durchfluss zu hoch",
    "P0403": "Abgasrückführung (AGR) – Steuerkreis",
    "P0404": "Abgasrückführung (AGR) – Messbereich/Funktion",
    "P0410": "Sekundärluftsystem",
    "P0420": "Katalysator Wirkungsgrad unter Schwellwert (Bank 1)",
    "P0421": "Katalysator Aufwärmphase unter Schwellwert (Bank 1)",
    "P0430": "Katalysator Wirkungsgrad unter Schwellwert (Bank 2)",
    "P0440": "Kraftstoffverdunstungssystem (EVAP)",
    "P0441": "EVAP – falscher Spüldurchfluss",
    "P0442": "EVAP – Leck erkannt (klein)",
    "P0443": "Tankentlüftungsventil Stromkreis",
    "P0446": "EVAP – Entlüftung/Steuerung",
    "P0455": "EVAP – Leck erkannt (groß)",
    "P0456": "EVAP – Leck erkannt (sehr klein)",
    "P0457": "EVAP – Leck (Tankdeckel lose?)",
    # --- P05xx: Geschwindigkeit, Leerlauf, Hilfseingänge ---
    "P0500": "Geschwindigkeitssensor",
    "P0501": "Geschwindigkeitssensor Messbereich/Funktion",
    "P0505": "Leerlaufregelung",
    "P0506": "Leerlaufdrehzahl niedriger als erwartet",
    "P0507": "Leerlaufdrehzahl höher als erwartet",
    "P0508": "Leerlaufregelventil – Signal zu niedrig",
    "P0509": "Leerlaufregelventil – Signal zu hoch",
    "P0510": "Geschlossen-Drosselklappe-Schalter",
    "P0520": "Öldruckschalter/-sensor Stromkreis",
    "P0521": "Öldrucksensor Messbereich/Funktion",
    "P0522": "Öldrucksensor – Signal zu niedrig",
    "P0523": "Öldrucksensor – Signal zu hoch",
    "P0562": "Systemspannung zu niedrig (Batterie/Laderegler prüfen)",
    "P0563": "Systemspannung zu hoch (Laderegler prüfen)",
    "P0560": "Systemspannung",
    # --- P06xx: Steuergerät und Ausgänge ---
    "P0600": "Kommunikationsfehler serieller Datenbus",
    "P0601": "Steuergerät Speicher-Prüfsummenfehler",
    "P0602": "Steuergerät Programmierfehler",
    "P0603": "Steuergerät Dauerspeicher (KAM) Fehler",
    "P0604": "Steuergerät RAM-Fehler",
    "P0605": "Steuergerät ROM-Fehler",
    "P0606": "Steuergerät Prozessorfehler",
    "P0607": "Steuergerät Leistungsfehler",
    "P0615": "Anlasserrelais Stromkreis",
    "P0620": "Generator/Lichtmaschine Steuerkreis",
    "P0627": "Kraftstoffpumpe Steuerkreis offen",
    "P0650": "Motorkontrollleuchte (MIL) Steuerkreis",
    "P0670": "Glühkerzen-Steuermodul Stromkreis",
    # --- P07xx/P08xx: Getriebe ---
    "P0700": "Getriebesteuerung – Fehler gespeichert",
    "P0701": "Getriebesteuerung Messbereich/Funktion",
    "P0705": "Gangsensor / Getriebebereichssensor Stromkreis",
    "P0715": "Eingangsdrehzahlsensor Getriebe",
    "P0720": "Ausgangsdrehzahlsensor Getriebe",
    "P0850": "Leerlauf-/Neutralschalter Eingangskreis",
    # --- P2xxx: erweitert (Antriebsstrang) ---
    "P2100": "Drosselklappenantrieb Steuerkreis offen",
    "P2101": "Drosselklappenantrieb – Messbereich/Funktion",
    "P2119": "Drosselklappe – mechanischer Anschlag",
    "P2122": "Gasgriffsensor (APP) D – Signal zu niedrig",
    "P2123": "Gasgriffsensor (APP) D – Signal zu hoch",
    "P2127": "Gasgriffsensor (APP) E – Signal zu niedrig",
    "P2128": "Gasgriffsensor (APP) E – Signal zu hoch",
    "P2135": "Drosselklappen-/Gasgriffsensor Signale unplausibel",
    "P2138": "Gasgriffsensor (APP) Signale unplausibel",
    "P2176": "Drosselklappe Grundstellung nicht gelernt",
    "P2195": "Lambdasonde 1 Signal hängt mager (Bank 1)",
    "P2196": "Lambdasonde 1 Signal hängt fett (Bank 1)",
    # --- C0xxx: Fahrwerk (ABS etc.) ---
    "C0035": "Raddrehzahlsensor vorn – Stromkreis/Signal",
    "C0040": "Raddrehzahlsensor hinten – Stromkreis/Signal",
    "C0045": "Raddrehzahlsensor – weiterer Kanal",
    "C0110": "ABS-Hydraulikpumpe / Motor – Stromkreis",
    "C0121": "ABS-Magnetventil – Stromkreis",
    "C0196": "Beschleunigungs-/Schräglagensensor",
    "C0200": "Raddrehzahlsensor – Signal unplausibel",
    # --- U0xxx: Netzwerk / Kommunikation ---
    "U0001": "CAN-Bus Hochgeschwindigkeit Kommunikationsfehler",
    "U0100": "Keine Kommunikation mit dem Motorsteuergerät",
    "U0101": "Keine Kommunikation mit dem Getriebesteuergerät",
    "U0121": "Keine Kommunikation mit dem ABS-Steuergerät",
    "U0140": "Keine Kommunikation mit dem Karosseriesteuergerät",
    "U0155": "Keine Kommunikation mit dem Kombiinstrument",
    "U0401": "Fehlerhafte Daten vom Motorsteuergerät",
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
# bleiben und auch Codes ohne eigenen Beschreibungseintrag einen Startpunkt haben.
# Ein Vorschlag ersetzt keine Fehlersuche: er sagt, wo man anfängt.
def solution(code: str) -> str:
    """Kurzer Reparaturhinweis zu einem DTC – wo die Fehlersuche beginnt."""
    code = code.strip().upper().split("-")[0]
    if not code:
        return ""

    def _in(start: str, end: str) -> bool:
        return start <= code <= end

    # Spannung / Bordnetz – passt zu schwacher Batterie
    if code in ("P0560", "P0562", "P0563") or _in("P0620", "P0622"):
        return ("Batterie, Laderegler/Lichtmaschine und Masseverbindungen prüfen. Low-Codes "
                "treten oft zusammen bei schwacher Batterie auf – erst laden, dann neu auslesen.")
    # Lambdasonden-Heizung (Bank 1 + 2)
    if _in("P0030", "P0038") or _in("P0050", "P0058") or code in ("P0135", "P0141"):
        return "Lambdasonde, Heizungskabel und Stecker prüfen; Sicherung/Spannungsversorgung kontrollieren."
    # Lambdasonden-Signal / Gemisch (beide Bänke)
    if _in("P0130", "P0167") or _in("P0170", "P0175") or code in ("P2195", "P2196"):
        return "Lambdasonde, Kabel und Masse prüfen; auf Falschluft und Gemisch (mager/fett) achten."
    # Luftmassenmesser
    if _in("P0100", "P0104"):
        return "Luftmassenmesser und Ansaugtrakt auf Falschluft/Verschmutzung prüfen."
    # MAP
    if _in("P0105", "P0109"):
        return "MAP-Sensor, Unterdruckschlauch und Stecker prüfen."
    # Ansaugluft / Umgebungsluft
    if _in("P0110", "P0114") or _in("P0070", "P0074"):
        return "Lufttemperatur-Sensor und Stecker prüfen."
    # Kühlmittel / Thermostat
    if _in("P0115", "P0119") or code in ("P0125", "P0128"):
        return "Kühlmitteltemperatur-Sensor und Stecker prüfen; Kühlmittelstand und Thermostat kontrollieren."
    # Drosselklappe / Gasgriff
    if _in("P0120", "P0124") or _in("P0220", "P0229") or _in("P2100", "P2135") or code in ("P2138", "P2176"):
        return "Drosselklappen-/Gasgriffsensor und Stecker prüfen, ggf. Grundeinstellung durchführen."
    # Einspritzventile
    if _in("P0201", "P0214") or _in("P0261", "P0278"):
        return "Einspritzventil, Stecker und Kabel prüfen; Spulenwiderstand messen."
    # Kraftstoffdruck / -pumpe
    if _in("P0190", "P0194") or code in ("P0230", "P0231", "P0232", "P0627"):
        return "Kraftstoffdruck, Drucksensor, Pumpe und Relais prüfen."
    # Zündung / Aussetzer
    if _in("P0300", "P0316") or _in("P0350", "P0362"):
        return "Zündkerzen, Zündspulen und Stecker prüfen; Benzinqualität und Kompression beachten."
    # Kurbel-/Nockenwelle, Drehzahlgeber
    if _in("P0320", "P0323") or _in("P0335", "P0344") or _in("P0016", "P0019"):
        return "Impulsgeber (Kurbel-/Nockenwelle), Luftspalt, Polrad und Stecker prüfen."
    # Nockenwellenversteller
    if _in("P0010", "P0014"):
        return "Nockenwellenversteller, Öldruck/Ölstand und Steuerzeiten prüfen."
    # Klopfsensor
    if _in("P0325", "P0332"):
        return "Klopfsensor, Anzugsmoment und Stecker prüfen."
    # AGR / Sekundärluft
    if _in("P0400", "P0410"):
        return "AGR-Ventil, Leitungen und Steuerung prüfen/reinigen."
    # Katalysator
    if _in("P0420", "P0434"):
        return "Katalysator und Lambdasonden prüfen; fürs Fahren meist unkritisch."
    # Tankentlüftung (EVAP)
    if _in("P0440", "P0469"):
        return "Tankentlüftung (EVAP), Ventil, Schläuche und Tankdeckel prüfen; fürs Fahren meist unkritisch."
    # Leerlauf
    if _in("P0505", "P0510"):
        return "Leerlaufsteller reinigen/prüfen; auf Falschluft achten."
    # Öldruck
    if _in("P0520", "P0523"):
        return "Öldruck, Öldruckschalter/-sensor und Ölstand prüfen."
    # Geschwindigkeit
    if code in ("P0500", "P0501"):
        return "Geschwindigkeitssensor und Stecker prüfen."
    # Steuergerät
    if _in("P0600", "P0607") or code == "P0615":
        return "Masse und Spannungsversorgung des Steuergeräts/Relais prüfen; ECU-Defekt ist selten."
    # Getriebe / Gang
    if _in("P0700", "P0730") or _in("P0750", "P0775") or code == "P0850":
        return "Gang-/Drehzahl-/Leerlaufsensor und Stecker prüfen; Getriebesteuerung auslesen."
    # ABS / Fahrwerk
    if code.startswith("C"):
        return "Raddrehzahlsensor, Polrad/Luftspalt und Stecker prüfen; Sensorkabel auf Scheuern kontrollieren."
    # Einzelfälle
    if code == "P0068":
        return "MAP/MAF, Drosselklappe und Ansaugtrakt auf Falschluft/undichte Schläuche prüfen."
    if code == "P0219":
        return "Motor wurde überdreht – Schaltvorgänge und Drehzahl prüfen; meist Folge eines Fehlschaltens."
    if code == "P0650":
        return "Verkabelung der Motorkontrollleuchte bzw. des Kombiinstruments prüfen."
    if code == "P0670":
        return "Glühkerzen-Steuermodul und Verkabelung prüfen (nur bei Modellen mit Glühkerzen)."
    # Kommunikation / Netzwerk
    if code.startswith("U"):
        return "CAN-Verkabelung, Stecker und Massepunkte prüfen; Spannungsversorgung der Steuergeräte kontrollieren."
    # Herstellerspezifisch
    if len(code) == 5 and code[1] in "13":
        return "Herstellerspezifisch – Vorgehen im Voge-/Loncin-Werkstatthandbuch nachschlagen."
    return ""
