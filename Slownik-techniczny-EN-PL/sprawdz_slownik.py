"""Check the package and load each CSV with the installed BabelDOC."""

import csv
from pathlib import Path

from babeldoc.glossary import Glossary

ROOT = Path(__file__).resolve().parent
ALL_TERMS = ROOT / "slownik-techniczny-en-pl.csv"
EXAMPLES = {
    "fillet weld": "spoina pachwinowa",
    "remove weld slag and spatter": "usunąć żużel i odpryski spawalnicze",
    "cold rolling": "walcowanie na zimno",
    "hot-dip galvanisation": "cynkowanie na gorąco",
    "dry film thickness": "grubość suchej powłoki",
    "laminar flow meter": "przepływomierz laminarny",
    "rated value": "wartość znamionowa",
    "track stiffness": "sztywność toru",
    "dynamic viscosity": "lepkość dynamiczna",
    "EN 1090-2": "EN 1090-2",
}


def load_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == ["source", "target", "tgt_lng"], path.name
        rows = list(reader)
    assert all(
        None not in row and row["source"] and row["target"] and row["tgt_lng"] == "pl"
        for row in rows
    ), path.name
    assert len({Glossary.normalize_source(row["source"]) for row in rows}) == len(rows)
    glossary = Glossary.from_csv(path, target_lang_out="pl")
    assert len(glossary.entries) == len(rows), path.name
    return {(row["source"], row["target"]) for row in rows}, glossary


def main():
    all_rows, glossary = load_rows(ALL_TERMS)
    profiles = set()
    for path in sorted(ROOT.glob("0*.csv")):
        rows, _ = load_rows(path)
        assert not profiles.intersection(rows), path.name
        profiles.update(rows)
        print(f"{path.name}: {len(rows)}")
    assert profiles == all_rows
    with (ROOT / "pochodzenie-iate.tsv").open(encoding="utf-8", newline="") as stream:
        references = list(csv.DictReader(stream, delimiter="\t"))
    assert all(
        int(row["reliability_pl"]) >= 3
        and int(row["reliability_en"]) >= 3
        and row["iate_id"].startswith("IATE-")
        and (row["source"], row["target"]) in all_rows
        for row in references
    )
    text = ". ".join(EXAMPLES).replace("fillet weld", "FILLET\nWELD")
    matches = dict(glossary.get_active_entries_for_text(text))
    assert all(matches.get(source) == target for source, target in EXAMPLES.items())
    assert Glossary.from_csv(ALL_TERMS, target_lang_out="de").entries == []
    print(f"OK: {len(all_rows)} haseł, w tym {len(references)} z IATE.")


if __name__ == "__main__":
    main()
