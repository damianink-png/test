"""Translate each test case using one of two frozen glossary selections."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--glossary", choices=["current", "reviewed"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    samples = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    assert len(samples) == 32
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("w", encoding="utf-8") as output:
        for sample in samples:
            pairs = sample[args.glossary]
            hints = ""
            if pairs:
                hints = "Reference the following translations:\n" + "\n".join(
                    f"{source} translates to {target}" for source, target in pairs
                ) + "\n\n"
            prompt = (hints + "Translate the following text into Polish. Note that you should only "
                      "output the translated result without any additional explanation:\n\n" + sample["source"])
            body = {"messages": [{"role": "user", "content": prompt}], "temperature": 0.7,
                    "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05, "seed": 42, "max_tokens": 192}
            request = Request("http://127.0.0.1:11436/v1/chat/completions", data=json.dumps(body).encode(),
                              headers={"Content-Type": "application/json"})
            started = perf_counter()
            with urlopen(request, timeout=100) as response:
                result = json.load(response)["choices"][0]["message"]["content"].strip()
            assert result, sample["id"]
            row = {"id": sample["id"], "translation": result, "seconds": round(perf_counter()-started, 2)}
            line = json.dumps(row, ensure_ascii=False)
            print(line, file=output, flush=True)
            print(line, flush=True)


if __name__ == "__main__":
    main()
