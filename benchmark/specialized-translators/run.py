"""Translate the same fixed EN/DE sample with two specialized models."""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen


# Eight paired cases from the previous Hy-MT3 pilot, plus four from the same corpus.
CASES = [(2, 2), (3, 3), (6, 1), (8, 2), (9, 3), (10, 2),
         (11, 3), (13, 2), (14, 1), (16, 1), (18, 1), (19, 3)]
LANGUAGES = {"en": "English", "de": "German"}


def translate(engine, language, text, sample):
    if engine == "hy-mt3-7b":
        url = "http://127.0.0.1:11436/v1/chat/completions"
        prompt = (
            "Translate the following text into Polish. Note that you should only "
            "output the translated result without any additional explanation:\n\n" + text
        )
        body = {
            "temperature": 0.7, "top_p": 0.6, "top_k": 20,
            "repeat_penalty": 1.05, "seed": 42, "max_tokens": 192,
        }
    else:
        url = "http://127.0.0.1:11435/api/chat"
        source = LANGUAGES[language]
        prompt = (
            f"You are a professional {source} ({language}) to Polish (pl) translator. "
            f"Your goal is to accurately convey the meaning and nuances of the original {source} "
            "text while adhering to Polish grammar, vocabulary, and cultural sensitivities.\n"
            "Produce only the Polish translation, without any additional explanations or commentary. "
            f"Please translate the following {source} text into Polish:\n\n\n{text}"
        )
        body = {
            "model": "translategemma:12b", "stream": False, "keep_alive": "30m",
            "options": {"temperature": 0.0, "seed": 42, "num_predict": 192, "num_ctx": 2048},
        }
    body["messages"] = [{"role": "user", "content": prompt}]
    request = Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=100) as response:
        result = json.load(response)
    if engine == "hy-mt3-7b":
        answer = result["choices"][0]["message"]["content"]
    else:
        answer = result["message"]["content"]
    if not answer or not answer.strip():
        raise ValueError(f"Empty translation for {sample}")
    return answer.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["hy-mt3-7b", "translategemma-12b"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    corpus = Path(__file__).parent.parent / "pdfmathtranslate" / "corpus.tsv"
    with corpus.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert len(rows) == 60
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("w", encoding="utf-8") as output:
        for language in LANGUAGES:
            for document, index in CASES:
                case = rows[(document - 1) * 3 + index - 1]
                assert case["document"].startswith(f"{document:02d}_")
                sample = f"{language.upper()}{document:02d}.{index}"
                started = perf_counter()
                translated = translate(args.engine, language, case[language], sample)
                line = json.dumps({
                    "engine": args.engine, "id": sample, "language": language,
                    "document": case["document"], "source": case[language],
                    "reference": case["pl"], "translation": translated,
                    "seconds": round(perf_counter() - started, 2),
                }, ensure_ascii=False)
                print(line, file=output, flush=True)
                print(line, flush=True)


if __name__ == "__main__":
    main()
