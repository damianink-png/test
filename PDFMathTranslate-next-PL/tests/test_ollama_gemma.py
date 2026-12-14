import json
import sys
from threading import Event
from unittest.mock import Mock

import gradio as gr
import httpx
import ollama
import pytest
from peewee import SqliteDatabase
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.config.translate_engine_model import OllamaSettings
from pdf2zh_next.document_translation import translate_document
from pdf2zh_next.high_level import _get_glossaries
from pdf2zh_next.high_level import _get_system_prompt
from pdf2zh_next.translator import get_translator
from pdf2zh_next.translator.cache import _TranslationCache
from pdf2zh_next.translator.translator_impl.ollama import OllamaTranslator


@pytest.mark.parametrize(
    ("model", "lang_in", "term"),
    [("gemma3:4b", "en", "fillet weld"), ("gemma3:12b", "de", "Kehlnaht")],
)
def test_gemma_download_and_translation_use_the_selected_ollama_model(
    model, lang_in, term, monkeypatch, tmp_path
):
    monkeypatch.setattr(sys, "argv", ["pytest"])
    from pdf2zh_next.gui import _download_gemma_model

    calls = []

    def respond(request):
        calls.append(request.url.path)
        assert request.url.host == "127.0.0.1"
        payload = json.loads(request.content)
        assert payload["model"] == model
        if request.url.path == "/api/pull":
            assert payload["stream"] is True
            return httpx.Response(
                200,
                content='{"status":"downloading","completed":1,"total":2}\n'
                '{"status":"success"}\n',
            )
        assert request.url.path == "/api/chat"
        prompt = payload["messages"][0]["content"]
        if prompt.endswith("Input:\n\nHello"):
            assert not payload.get("format")
            content = "Cześć"
        else:
            assert payload["format"] == "json"
            assert term in prompt
            assert "spoina pachwinowa" in prompt
            content = '{"translations":[{"id":0,"text":"spoina pachwinowa"}]}'
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "prompt_eval_count": 20,
                "eval_count": 5,
            },
        )

    client = ollama.Client
    transport = httpx.MockTransport(respond)
    monkeypatch.setattr(
        ollama, "Client", lambda **kwargs: client(transport=transport, **kwargs)
    )
    info = Mock()
    monkeypatch.setattr(gr, "Info", info)

    engine = OllamaSettings(ollama_model=model, ollama_host="http://127.0.0.1:11434")
    progress = Mock()
    _download_gemma_model(model, engine.ollama_host, progress)
    assert progress.call_args.args == ((1, 2),)
    assert model in info.call_args.args[0]

    settings = SettingsModel(
        translation=TranslationSettings(
            lang_in=lang_in, lang_out="pl", output=str(tmp_path), ignore_cache=True
        ),
        translate_engine_settings=engine,
    )
    source = tmp_path / "sample.txt"
    source.write_text(f"{term}\nS355JR", encoding="utf-8")
    result = translate_document(
        source,
        settings=settings,
        translator=get_translator(settings),
        llm=True,
        glossaries=_get_glossaries(settings),
        style_prompt=_get_system_prompt(settings),
        progress=lambda *_: None,
        cancel=Event(),
    )
    assert result.translated_path.read_text(encoding="utf-8") == "spoina pachwinowa\nS355JR"
    assert calls == ["/api/pull", "/api/chat", "/api/chat"]


def test_ollama_model_dropdown_preserves_custom_models(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pytest"])
    from pdf2zh_next.gui import _gui_field_update

    field = OllamaSettings.model_fields["ollama_model"]
    assert field.json_schema_extra["gui"]["allow_custom_value"]
    assert _gui_field_update(field, True, "gemma2:latest")["value"] == "gemma2:latest"


def test_ollama_json_response_cache_is_separate_from_plain_text(monkeypatch):
    settings = SettingsModel(translate_engine_settings=OllamaSettings())
    translator = OllamaTranslator(settings, Mock())
    reply = Mock(side_effect=["tekst", '{"translations": []}'])
    monkeypatch.setattr(translator, "do_llm_translate", reply)
    local_db = SqliteDatabase(":memory:")
    with local_db.bind_ctx([_TranslationCache]), local_db:
        local_db.create_tables([_TranslationCache])
        assert translator.llm_translate("Input") == "tekst"
        for _ in range(2):
            assert translator.llm_translate(
                "Input", rate_limit_params={"request_json_mode": True}
            ) == '{"translations": []}'
        assert translator.llm_translate("Input") == "tekst"
    assert reply.call_count == 2
