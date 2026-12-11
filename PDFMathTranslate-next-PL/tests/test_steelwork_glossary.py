import csv
import sys

from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.high_level import _get_glossaries


def _gui(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pytest"])
    from pdf2zh_next import gui

    return gui


def test_polish_catalogue_is_available_in_gui(monkeypatch):
    gui = _gui(monkeypatch)
    catalogue = gui.get_translation_dic(gui.translation_file_path)

    assert ("Polski", "pl") in gui.LANGUAGES
    assert catalogue["pl"]["Translate"] == "Tłumacz"
    assert catalogue["pl"]["Steel fabrication glossary (EN → PL)"].startswith("Słownik")


def test_bundled_glossary_matches_steelwork_terms(monkeypatch):
    gui = _gui(monkeypatch)
    path = gui._build_glossary_list(None, "OpenAI", use_steelwork=True)
    settings = SettingsModel(
        translation=TranslationSettings(glossaries=path, lang_out="pl"),
        translate_engine_settings=None,
    )

    with gui.STEELWORK_GLOSSARY.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    (glossary,) = _get_glossaries(settings)
    assert len(glossary.entries) == len(rows) >= 750
    assert all(row["source"] and row["target"] and row["tgt_lng"] == "pl" for row in rows)

    matches = dict(
        glossary.get_active_entries_for_text(
            "FILLET WELD with dry\nfilm thickness, machining allowance and EN 1090-2 "
            "execution class. Perform magnetic particle testing."
        )
    )
    assert matches == {
        "fillet weld": "spoina pachwinowa",
        "dry film thickness": "grubość suchej powłoki",
        "machining allowance": "naddatek na obróbkę skrawaniem",
        "magnetic particle testing": "badania magnetyczno-proszkowe",
        "execution class": "klasa wykonania",
        "EN 1090-2": "EN 1090-2",
    }

    settings.translation.lang_out = "de"
    (glossary,) = _get_glossaries(settings)
    assert glossary.entries == []


def test_glossary_preset_requires_a_compatible_service_and_language_pair(monkeypatch):
    gui = _gui(monkeypatch)

    assert gui._can_use_steelwork_glossary("OpenAI", "English", "Polish")
    assert not gui._can_use_steelwork_glossary("Google", "English", "Polish")
    assert not gui._can_use_steelwork_glossary("OpenAI", "German", "Polish")
    assert not gui._can_use_steelwork_glossary("OpenAI", "Polish", "English")
    assert gui._build_glossary_list(None, "OpenAI") is None


def test_upload_previews_the_same_glossary_with_two_columns(monkeypatch):
    gui = _gui(monkeypatch)
    preview = gui.on_glossary_file_change([gui.STEELWORK_GLOSSARY.read_bytes()])

    assert preview["visible"]
    assert all(len(row) == 2 for row in preview["value"])
    assert ["fillet weld", "spoina pachwinowa"] in preview["value"]
