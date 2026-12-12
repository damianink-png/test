"""Detect common numerical constraints and score explicitly annotated regression cases."""

from collections import Counter
from decimal import Decimal
import json
import re
import unicodedata


NUMBER = r'[+\-−]?\s*(?:\d+(?:[.,]\d+)?|[.,]\d+)'
UNIT = r'(?:mm|cm|m|µm|μm|kg|g|mpa|gpa|kpa|pa|kn|n|bar|psi|°\s*[cf]|%)'
VALUE = rf'(?P<value>{NUMBER})\s*(?P<unit>{UNIT})(?![\w²³])'
MINIMUM = r'>=|≥|at least|no less than|not less than|min(?:imum)?\.?|mindestens|co najmniej|nie mniej niż'
MAXIMUM = r'<=|≤|at most|no more than|not more than|shall not exceed|must not exceed|not greater than|not exceed|max(?:imum)?\.?|höchstens|maximal|nie więcej niż|nie może przekraczać|nie przekracza(?:ć)?'
SYMBOLS = (('ge', MINIMUM), ('le', MAXIMUM), ('pm', '±'), ('lt', '<(?![=])'), ('gt', '>(?![=])'))
PREFIX = [
    (kind, re.compile(rf'(?<!\w)(?:{operators})\s*[:=]?\s*{VALUE}', re.I))
    for kind, operators in SYMBOLS
]
NAMED_LIMITS = [
    ('ge', re.compile(rf'\b(?:minimum|minimaln\w*|mindest\w+)\b[^.\n\d]{{0,100}}\b(?:is|shall be|wynosi|beträgt)\s+{VALUE}', re.I)),
    ('le', re.compile(rf'\b(?:maximum|maksymaln\w*|höchst\w+)\b[^.\n\d]{{0,100}}\b(?:is|shall be|wynosi|beträgt)\s+{VALUE}', re.I)),
]
SUFFIX = [
    ('le', re.compile(rf'(?<!\w){VALUE}\s+(?:nicht überschreiten|nie może przekraczać)', re.I)),
    ('ge', re.compile(rf'(?<!\w){VALUE}\s+(?:nicht unterschreiten)', re.I)),
]
RANGE = re.compile(
    rf'(?<!\w)(?P<first>{NUMBER})\s*(?P<first_unit>{UNIT})?\s*'
    rf'(?:–|—|-(?=\s*[+−-]?\s*[\d.,])|\bto\b|\bbis\b|\bdo\b)\s*'
    rf'(?P<last>{NUMBER})\s*(?P<unit>{UNIT})(?![\w²³])',
    re.I,
)
BETWEEN = re.compile(
    rf'\b(?:between|zwischen|między|pomiędzy)\s+(?P<first>{NUMBER})\s*(?P<first_unit>{UNIT})?\s*'
    rf'(?:\band\b|\bund\b|\ba\b|\bi\b)\s*(?P<last>{NUMBER})\s*(?P<unit>{UNIT})(?![\w²³])',
    re.I,
)


def number(value):
    return Decimal(re.sub(r'\s+', '', value).replace(',', '.').replace('−', '-'))


def unit(value):
    return re.sub(r'\s+', '', value.casefold()).replace('μ', 'µ')


def constraints(text):
    found = Counter()
    seen = set()
    for kind, regex in PREFIX + SUFFIX + NAMED_LIMITS:
        for match in regex.finditer(text):
            occurrence = (kind, match.span('value'))
            if occurrence not in seen:
                found[(kind, number(match['value']), unit(match['unit']))] += 1
                seen.add(occurrence)
    for regex in (RANGE, BETWEEN):
        for match in regex.finditer(text):
            end_unit = unit(match['unit'])
            if match['first_unit'] and unit(match['first_unit']) != end_unit:
                continue
            found[('range', number(match['first']), number(match['last']), end_unit)] += 1
    return found


def compare(source, target):
    expected, actual = constraints(source), constraints(target)
    return {
        'technical_constraints': sum(expected.values()),
        'technical_constraints_kept': sum((expected & actual).values()),
        'technical_constraints_added': sum((actual - expected).values()),
    }


def case_checks(case, output):
    normalized = ' '.join(unicodedata.normalize('NFKC', output).casefold().split())
    alternatives = case.get('expected', [])
    forbidden = case.get('forbidden', [])
    values = compare(case['text'], output)
    return {
        'expected_found': not alternatives or any(term.casefold() in normalized for term in alternatives),
        'forbidden_found': any(term.casefold() in normalized for term in forbidden),
        'constraints_pass': not values['technical_constraints'] or (
            values['technical_constraints'] == values['technical_constraints_kept']
            and not values['technical_constraints_added']
        ),
    }


def cases(path):
    if path is None:
        return []
    data = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    return [
        dict(row, family='context-regression', format='txt', source='syntetyczny przypadek kontrolny',
             detail=row['topic'], url=f"urn:benchmark:context:{row['id']}")
        for row in data
    ]
