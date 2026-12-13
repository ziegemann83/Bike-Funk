"""UDS-Namen: Ablehnungscodes (NRC) und Standard-Kennungen (DID)."""

NRC = {
    0x10: "allgemein abgelehnt",
    0x11: "Dienst nicht unterstützt",
    0x12: "Unterfunktion nicht unterstützt",
    0x13: "falsche Länge",
    0x14: "Antwort zu lang",
    0x21: "beschäftigt, später wiederholen",
    0x22: "Bedingungen nicht erfüllt",
    0x24: "falsche Reihenfolge",
    0x31: "Wert außerhalb des Bereichs (DID unbekannt)",
    0x33: "Sicherheitszugriff nötig",
    0x7E: "in dieser Sitzung nicht unterstützt",
    0x7F: "Dienst in dieser Sitzung nicht unterstützt",
}

DIDS = {
    0xF186: "Aktive Diagnosesitzung",
    0xF187: "Ersatzteilnummer",
    0xF188: "Software-Nummer (Hersteller)",
    0xF189: "Software-Version (Hersteller)",
    0xF18A: "Zulieferer-Kennung",
    0xF18B: "Herstelldatum",
    0xF18C: "Seriennummer",
    0xF190: "Fahrgestellnummer (FIN)",
    0xF191: "Hardware-Nummer (Hersteller)",
    0xF192: "Hardware-Nummer (Zulieferer)",
    0xF193: "Hardware-Version (Zulieferer)",
    0xF194: "Software-Nummer (Zulieferer)",
    0xF195: "Software-Version (Zulieferer)",
    0xF197: "Systemname",
    0xF198: "Werkstatt-Code",
    0xF199: "Programmierdatum",
    0xF19E: "ODX-Datei",
}
