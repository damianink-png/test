import pytest
from babeldoc.format.pdf.translation_config import SharedContextCrossSplitPart
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.high_level import _get_glossaries
from pdf2zh_next.high_level import _load_custom_glossary


def test_polish_locale_resolves_rows_in_pdf_glossary_context(tmp_path):
    user_csv = tmp_path / "zaklad.csv"
    user_csv.write_text(
        "source,target,tgt_lng\n"
        "coating,neutral,\n"
        "coating,ogólny,pl\n"
        "COATING,powłoka zakładowa,pl-PL\n"
        "coating,foreign,de\n"
        "fillet weld,general,\n"
        "fillet weld,spoina wg instrukcji,pl\n"
        "mark,znak,\n"
        "grade,foreign,pl-LT\n",
        encoding="utf-8-sig",
    )
    settings = SettingsModel(
        translation=TranslationSettings(lang_in="en", lang_out="PL_pl", glossaries=str(user_csv)),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )

    context = SharedContextCrossSplitPart()
    context.initialize_glossaries(_get_glossaries(settings))
    user, bundled = context.get_glossaries_for_translation(auto_extract_enabled=False)
    assert user.name == user_csv.stem
    assert dict(user.get_active_entries_for_text("Check coating, fillet weld, mark, grade.")) == {
        "COATING": "powłoka zakładowa",
        "fillet weld": "spoina wg instrukcji",
        "mark": "znak",
    }
    assert "coating" not in bundled.normalized_lookup
    assert "fillet weld" not in bundled.normalized_lookup


def test_polish_locale_accepts_two_column_csv_and_validates_headers(tmp_path):
    user_csv = tmp_path / "terms.csv"
    user_csv.write_text("source,target\ncoating,powłoka\n", encoding="utf-8")
    glossary = _load_custom_glossary(user_csv, "pl-PL")
    assert glossary.normalized_lookup == {"coating": ("coating", "powłoka")}
    user_csv.write_text("source,language\ncoating,pl\n", encoding="utf-8")
    with pytest.raises(ValueError, match="'source' and 'target'"):
        _load_custom_glossary(user_csv, "pl-PL")
