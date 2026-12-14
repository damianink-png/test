"""Verify the bundled glossaries, profile subsets and IATE attribution index."""

import csv
from pathlib import Path

from babeldoc.glossary import Glossary

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT.parent / "pdf2zh_next" / "assets" / "glossaries"
EXAMPLES = {
    "en": {
        "fillet weld": "spoina pachwinowa",
        "machining allowance": "naddatek na obróbkę skrawaniem",
        "hot-dip galvanisation": "cynkowanie na gorąco",
        "dry film thickness": "grubość suchej powłoki",
        "specific tensile strength": "wytrzymałość właściwa na rozciąganie",
        "clearance between machines": "odstęp między maszynami",
        "no reportable indications": "brak wskazań podlegających ujęciu w protokole",
        "do not ream before assembly": "nie rozwiercać przed montażem",
    },
    "de": {
        "Kehlnaht": "spoina pachwinowa",
        "Bearbeitungszugabe": "naddatek na obróbkę skrawaniem",
        "Feuerverzinken": "cynkowanie ogniowe",
        "Trockenschichtdicke": "grubość suchej powłoki",
        "spezifische Zugfestigkeit": "wytrzymałość właściwa na rozciąganie",
        "Schweißverfahren": "proces spawania",
        "vor der Montage nicht reiben": "nie rozwiercać przed montażem",
        "Gewinde vor dem Strahlen abdecken": "osłonić gwinty przed obróbką strumieniowo-ścierną",
    },
}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == ["source", "target", "tgt_lng"], path
        rows = list(reader)
    assert all(
        None not in row and row["source"] and row["target"] and row["tgt_lng"] == "pl"
        for row in rows
    ), path
    assert len({Glossary.normalize_source(row["source"]) for row in rows}) == len(
        rows
    ), path
    return {(row["source"], row["target"]) for row in rows}


def verify(source, expected_count, expected_profile_count, expected_iate):
    path = ASSETS / f"technical-{source}-pl.csv"
    profiles = ROOT / f"{source.upper()}-PL"
    rows = read_csv(path)
    assert len(rows) == expected_count
    combined = set()
    for profile in sorted(profiles.glob("0*.csv")):
        subset = read_csv(profile)
        assert not combined.intersection(subset), profile
        combined.update(subset)
    assert len(combined) == expected_profile_count, profiles
    assert combined <= rows
    with (profiles / "pochodzenie-iate.tsv").open(
        encoding="utf-8", newline=""
    ) as stream:
        references = list(csv.DictReader(stream, delimiter="\t"))
    assert len(references) == expected_iate
    assert all(
        int(row[f"reliability_{source}"]) >= 3
        and int(row["reliability_pl"]) >= 3
        and row["iate_id"].startswith("IATE-")
        and (row["source"], row["target"]) in rows
        for row in references
    )
    glossary = Glossary.from_csv(path, target_lang_out="pl")
    assert len(glossary.entries) == expected_count
    matches = dict(glossary.get_active_entries_for_text(". ".join(EXAMPLES[source])))
    assert EXAMPLES[source].items() <= matches.items()
    assert Glossary.from_csv(path, target_lang_out="fr").entries == []
    print(f"{source.upper()}–PL: {len(rows)} haseł, w tym {len(references)} z IATE.")


if __name__ == "__main__":
    verify("en", 8564, 7537, 6275)
    verify("de", 6605, 5551, 4820)
