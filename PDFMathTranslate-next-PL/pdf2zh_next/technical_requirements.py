"""Recognize measurable requirements in English, German and Polish text."""

import re
from collections import Counter
from decimal import Decimal


_NUMBER = r"[+\-−]?\s*(?:\d{1,3}(?:[.,\u00a0\u202f ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?|[.,]\d+)"
_UNIT = r"(?:mm|cm|m|µm|μm|kg|g|mpa|gpa|kpa|pa|kn|n|bar|psi|°\s*[cf]|%)"
_VALUE = rf"(?P<value>{_NUMBER})\s*(?P<unit>{_UNIT})(?![\w²³])"
_MIN = (
    r"at least|no less than|not less than|min(?:imum)?\.?|mindestens|"
    r"co najmniej|przynajmniej|nie mniej niż"
)
_MAX = (
    r"at most|no more than|not more than|shall not exceed|must not exceed|"
    r"not greater than|not exceed|max(?:imum)?\.?|höchstens|maximal|najwyżej|"
    r"nie więcej niż|nie może przekraczać|nie przekracza(?:ć)?"
)
_WORD_START = r"(?<!\w)"
_PREFIXES = (
    ("minimum", r">=|≥", _MIN),
    ("maximum", r"<=|≤", _MAX),
    ("tolerance", "±", ""),
    ("less", r"<(?![=])", r"less than|weniger als|mniej niż"),
    ("more", r">(?![=])", r"greater than|more than|mehr als|więcej niż"),
)
_LIMITS = [
    (
        kind,
        re.compile(
            rf"(?:{symbols}{f'|{_WORD_START}(?:{words})' if words else ''})"
            rf"\s*(?:o\s+)?[:=]?\s*{_VALUE}",
            re.IGNORECASE,
        ),
    )
    for kind, symbols, words in _PREFIXES
] + [
    (
        "minimum",
        re.compile(
            rf"\b(?:minimum|minimaln\w*|mindest\w+)\b[^.\n\d]{{0,100}}"
            rf"\b(?:is|shall be|wynosi|beträgt)\s+{_VALUE}",
            re.IGNORECASE,
        ),
    ),
    (
        "maximum",
        re.compile(
            rf"\b(?:maximum|maksymaln\w*|höchst\w+)\b[^.\n\d]{{0,100}}"
            rf"\b(?:is|shall be|wynosi|beträgt)\s+{_VALUE}",
            re.IGNORECASE,
        ),
    ),
    ("minimum", re.compile(rf"(?<!\w){_VALUE}\s+nicht unterschreiten", re.IGNORECASE)),
    ("maximum", re.compile(rf"(?<!\w){_VALUE}\s+nicht überschreiten", re.IGNORECASE)),
]
_FIRST = rf"(?P<first>{_NUMBER})\s*(?P<first_unit>{_UNIT})?"
_LAST = rf"(?P<last>{_NUMBER})\s*(?P<unit>{_UNIT})(?![\w²³])"
_RANGES = (
    re.compile(rf"(?<!\w){_FIRST}\s*(?:[–—-]|\bto\b|\bbis\b|\bdo\b)\s*{_LAST}", re.IGNORECASE),
    re.compile(
        rf"\b(?:between|zwischen|między|pomiędzy)\s+{_FIRST}\s*"
        rf"(?:and|und|a|i)\s+{_LAST}",
        re.IGNORECASE,
    ),
)
_MEASURE = re.compile(rf"(?<![\w.,]){_VALUE}", re.IGNORECASE)
_DEW_POINT = r"(?:the\s+dew\s+point|dew\s+point|(?:dem|den|der)\s+taupunkt|taupunkt|(?:temperatur[ayę]\s+)?punkt\w*\s+rosy)"
_ABOVE = r"(?:above|higher\s+than|über|höher\s+als|powyżej|ponad|(?:wyższ\w*|cieplejsz\w*)\s+(?:od|niż))"
_BELOW = r"(?:below|lower\s+than|unter|niedriger\s+als|poniżej|(?:niższ\w*|chłodniejsz\w*)\s+(?:od|niż))"
_DEW_AFTER = tuple(
    (direction, re.compile(rf"^\s*{words}\s+{_DEW_POINT}\b", re.IGNORECASE))
    for direction, words in (("above-dew-point", _ABOVE), ("below-dew-point", _BELOW))
)
_DEW_BEFORE = (
    (
        "above-dew-point",
        re.compile(
            rf"\b(?:exceeds?|przekracz\w*|przewyższ\w*)\s+{_DEW_POINT}\s+(?:by|o)\s*$"
            rf"|\b{_ABOVE}\s+{_DEW_POINT}\s+(?:by|o|um)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "below-dew-point",
        re.compile(rf"\b{_BELOW}\s+{_DEW_POINT}\s+(?:by|o|um)\s*$", re.IGNORECASE),
    ),
)


def _number(text: str, language: str) -> Decimal:
    value = re.sub(r"\s+", "", text).replace("−", "-")
    if "," in value and "." in value:
        separator = "," if value.rfind(",") > value.rfind(".") else "."
        grouping = "." if separator == "," else ","
        value = value.replace(grouping, "")
    elif language in {"en", "de"}:
        grouping = "," if language == "en" else "."
        groups = value.lstrip("+-").split(grouping)
        if len(groups) > 1 and groups[0] not in {"", "0"} and all(len(group) == 3 for group in groups[1:]):
            value = value.replace(grouping, "")
    # Multiple separators in this branch are grouping marks.
    if value.count(".") > 1 or value.count(",") > 1:
        value = value.replace(".", "").replace(",", "")
    return Decimal(value.replace(",", "."))


def _unit(text: str) -> str:
    return re.sub(r"\s+", "", text.casefold()).replace("μ", "µ")


def _reference(text: str, start: int, end: int) -> str:
    tail = text[end : end + 80]
    for direction, pattern in _DEW_AFTER:
        if pattern.search(tail):
            return direction
    head = text[max(0, start - 100) : start]
    for direction, pattern in _DEW_BEFORE:
        if pattern.search(head):
            return direction
    return ""


def requirements(text: str, language: str = "pl") -> Counter[tuple]:
    """Return canonical requirements, keeping the operator and its reference."""
    language = language.lower().replace("_", "-").split("-", 1)[0]
    found = Counter()
    covered = []
    # Prefer the stricter interpretation for overlapping forms, e.g.
    # "no more than" is a maximum, even though it also contains "more than".
    candidates = []
    for kind, pattern in _LIMITS:
        candidates.extend((kind, match) for match in pattern.finditer(text))
    candidates.sort(key=lambda item: (item[1].start(), -len(item[1].group())))
    for kind, match in candidates:
        start, end = match.span("value")
        if any(left <= start and end <= right for left, right in covered):
            continue
        reference = _reference(text, match.start(), match.end("unit"))
        found[(kind, _number(match["value"], language), _unit(match["unit"]), reference)] += 1
        covered.append(match.span())
    for pattern in _RANGES:
        for match in pattern.finditer(text):
            low, high = _number(match["first"], language), _number(match["last"], language)
            unit = _unit(match["unit"])
            if low > high or match["first_unit"] and _unit(match["first_unit"]) != unit:
                continue
            if any(left <= match.start("first") and match.end("last") <= right for left, right in covered):
                continue
            found[("range", low, high, unit)] += 1
            covered.append(match.span())
    for match in _MEASURE.finditer(text):
        start, end = match.span("value")
        if any(left <= start and end <= right for left, right in covered):
            continue
        reference = _reference(text, match.start(), match.end("unit"))
        found[("value", _number(match["value"], language), _unit(match["unit"]), reference)] += 1
    return found
