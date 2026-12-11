"""Freeze the matched app glossary and the reviewed variations for each input."""

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from pdf2zh_next.config.model import SettingsModel, TranslationSettings
from pdf2zh_next.config.translate_engine_model import OllamaSettings
from pdf2zh_next.document_translation import _terms
from pdf2zh_next.high_level import _get_glossaries


ROOT = Path(__file__).parent


def contains(text, phrase):
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE) is not None


def prepare():
    curated = defaultdict(list)
    with (ROOT / "terminy.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            curated[row["jezyk"]].append((row["zrodlo"], row["polski"]))
    old_results = ROOT.parent / "specialized-translators/results/hy-mt3-7b.jsonl"
    samples = [
        {"id": row["id"], "language": row["language"], "source": row["source"],
         "reference": row["reference"], "set": "previous", "plain": row["translation"]}
        for line in old_results.read_text(encoding="utf-8").splitlines()
        for row in [json.loads(line)]
    ]
    assert len(samples) == 24
    with (ROOT / "nowe-zdania.tsv").open(encoding="utf-8", newline="") as stream:
        samples.extend({"id": row["id"], "language": row["jezyk"], "source": row["oryginal"],
                        "reference": row["wzorzec"], "set": "new"}
                       for row in csv.DictReader(stream, delimiter="\t"))
    glossary_by_language = {}
    for language in ("en", "de"):
        settings = SettingsModel(translation=TranslationSettings(lang_in=language, lang_out="pl"),
                                 translate_engine_settings=OllamaSettings())
        glossaries = _get_glossaries(settings)
        assert len(glossaries[0].entries) == {"en": 7453, "de": 5460}[language]
        glossary_by_language[language] = glossaries
    for sample in samples:
        language = sample["language"]
        original = _terms(sample["source"], glossary_by_language[language])
        specific = []
        for source, target in sorted(curated[language], key=lambda pair: -len(pair[0])):
            if contains(sample["source"], source) and not any(contains(first, source) for first, _ in specific):
                specific.append((source, target))
        hints = specific + [pair for pair in original if not any(
            contains(source, pair[0]) or contains(pair[0], source) for source, _ in specific
        )]
        sample["current"] = original
        sample["reviewed"] = hints[:60]
    assert len(samples) == len({row["id"] for row in samples}) == 32
    (ROOT / "cases.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    prepare()
