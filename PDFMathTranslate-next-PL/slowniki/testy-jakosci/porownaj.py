"""Porównanie podpowiedzi profilu w trybie tłumaczenia jednego zdania przez Hy-MT."""

import argparse
import hashlib
import inspect
import json
import re
import sys
import unicodedata
from pathlib import Path

import httpx

SUITES = {
    "regression": Path(__file__).with_name("cases.jsonl"),
    "holdout": Path(__file__).with_name("holdout.jsonl"),
}
SETTINGS = {"temperature": 0, "seed": 42, "max_tokens": 180, "stream": False}
INSTRUCTION = (
    "Translate the following text into Polish. Preserve standards and their versions, "
    "material grades and execution classes exactly. Note that you should only output "
    "the translated result without any additional explanation:\n\n"
)


def identifier_present(text, identifier):
    def normalize(value):
        value = unicodedata.normalize("NFKC", value).casefold()
        value = re.sub(r"[‐‑‒–−]", "-", value).replace("⁄", "/")
        return re.sub(r"\s+", " ", value).strip()

    expected = normalize(identifier)
    # Excel and technical sheets commonly use either form for the half grade.
    if identifier == "Sa 2½":
        return bool(re.search(r"(?<!\w)sa\s*2(?:\s*1/2|[.,]5)(?!\w)", normalize(text)))
    pattern = re.escape(expected).replace(r"\ ", r"\s*")
    if identifier.startswith("EXC"):
        pattern = pattern.replace("exc", r"exc\s*")
    return bool(re.search(r"(?<!\w)" + pattern + r"(?!\w)", normalize(text)))


def evaluate(case, translation):
    result = {
        "terms": [bool(re.search(p, translation, re.I)) for p in case["terms"]],
        "identifiers": [identifier_present(translation, i) for i in case["ids"]],
        "condition": [],
    }
    if "condition" in case:
        result["condition"].append(bool(re.search(case["condition"], translation, re.I)))
    return result


def summarize(rows):
    counts = {
        category: [
            sum(sum(row["checks"][category]) for row in rows),
            sum(len(row["checks"][category]) for row in rows),
        ]
        for category in ("terms", "condition", "identifiers")
    }
    counts["all_checks_per_sentence"] = [
        sum(all(all(group) for group in row["checks"].values()) for row in rows),
        len(rows),
    ]
    return counts


def run(args):
    app_root = args.app_root.resolve()
    module = app_root / "pdf2zh_next/document_translation.py"
    if not module.is_file():
        raise ValueError(f"Incorrect application root: {app_root}")
    sys.path.insert(0, str(app_root))
    from pdf2zh_next.config.model import SettingsModel, TranslationSettings
    from pdf2zh_next.config.translate_engine_model import OllamaSettings
    from pdf2zh_next.document_translation import _terms
    from pdf2zh_next.high_level import _get_glossaries

    if Path(inspect.getfile(_terms)).resolve() != module:
        raise RuntimeError("The glossary selector came from a different application.")
    profiles = {
        language: _get_glossaries(SettingsModel(
            translation=TranslationSettings(lang_in=language, lang_out="pl"),
            translate_engine_settings=OllamaSettings(),
        ))
        for language in ("en", "de")
    }
    cases = [
        (suite, json.loads(line))
        for suite, path in SUITES.items()
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    language_parameter = "language" in inspect.signature(_terms).parameters
    glossary_dir = app_root / "pdf2zh_next/assets/glossaries"
    report = {
        "protocol": 2,
        "cases_sha256": {
            suite: hashlib.sha256(path.read_bytes()).hexdigest() for suite, path in SUITES.items()
        },
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "selector_module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
        "model": args.model,
        "generation": SETTINGS,
        "glossary_sha256": {
            lang: hashlib.sha256((glossary_dir / f"technical-{lang}-pl.csv").read_bytes()).hexdigest()
            for lang in profiles
        },
        "rows": [],
    }
    with httpx.Client(base_url=args.endpoint.rstrip("/"), timeout=90) as client:
        for suite, case in cases:
            source, language = case["source"], case["lang"]
            if language_parameter:
                pairs = _terms(source, profiles[language], language)
            else:
                pairs = _terms(source, profiles[language])
            guidance = ""
            if pairs:
                guidance = "Reference the following translations:\n" + "\n".join(
                    f"{original} translates to {target}" for original, target in pairs
                ) + "\n\n"
            response = client.post("chat/completions", json={
                "model": args.model,
                "messages": [{"role": "user", "content": guidance + INSTRUCTION + source}],
                **SETTINGS,
            })
            response.raise_for_status()
            translation = response.json()["choices"][0]["message"]["content"].strip()
            if not translation:
                raise ValueError(f"Empty translation: {case['id']}")
            report["rows"].append({
                "suite": suite, "lang": language, "id": case["id"], "source": source,
                "pairs": pairs, "translation": translation,
                "checks": evaluate(case, translation),
            })
    report["score"] = {
        f"{suite}/{lang}": summarize([
            row for row in report["rows"] if row["suite"] == suite and row["lang"] == lang
        ]) for suite in SUITES for lang in profiles
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["score"], ensure_ascii=False))


def compare(args):
    before, after = [json.loads(path.read_text(encoding="utf-8")) for path in args.reports]
    if any(before[key] != after[key] for key in (
        "protocol", "script_sha256", "cases_sha256", "model", "generation"
    )):
        raise ValueError("Both runs must use the same test protocol, cases, model and settings.")
    for group, categories in before["score"].items():
        print(group)
        for name, left in categories.items():
            right = after["score"][group][name]
            print(f"  {name}: {left[0]}/{left[1]} -> {right[0]}/{right[1]}")
    for old, new in zip(before["rows"], after["rows"], strict=True):
        if old["id"] != new["id"]:
            raise ValueError("Case identifiers differ.")
        if old["checks"] != new["checks"]:
            print(f"{old['id']}: {old['translation']}\n  -> {new['translation']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    job = commands.add_parser("run")
    job.add_argument("--app-root", required=True, type=Path)
    job.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    job.add_argument("--model", required=True)
    job.add_argument("--output", required=True, type=Path)
    diff = commands.add_parser("compare")
    diff.add_argument("reports", nargs=2, type=Path)
    args = parser.parse_args()
    if args.command == "run":
        run(args)
    else:
        compare(args)


if __name__ == "__main__":
    main()
