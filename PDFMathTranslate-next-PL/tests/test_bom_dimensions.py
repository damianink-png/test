import csv
import json
from threading import Event

import pytest
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.document_translation import translate_document
from pdf2zh_next.technical_requirements import is_technical_reference
from pdf2zh_next.technical_requirements import requirements


@pytest.mark.parametrize(
    ("source", "language", "equivalent", "error"),
    [
        ("Plate 300 x 150 x 12 mm", "en", "Blacha 300 mm × 150 mm × 12 mm",
         "Blacha 150 × 300 × 12 mm"),
        ("Platte 125,5 × 60 × 5 mm", "de", "Blacha 125,5 x 60 x 5 mm",
         "Blacha 125,5 × 6 × 5 mm"),
        ("Pad at least 3 cm x 15 mm", "en", "Podkładka co najmniej 3 cm × 15 mm",
         "Podkładka najwyżej 3 cm × 15 mm"),
        ("Plate 1,200 x 600 mm", "en", "Blacha 1 200 × 600 mm",
         "Blacha 1,2 × 600 mm"),
    ],
)
def test_dimension_chain_checks_each_axis_and_its_order(source, language, equivalent, error):
    expected = requirements(source, language)
    assert any(signature[0] == "dimensions" for signature in expected)
    assert requirements(equivalent) == expected
    assert requirements(error) != expected


def test_bom_csv_retries_an_altered_axis_and_preserves_a_dimension_cell(tmp_path):
    source = tmp_path / "BOM.csv"
    description = "Cut plate 300 × 150 × 12 mm."
    source.write_text(f"300 × 150 × 12 mm;{description}\n", encoding="utf-8")
    assert is_technical_reference("300 × 150 × 12 mm")
    calls = []

    class Model:
        def llm_translate(self, prompt, rate_limit_params):
            entries = json.loads(prompt.split("Input entries:\n", 1)[1])
            calls.append([entry["text"] for entry in entries])
            first_axis = "200" if len(calls) == 1 else "300"
            translated = f"Przyciąć blachę {first_axis} × 150 × 12 mm."
            return json.dumps({"translations": [{"id": 0, "text": translated}]})

    settings = SettingsModel(
        translation=TranslationSettings(lang_in="en", lang_out="pl", output=str(tmp_path)),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )
    result = translate_document(
        source, settings=settings, translator=Model(), glossaries=[], style_prompt=None,
        llm=True, progress=lambda *_: None, cancel=Event(),
    )
    assert calls == [[description], [description]]
    assert result.unverified_parameter_segments == 0
    with result.translated_path.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.reader(stream, delimiter=";")) == [
            ["300 × 150 × 12 mm", "Przyciąć blachę 300 × 150 × 12 mm."]
        ]
