"""Generate the German–Polish glossary by reusing the concepts in the EN–PL IATE index."""

import argparse
import csv
import re
import unicodedata
from collections import Counter
from collections import defaultdict
from dataclasses import dataclass
from operator import attrgetter
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
PROFILES = {
    "01": "01-konstrukcje-spawanie-obrobka",
    "02": "02-materialy-powloki-chemia",
    "03": "03-pomiary-jakosc-automatyka",
    "04": "04-elektrotechnika-i-energia",
    "05": "05-transport-i-okretownictwo",
    "06": "06-instalacje-srodowisko-bhp",
}
GENERIC = {
    "abstand",
    "achse",
    "anlage",
    "auflage",
    "ausführung",
    "bahn",
    "behandlung",
    "blech",
    "boden",
    "druck",
    "einheit",
    "ende",
    "fall",
    "farbe",
    "feld",
    "form",
    "gang",
    "gerät",
    "gruppe",
    "höhe",
    "inhalt",
    "kopf",
    "kraft",
    "lager",
    "last",
    "leistung",
    "leitung",
    "loch",
    "maß",
    "masse",
    "messer",
    "mittel",
    "mutter",
    "oberschicht",
    "platte",
    "probe",
    "punkt",
    "rahmen",
    "rand",
    "regel",
    "reihe",
    "richtung",
    "rohr",
    "schacht",
    "scheibe",
    "schluss",
    "schnitt",
    "schraube",
    "spannweite",
    "stelle",
    "strom",
    "stoff",
    "strecke",
    "tabelle",
    "teil",
    "tiefe",
    "träger",
    "turm",
    "verband",
    "vorlage",
    "vorrichtung",
    "walze",
    "wand",
    "welle",
    "winkel",
    "wirkung",
    "wert",
    "zug",
}


@dataclass(frozen=True)
class Term:
    source: str
    target: str
    entry_id: str
    german_rating: int
    polish_rating: int
    profile: str

    @property
    def rating(self):
        return min(self.german_rating, self.polish_rating), self.polish_rating


def normalize(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


def official_terms(language):
    for form in language.findall("tig"):
        rating = int(form.findtext("descrip[@type='reliabilityCode']", "0"))
        value = normalize(form.findtext("term", ""))
        if (
            rating >= 3
            and form.findtext("termNote[@type='termType']") == "fullForm"
            and 4 <= len(value) <= 135
            and value[0].isalnum()
            and any(char.isalpha() for char in value)
            and not any(char in value for char in "<>\\{}|=@;")
        ):
            yield value, rating


def eligible_source(source):
    if source.lower() in GENERIC:
        return False
    if " " not in source and len(source) < 7:
        return False
    return not re.fullmatch(
        r"\d+(?:[.,]\d+)?(?:\s*[x×*/:-]\s*\d+(?:[.,]\d+)?)+", source, re.I
    )


def extract(archive_path, concepts, excluded):
    matches = defaultdict(list)
    with ZipFile(archive_path) as archive:
        (tbx,) = (name for name in archive.namelist() if name.lower().endswith(".tbx"))
        with archive.open(tbx) as stream:
            for _, entry in etree.iterparse(
                stream, tag="termEntry", resolve_entities=False, no_network=True
            ):
                entry_id = entry.get("id")
                if entry_id in concepts:
                    german = entry.find(f"langSet[@{XML_LANG}='de']")
                    polish = entry.find(f"langSet[@{XML_LANG}='pl']")
                    if german is not None and polish is not None:
                        target = max(
                            official_terms(polish),
                            key=lambda term: term[1],
                            default=None,
                        )
                        if target:
                            target_text, polish_rating = target
                            for source, german_rating in official_terms(german):
                                key = source.lower()
                                if (
                                    key not in excluded
                                    and key != target_text.lower()
                                    and eligible_source(source)
                                ):
                                    matches[key].append(
                                        Term(
                                            source,
                                            target_text,
                                            entry_id,
                                            german_rating,
                                            polish_rating,
                                            concepts[entry_id],
                                        )
                                    )
                entry.clear()
                while entry.getprevious() is not None:
                    del entry.getparent()[0]
    return matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iate_zip", type=Path)
    parser.add_argument("en_iate_index", type=Path)
    parser.add_argument("workshop_phrases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    scores = defaultdict(Counter)
    with args.en_iate_index.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            scores[row["iate_id"]][row["file"]] += 1
    concepts = {
        entry_id: counts.most_common(1)[0][0] for entry_id, counts in scores.items()
    }

    groups = {name: [] for name in PROFILES.values()}
    workshop = set()
    for line in args.workshop_phrases.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            profile = PROFILES[line.split()[1]]
        elif line:
            source, target = map(normalize, line.split("|", 1))
            key = source.lower()
            if key in workshop:
                raise ValueError(f"Duplicate German workshop entry: {source}")
            workshop.add(key)
            groups[profile].append((source, target))

    references = []
    for options in extract(args.iate_zip, concepts, workshop).values():
        best = max(options, key=attrgetter("rating"))
        tied = {term.target.lower() for term in options if term.rating == best.rating}
        if len(tied) == 1:
            groups[best.profile].append((best.source, best.target))
            references.append(best)

    def write_csv(name, rows):
        with (args.output / name).open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(("source", "target", "tgt_lng"))
            writer.writerows(
                (source, target, "pl")
                for source, target in sorted(rows, key=lambda row: row[0].lower())
            )

    for profile, rows in groups.items():
        write_csv(f"{profile}.csv", rows)
        print(profile, len(rows))
    total = sum(len(rows) for rows in groups.values())
    write_csv(
        "slownik-techniczny-de-pl.csv",
        [row for rows in groups.values() for row in rows],
    )
    with (args.output / "pochodzenie-iate.tsv").open(
        "w", encoding="utf-8", newline=""
    ) as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(
            ("source", "target", "iate_id", "reliability_de", "reliability_pl", "file")
        )
        for term in sorted(references, key=attrgetter("source")):
            writer.writerow(
                (
                    term.source,
                    term.target,
                    term.entry_id,
                    term.german_rating,
                    term.polish_rating,
                    term.profile,
                )
            )
    print("DE–PL", total, "IATE", len(references), "warsztat", len(workshop))


if __name__ == "__main__":
    main()
