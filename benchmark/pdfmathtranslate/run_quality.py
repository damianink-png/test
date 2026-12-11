"""Translate the benchmark files with the released document pipeline."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from threading import Event
from time import perf_counter

from pdf2zh_next.config.model import SettingsModel, TranslationSettings
from pdf2zh_next.config.translate_engine_model import OllamaSettings, SiliconFlowFreeSettings
from pdf2zh_next.document_translation import translate_document
from pdf2zh_next.high_level import _get_glossaries, _get_system_prompt
from pdf2zh_next.translator import get_translator


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True, choices=["gemma3:4b", "gemma3:12b", "siliconflowfree"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--language", choices=["en", "de"])
    parser.add_argument("--ollama-host", default="http://127.0.0.1:11435")
    args = parser.parse_args()

    cases = defaultdict(list)
    with Path(__file__).with_name("corpus.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            cases[row["document"]].append(row)
    assert len(cases) == 20 and all(len(rows) == 3 for rows in cases.values())
    args.output.mkdir(parents=True, exist_ok=True)
    log = args.output / "run.jsonl"
    cancelled = Event()

    for language in ([args.language] if args.language else ["en", "de"]):
        inputs = args.output / "source" / language
        outputs = args.output / "translations" / language
        inputs.mkdir(parents=True, exist_ok=True)
        outputs.mkdir(parents=True, exist_ok=True)
        engine = (
            SiliconFlowFreeSettings()
            if args.engine == "siliconflowfree"
            else OllamaSettings(ollama_model=args.engine, ollama_host=args.ollama_host)
        )
        settings = SettingsModel(
            translation=TranslationSettings(
                lang_in=language, lang_out="pl", output=str(outputs), ignore_cache=True,
            ),
            translate_engine_settings=engine,
        )
        translator = get_translator(settings)
        glossaries = _get_glossaries(settings)
        prompt = _get_system_prompt(settings)
        assert len(glossaries) == 1 and len(glossaries[0].entries) == {"en": 7453, "de": 5460}[language]
        for name, rows in cases.items():
            source = inputs / f"{name}.txt"
            source.write_text("\n".join(row[language] for row in rows) + "\n", encoding="utf-8")
            record = {"engine": args.engine, "language": language, "file": source.name}
            started = perf_counter()
            try:
                result = translate_document(
                    source, settings=settings, translator=translator, llm=True,
                    glossaries=glossaries, style_prompt=prompt, progress=lambda *_: None,
                    cancel=cancelled,
                )
                record["output"] = str(result.translated_path.relative_to(args.output))
                record["lines"] = len(result.translated_path.read_text(encoding="utf-8").splitlines())
            except Exception as error:
                record["error"] = str(error)
            record["seconds"] = round(perf_counter() - started, 2)
            line = json.dumps(record, ensure_ascii=False)
            with log.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
            print(line, flush=True)


if __name__ == "__main__":
    main()
