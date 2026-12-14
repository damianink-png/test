import json

from babeldoc.glossary import Glossary
from babeldoc.glossary import GlossaryEntry
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.document_translation import _batch_terms
from pdf2zh_next.document_translation import _llm_batch
from pdf2zh_next.document_translation import _terms


def _glossary(pairs):
    return Glossary("test", [GlossaryEntry(source, target, "pl") for source, target in pairs])


def test_full_phrases_and_user_glossaries_have_priority():
    generic = ("weld", "spoina")
    phrase = ("fillet weld", "spoina pachwinowa")
    builtin = _glossary([generic, phrase, ("arc", "łuk")])
    assert _terms("Research the fillet welds.", [builtin], "en-GB") == [phrase]
    assert _terms("Check the fillet weld and the butt weld.", [builtin], "en") == [
        phrase, generic
    ]
    custom = _glossary([("weld", "termin użytkownika")])
    assert _terms("Check the fillet weld.", [custom, builtin], "en") == [
        ("weld", "termin użytkownika"), phrase
    ]
    german = _glossary([("Schraube", "śruba")])
    assert _terms("Schrauben prüfen.", [german], "de-DE") == [("Schraube", "śruba")]
    workshop = _glossary([("nut", "nakrętka"), ("pin", "sworzeń")])
    assert set(_terms("Secure the pins with nuts.", [workshop], "en")) == {
        ("nut", "nakrętka"), ("pin", "sworzeń"),
    }
    assert not _terms("minutes until pinching stops", [workshop], "en")


def test_dense_cell_cannot_displace_all_hints_for_short_cells():
    dense = [f"inspection field {index:02}" for index in range(65)]
    glossary = _glossary([(term, term) for term in dense] + [("bolt", "śruba")])
    cells = ["; ".join(dense), "Bolt", "Tighten bolts."]
    hints = _batch_terms(cells, [glossary], "en")
    assert len(hints) == 60
    assert ("bolt", "śruba", [1, 2]) in hints
    assert all(ids == [0] for source, _, ids in hints if source != "bolt")


def test_prompt_recomputes_matching_cell_ids_when_retrying_invalid_batch():
    glossary = _glossary([
        ("weld", "spoina"),
        ("cap", "pokrywa"),
        ("weld cap", "lico spoiny"),
    ])
    settings = SettingsModel(
        translation=TranslationSettings(lang_in="en", lang_out="pl"),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )
    prompts = []

    class Model:
        def llm_translate(self, prompt, rate_limit_params):
            hints, rows = prompt.split("Hints (source, target, input ids): ")[1].split(
                "\n\nInput entries:\n"
            )
            prompts.append(json.loads(hints))
            entries = json.loads(rows)
            if len(entries) > 1:
                return "invalid JSON"
            entry = entries[0]
            translated = {"Inspect weld": "Sprawdzić spoinę", "Cap": "Pokrywa"}[entry["text"]]
            return json.dumps({"translations": [{"id": entry["id"], "text": translated}]})

    result = _llm_batch(["Inspect weld", "Cap"], Model(), settings, [glossary], None)
    assert result == ["Sprawdzić spoinę", "Pokrywa"]
    assert prompts == [
        [["weld", "spoina", [0]], ["cap", "pokrywa", [1]]],
        [["weld", "spoina", [0]]],
        [["cap", "pokrywa", [0]]],
    ]
