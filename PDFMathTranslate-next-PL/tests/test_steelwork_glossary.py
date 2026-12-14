import csv
import sys
from unittest.mock import Mock

import pytest
from pdf2zh_next import high_level
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.high_level import _get_glossaries
from pdf2zh_next.high_level import _get_system_prompt
from pdf2zh_next.technical import BUNDLED_GLOSSARIES
from pdf2zh_next.technical import TECHNICAL_SYSTEM_PROMPT
from pdf2zh_next.technical import bundled_glossary_for


def _gui(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pytest"])
    from pdf2zh_next import gui

    return gui


def _settings(source="en", target="pl", **options):
    return SettingsModel(
        translation=TranslationSettings(lang_in=source, lang_out=target, **options),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )


def test_polish_catalogue_is_available_in_gui(monkeypatch):
    gui = _gui(monkeypatch)
    catalogue = gui.get_translation_dic(gui.translation_file_path)

    assert ("Polski", "pl") in gui.LANGUAGES
    assert catalogue["pl"]["Translate"] == "Tłumacz"
    assert catalogue["pl"]["Automatic technical profile (EN/DE → PL)"].startswith(
        "Automatyczny profil"
    )


def test_result_selector_shows_excel_report_and_preserves_pdf_glossary(monkeypatch):
    gui = _gui(monkeypatch)
    catalogue = gui.get_translation_dic(gui.translation_file_path)["pl"]
    monkeypatch.setattr(gui, "_", lambda message: catalogue.get(message, message))
    state = {
        "display_map": {"measurements.xlsx": "measurements.xlsx", "manual.pdf": "manual.pdf"},
        "parent_map": {"measurements.xlsx": "measurements.xlsx", "manual.pdf": "manual.pdf"},
        "results": {
            "measurements.xlsx": {
                "mono": "measurements.pl.xlsx",
                "dual": None,
                "glossary": None,
                "parameter_review": "measurements.pl.xlsx.kontrola.txt",
            },
            "manual.pdf": {"mono": "manual.pl.pdf", "dual": None, "glossary": "terms.csv"},
        },
    }

    excel = gui.update_preview("measurements.xlsx", state)
    assert excel[3] == "measurements.pl.xlsx.kontrola.txt"
    assert excel[6]["label"] == "Pobierz raport kontroli parametrów Excela"
    assert excel[6]["visible"]
    pdf = gui.update_preview("manual.pdf", state)
    assert pdf[3] == "terms.csv"
    assert pdf[6]["label"] == "Pobierz słownik wykrytych terminów"
    assert pdf[6]["visible"]


@pytest.mark.parametrize(
    ("source", "target", "count", "sample", "expected"),
    [
        (
            "en",
            "pl",
            8564,
            "FILLET WELD with dry\nfilm thickness, machining allowance and EN 1090-2. "
            "Check the clearance between machines.",
            {
                "fillet weld": "spoina pachwinowa",
                "dry film thickness": "grubość suchej powłoki",
                "machining allowance": "naddatek na obróbkę skrawaniem",
                "EN 1090-2": "EN 1090-2",
                "clearance between machines": "odstęp między maszynami",
            },
        ),
        (
            "de-DE",
            "pl-PL",
            6605,
            "Kehlnaht mit Trockenschichtdicke und Bearbeitungszugabe. "
            "Magnetpulverprüfung nach EN ISO 17638. Wärmeeinflusszone berücksichtigen. "
            "Schweißverfahren freigeben.",
            {
                "Kehlnaht": "spoina pachwinowa",
                "Trockenschichtdicke": "grubość suchej powłoki",
                "Bearbeitungszugabe": "naddatek na obróbkę skrawaniem",
                "Magnetpulverprüfung": "badanie magnetyczno-proszkowe",
                "Wärmeeinflusszone": "strefa wpływu ciepła",
                "EN ISO 17638": "EN ISO 17638",
                "Schweißverfahren": "proces spawania",
            },
        ),
    ],
)
def test_builtin_glossary_is_selected_without_files(
    source, target, count, sample, expected
):
    (glossary,) = _get_glossaries(_settings(source, target))
    assert len(glossary.entries) == count
    matches = dict(glossary.get_active_entries_for_text(sample))
    assert expected.items() <= matches.items()


def test_glossary_profile_requires_a_compatible_service_and_language_pair():
    assert bundled_glossary_for("OpenAI", "en", "pl") == BUNDLED_GLOSSARIES["en"]
    assert bundled_glossary_for("OpenAI", "de", "pl") == BUNDLED_GLOSSARIES["de"]
    assert bundled_glossary_for("Google", "en", "pl") is None
    assert bundled_glossary_for("OpenAI", "fr", "pl") is None
    assert bundled_glossary_for("OpenAI", "pl", "en") is None
    assert _get_glossaries(_settings(disable_technical_profile=True)) is None


def test_manual_glossary_and_custom_prompt_are_kept(tmp_path):
    custom_file = tmp_path / "custom.csv"
    custom_file.write_text(
        "source,target,tgt_lng\nclearance between machines,termin użytkownika,pl\n",
        encoding="utf-8",
    )
    settings = _settings(glossaries=str(custom_file), custom_system_prompt="/no_think")
    custom, builtin = _get_glossaries(settings)
    assert custom.entries[0].target == "termin użytkownika"
    assert len(builtin.entries) == 8563
    assert "clearance between machines" not in builtin.normalized_lookup
    assert _get_system_prompt(settings) == f"/no_think\n\n{TECHNICAL_SYSTEM_PROMPT}"
    settings.translation.disable_technical_profile = True
    assert len(_get_glossaries(settings)) == 1
    assert _get_system_prompt(settings) == "/no_think"


def test_technical_profile_gives_the_bundled_glossary_priority(monkeypatch, tmp_path):
    settings = _settings("de", "pl")
    settings.pdf.translate_table_text = False
    babeldoc_config = Mock()
    term_translator = Mock()
    monkeypatch.setattr(high_level, "get_translator", lambda _: object())
    monkeypatch.setattr(high_level, "get_term_translator", term_translator)
    monkeypatch.setattr(high_level, "BabelDOCConfig", babeldoc_config)

    high_level.create_babeldoc_config(settings, tmp_path / "test.pdf")

    kwargs = babeldoc_config.call_args.kwargs
    assert kwargs["auto_extract_glossary"] is False
    assert kwargs["custom_system_prompt"] == TECHNICAL_SYSTEM_PROMPT
    assert kwargs["glossaries"][0].name == "technical-de-pl"
    term_translator.assert_not_called()


def test_openai_can_use_the_profile_with_optional_url_and_timeout_left_blank():
    settings = OpenAISettings(
        openai_api_key="test-key", openai_base_url="", openai_timeout=""
    )
    settings.validate_settings()

    assert settings.openai_base_url is None
    assert settings.openai_timeout is None


def test_full_glossary_csv_can_be_uploaded_and_read(monkeypatch):
    gui = _gui(monkeypatch)
    path = BUNDLED_GLOSSARIES["de"]
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 6605
    assert all(
        row["source"] and row["target"] and row["tgt_lng"] == "pl" for row in rows
    )
    preview = gui.on_glossary_file_change([path.read_bytes()])
    assert preview["visible"]
    assert ["Kehlnaht", "spoina pachwinowa"] in preview["value"]


@pytest.mark.parametrize(
    ("language", "text", "present", "absent"),
    [
        ("en", "Check the web site for details.", None, "środnik"),
        ("en", "Measure the web thickness.", "grubość środnika", None),
        ("en", "Measure primer adhesion.", "przyczepność powłoki gruntującej", None),
        ("en", "This primer introduces the subject.", None, "powłoka gruntująca"),
        ("en", "Apply the epoxy coating.", "powłoka", "płaszcz"),
        ("en", "Use S355J2+N plates.", "blachy ze stali S355J2+N", None),
        ("en", "Report: no reportable indications.", "brak wskazań podlegających ujęciu w protokole", None),
        ("en", "The reportable indications are listed below.", None, "brak wskazań"),
        ("en", "Drawing note: do not ream before assembly.", "nie rozwiercać przed montażem", None),
        ("de", "Der Schwerpunkt liegt auf der Ausbildung.", None, "środek ciężkości"),
        ("de", "Die Lage des Schwerpunkts hängt von der Last ab.", "położenie środka ciężkości", None),
        ("de", "Der Prüfumfang ist im Bericht angegeben.", "zakres badania", None),
        ("de", "Beschichtung gemäß DIN EN ISO 12944-5.", "powłoka", "płaszcz"),
        ("de", "Vorbereitung: Gewinde vor dem Strahlen abdecken.", "osłonić gwinty przed obróbką strumieniowo-ścierną", None),
        ("de", "Dichtflächen nicht beschichten!", "nie nakładać powłoki na powierzchnie uszczelniające", None),
        ("de", "Dichtflächen beschichten!", None, "nie nakładać powłoki"),
        (
            "de", "Strahlen auf Sa 2½.",
            "oczyścić strumieniowo-ściernie do stopnia Sa 2½", None,
        ),
        (
            "de", "Strahlen auf Sa 2,5.",
            "oczyścić strumieniowo-ściernie do stopnia Sa 2½", None,
        ),
    ],
)
def test_contextual_terms_do_not_match_unrelated_uses(language, text, present, absent):
    (glossary,) = _get_glossaries(_settings(language))
    translations = [target for _, target in glossary.get_active_entries_for_text(text)]
    if present:
        assert present in translations
    if absent:
        assert all(absent not in target for target in translations)
