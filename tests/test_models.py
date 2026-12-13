"""Tests für das Fahrzeug-Wissen (models.py)."""

from bikefunk import models


def test_transalp_generations_present():
    names = [f"{m.model}" for m in models.MODELS]
    assert any("XL600V" in n for n in names)
    assert any("XL650V" in n for n in names)
    assert any("XL700V" in n for n in names)


def test_carbureted_transalp_marked_no_obd():
    hits = models.find_models("XL650V")
    assert hits
    m = hits[0]
    assert m.fuel == "Vergaser"
    assert "nichts" in m.note.lower() or "kein" in m.diagnosis.lower()


def test_blink_code_known_and_unknown():
    assert "MAP" in models.decode_honda_blink(1)
    assert "Lambda" in models.decode_honda_blink(21)
    # unbekannter Code -> ehrlicher Hinweis, kein Absturz
    assert "Werkstatthandbuch" in models.decode_honda_blink(97)


def test_find_models_by_brand():
    assert models.find_models("honda")
    assert models.find_models("voge")
    assert len(models.find_models("")) == len(models.MODELS)
