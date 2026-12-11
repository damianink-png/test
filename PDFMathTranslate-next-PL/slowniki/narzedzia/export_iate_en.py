"""Build PDFMathTranslate CSVs from the publicly downloadable IATE TBX."""

from __future__ import annotations

import argparse
import csv
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from operator import attrgetter
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
CORE = "01-konstrukcje-spawanie-obrobka"
MATERIALS = "02-materialy-powloki-chemia"
INSPECTION = "03-pomiary-jakosc-automatyka"
ELECTRICAL = "04-elektrotechnika-i-energia"
TRANSPORT = "05-transport-i-okretownictwo"
FACILITIES = "06-instalacje-srodowisko-bhp"
GROUPS = (CORE, MATERIALS, INSPECTION, ELECTRICAL, TRANSPORT, FACILITIES)

MATERIAL_TERMS = re.compile(
    r"adhes|abrasiv|aerosol|alkali|anodi[sz]|anti.?corro|catalys|cement|"
    r"ceramic|coagul|coat|compound|concrete|copoly|corrosi|degreas|delamin|"
    r"deposition|deterior|detergent|diffus|dispersion|distill|emulsi|enamel|"
    r"epox|etch|fibreglass|fiber glass|filler|film|flammab|floccul|foam|"
    r"galvani[sz]|glass|grout|hardener|hydrat|impregn|inhibitor|lacquer|"
    r"lubric|membrane|metal|microstruct|neutralis|neutraliz|non.?ferrous|"
    r"oxid[ei]|paint|passivat|petroleum|phosphat|pickling|pigment|plastic|"
    r"plating|polymer|primer|protective|reaction|reactivi|recycl|resin|"
    r"rubber|salt spray|sealant|silica|silicon|slurry|solvent|stabili[sz]|"
    r"stainless|steam|steel|substrate|surface|surfact|suspension|"
    r"synthetic|thickener|titanium|toluene|transparent|varnish|viscos|"
    r"volatile|vulcan|waterproof|white spirit|xylene|zinc",
    re.I,
)
MECHANICAL_TERMS = re.compile(
    r"alloy|anchor|assembly|bearing|bend|bolt|braz|cast|clamp|coupl|"
    r"crane|cutting|deform|ductil|fabricat|fasten|fillet|flange|forg|"
    r"gear|girder|grinding|hoist|hydraul|joint|lathe|lattice|machin|"
    r"melting|milling|nozzle|piston|pressur|pump|rivet|rolling|"
    r"seal|shaft|shear|solder|spray|structur|tensil|thread|torque|"
    r"turning|valve|weld|workpiece",
    re.I,
)
INSPECTION_TERMS = re.compile(
    r"accura|acoustic|analysis|calibr|compliance|conform|criterion|criteria|"
    r"detect|diagnos|failure|flow|frequency|hardness|inspect|measure|"
    r"metrolog|modulus|monitor|noise|permeab|pressure|probe|quality|"
    r"reference|reliab|resolution|resistance|sensor|signal|specifi|"
    r"spectr|standard|strength|test|thermal|threshold|toleran|ultrason|verific|vibrat",
    re.I,
)
ENERGY_TERMS = re.compile(
    r"alternat|battery|circuit|conductor|current|electri|energ|engine|"
    r"frequency|generator|grounding|inverter|motor|neutral|ohm|"
    r"phase|photovolta|power|relay|resistor|solar|switch|terminal|"
    r"transformer|transmission line|turbine|volt|wire",
    re.I,
)
FACILITY_TERMS = re.compile(
    r"accident|airflow|asbestos|breath|burner|cabin|chimney|dust|emission|"
    r"filter|fire|flame|flue|fuel|fume|hazard|heating|insulat|"
    r"leak|lighting|noise|occupational|pipe|pipeline|protection|"
    r"refriger|respirat|safety|sewage|smoke|spillage|"
    r"tank|ventilat|waste|water|workplace",
    re.I,
)
NUCLEAR_TERMS = re.compile(
    r"nucle[ao]|radiation|radioactiv|reactor|fission|uranium|plutonium|"
    r"atomic energ|nuclear fuel|spent fuel",
    re.I,
)
SINGLE_TERMS = re.compile(
    r"(?:"
    r"actuat|adhe|alloy|ampere|anod|autoclav|baffle|bear|bench|"
    r"bimetal|blast|bolt|briquet|calibr|carbur|cast|cataly|"
    r"cavit|centrif|cladd|clamp|clevis|coagulat|coat|"
    r"combust|compress|condens|conduct|connect|conve|corro|"
    r"coupl|crank|crush|cylind|debur|defib|delamin|"
    r"densit|depos|dewarp|diffus|discharg|distill|drain|"
    r"duct|elasto|electro|emuls|encod|enduran|"
    r"exhaust|extrud|extrus|fasten|fillet|filter|flang|floccu|"
    r"forge|forging|foundr|freez|fusin|galvani|"
    r"gearmot|gearbox|generat|girder|gouge|graphiti|"
    r"grease|grind|grout|gyrat|harden|hoist|"
    r"hydrau|impregn|induc|inhibit|inject|insula|"
    r"interlock|inverter|lamina|level|lubric|"
    r"machine|machin|magneti|manifol|meter|microstr|milling|"
    r"modulu|motori|nozzle|oxid|passivat|"
    r"permeab|phosphat|photovolta|pipe|piston|plati|"
    r"polymer|pressur|primer|propell|pulle|pump|"
    r"quench|rectif|refrig|releas|resili|resin|resist|"
    r"retard|riveti|riveting|roller|sandblast|"
    r"sealant|sensori|shaft|shrink|silico|"
    r"sinter|solder|soleno|solvent|spectr|"
    r"spring|staini|steel|stiff|substrat|"
    r"suspens|switch|temper|thermo|thread|"
    r"toler|torqu|transduc|transform|turb|"
    r"ultrason|vacu|valve|ventil|viscom|vulcan|weld"
    r")[a-z-]+$",
    re.I,
)
# Terms that frequently denote a different quantity, action or component in another branch.
GENERIC = {
    "action",
    "background",
    "balance",
    "batch",
    "bearing",
    "bearing surface",
    "block",
    "body",
    "capital",
    "case",
    "chamber",
    "characteristic",
    "charge",
    "coat",
    "cold",
    "conductor",
    "control rod",
    "core",
    "design",
    "dimension",
    "element",
    "engine",
    "exposure",
    "film",
    "fire",
    "fluid",
    "form",
    "frame",
    "frequency",
    "flow-through diffusion cell",
    "ground",
    "heat",
    "joint",
    "lead",
    "level",
    "line",
    "link",
    "load",
    "loss",
    "mass",
    "metal",
    "mixing",
    "model",
    "mounting",
    "paint",
    "plate",
    "point",
    "pressure",
    "profile",
    "rate",
    "reference",
    "resistance",
    "scale",
    "section",
    "series",
    "sheet",
    "signal",
    "source",
    "speed",
    "standard",
    "steam",
    "steel",
    "strength",
    "supply",
    "system",
    "tape",
    "temperature",
    "test",
    "tool",
    "type",
    "water",
    "wire",
    "work",
}


@dataclass(frozen=True)
class Match:
    source: str
    target: str
    entry_id: str
    domains: tuple[str, ...]
    english_rating: int
    polish_rating: int

    @property
    def rating(self):
        return min(self.english_rating, self.polish_rating), self.polish_rating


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


def assign_group(source, domains):
    code = set(domains)
    if NUCLEAR_TERMS.search(source):
        return None
    if (
        code & {"4816", "4821"}
        and re.search(
            r"\b(vehicle|truck|axle|road|rail|railway|railroad|ship|vessel|deck|hull|braking)\b",
            source,
            re.I,
        )
        and not MECHANICAL_TERMS.search(source)
    ):
        return TRANSPORT
    if code & {"6816", "6821", "6831"}:
        return CORE
    if code & {"6411", "6406", "6806", "6846"} and MECHANICAL_TERMS.search(source):
        return CORE
    if code & {"6811", "3606", "6806", "6846"} and MATERIAL_TERMS.search(source):
        return MATERIALS
    if code & {"6411", "6406"}:
        return INSPECTION
    if "6826" in code or (
        code & {"6606", "6621", "6626", "3606"} and ENERGY_TERMS.search(source)
    ):
        return ELECTRICAL
    if code & {"4416", "5216", "6611", "6616", "6846"} and FACILITY_TERMS.search(
        source
    ):
        return FACILITIES
    if code & {"4816", "4821"}:
        return TRANSPORT
    if code & {"3606", "6806", "6846"} and INSPECTION_TERMS.search(source):
        return INSPECTION
    return None


def eligible_source(source):
    if source.casefold() in GENERIC or re.fullmatch(
        r"\d+(?:[.,]\d+)?(?:\s*[x×*/:-]\s*\d+(?:[.,]\d+)?)+",
        source,
        re.I,
    ):
        return False
    if " " not in source:
        return len(source) >= 7 and bool(SINGLE_TERMS.fullmatch(source))
    return not re.search(
        r"\b(directive|convention|regulation|association|committee|institute|"
        r"international organi[sz]ation|member state|working party|european union|"
        r"action plan|roadmap|observatory)\b",
        source,
        re.I,
    )


def extract(archive_path, excluded):
    matches = defaultdict(list)
    with ZipFile(archive_path) as archive:
        (tbx,) = (name for name in archive.namelist() if name.lower().endswith(".tbx"))
        with archive.open(tbx) as stream:
            for _, entry in etree.iterparse(
                stream, tag="termEntry", resolve_entities=False, no_network=True
            ):
                domains = tuple(
                    sorted(
                        {
                            code
                            for node in entry.findall(
                                "descripGrp/descrip[@type='subjectField']"
                            )
                            for code in re.findall(r"\b\d{2,6}\b", node.text or "")
                        }
                    )
                )
                english = entry.find(f"langSet[@{XML_LANG}='en']")
                polish = entry.find(f"langSet[@{XML_LANG}='pl']")
                if domains and english is not None and polish is not None:
                    best_target = max(
                        official_terms(polish), key=lambda term: term[1], default=None
                    )
                    if best_target:
                        target, polish_rating = best_target
                        for source, english_rating in official_terms(english):
                            key = source.casefold()
                            if (
                                key not in excluded
                                and key != target.casefold()
                                and not re.fullmatch(
                                    r"E[ -]?\d{3,4}[a-z]?", target, re.I
                                )
                                and eligible_source(source)
                                and assign_group(source, domains)
                            ):
                                matches[key].append(
                                    Match(
                                        source,
                                        target,
                                        entry.get("id"),
                                        domains,
                                        english_rating,
                                        polish_rating,
                                    )
                                )
                entry.clear()
                while entry.getprevious() is not None:
                    del entry.getparent()[0]
    return matches


def workshop_rows(seed_path, phrases_path):
    with seed_path.open(encoding="utf-8-sig", newline="") as stream:
        base = [(row["source"], row["target"]) for row in csv.DictReader(stream)]
    extra = [
        tuple(line.split("|", 1))
        for line in phrases_path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    rows = {
        normalize(source).casefold(): (source, target)
        for source, target in base + extra
    }
    if len(rows) != len(base) + len(extra):
        raise ValueError("Duplicate English workshop entry")
    return rows


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("source", "target", "tgt_lng"))
        writer.writerows(
            (source, target, "pl")
            for source, target in sorted(rows, key=lambda row: row[0].casefold())
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iate_zip", type=Path)
    parser.add_argument("original_csv", type=Path)
    parser.add_argument(
        "--phrases",
        type=Path,
        default=Path(__file__).with_name("zwroty-warsztatowe.txt"),
    )
    parser.add_argument("--output", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    workshop = workshop_rows(args.original_csv, args.phrases)
    candidates = extract(args.iate_zip, workshop)
    groups = {name: [] for name in GROUPS}
    groups[CORE].extend(workshop.values())
    references = []
    skipped = 0

    for key in sorted(candidates):
        options = candidates[key]
        best = max(options, key=attrgetter("rating"))
        # Distinct preferred equivalents suggest homonymy or differing contexts.
        tied = {
            option.target.casefold()
            for option in options
            if option.rating == best.rating
        }
        if len(tied) != 1:
            skipped += 1
            continue
        group = assign_group(best.source, best.domains)
        groups[group].append((best.source, best.target))
        references.append(
            (
                best.source,
                best.target,
                best.entry_id,
                " ".join(best.domains),
                best.english_rating,
                best.polish_rating,
                group,
            )
        )

    for name, rows in groups.items():
        write_csv(args.output / f"{name}.csv", rows)
        print(f"{name}\t{len(rows)}")
    rows = [row for group in groups.values() for row in group]
    write_csv(args.output / "slownik-techniczny-en-pl.csv", rows)
    with (args.output / "pochodzenie-iate.tsv").open(
        "w", encoding="utf-8", newline=""
    ) as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(
            (
                "source",
                "target",
                "iate_id",
                "domains",
                "reliability_en",
                "reliability_pl",
                "file",
            )
        )
        writer.writerows(references)
    print(
        f"Razem\t{len(rows)}\twarsztat\t{len(workshop)}\tIATE\t{len(references)}\tpominięte przy remisie\t{skipped}"
    )


if __name__ == "__main__":
    main()
