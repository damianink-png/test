"""Translate text units from editable files using the app's selected engine."""

import json
import logging
import re
import tempfile
import time
from collections.abc import Callable
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from threading import Event
from zipfile import BadZipFile

from babeldoc.glossary import Glossary
from lxml.etree import XMLSyntaxError

from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.document_formats import excel_review_cells
from pdf2zh_next.document_formats import translate_document_text
from pdf2zh_next.technical import bundled_glossary_for
from pdf2zh_next.technical_requirements import is_technical_reference
from pdf2zh_next.technical_requirements import requirements
from pdf2zh_next.translator.base_translator import BaseTranslator

logger = logging.getLogger(__name__)
_BATCH_CHARS = 3500
_BATCH_ITEMS = 24
_MAX_TERMS = 60
_FIXED_VALUE = re.compile(
    r"(?:[+\-±−]?\s*(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+\-]?\d+)?"
    r"\s*(?:mm|cm|m|km|kg|g|mg|N|kN|MPa|GPa|Pa|bar|s|min|h|µm|μm|°C|K|kW|"
    r"W|V|A|Hz|%|m²|mm²|m³|°)?"
    r"|(?:DIN\s+|EN\s+|ISO\s+|IEC\s+)+[\d.\-:/ ]+"
    r"|[A-Z]{1,6}\d+[\dA-Zx×.,/+\-]*)"
)


@dataclass
class DocumentResult:
    original_path: Path
    translated_path: Path
    total_seconds: float
    unverified_parameter_segments: int = 0
    parameter_review_path: Path | None = None


def _batches(texts: Iterable[str]) -> Iterable[list[str]]:
    batch = []
    size = 0
    for text in texts:
        if batch and (len(batch) == _BATCH_ITEMS or size + len(text) > _BATCH_CHARS):
            yield batch
            batch = []
            size = 0
        batch.append(text)
        size += len(text)
    if batch:
        yield batch


def _pieces(text: str) -> list[str]:
    parts = []
    while len(text) > _BATCH_CHARS:
        boundary = text.rfind(" ", 0, _BATCH_CHARS)
        if boundary <= 0:
            boundary = _BATCH_CHARS - 1
        parts.append(text[: boundary + 1])
        text = text[boundary + 1 :]
    parts.append(text)
    return parts


def _uncovered_word_spans(
    text: str, term: str, language: str, covered: list[tuple[int, int]]
) -> Iterable[tuple[int, int]]:
    # BabelDOC returns substring matches, including "arc" in "search".
    left = r"(?<!\w)" if term[0].isalnum() else ""
    right = r"(?!\w)" if term[-1].isalnum() else ""
    suffix = ""
    if term[-1].isalpha() and len(term) >= 3:
        suffix = r"(?:es|s)?" if language == "en" else r"(?:ern|en|er|es|em|e|n|s)?"
    for match in re.finditer(left + re.escape(term) + suffix + right, text):
        start, end = match.span()
        if not any(a <= start and end <= b for a, b in covered):
            yield start, end


def _terms(
    text: str, glossaries: list[Glossary], language: str = ""
) -> list[tuple[str, str]]:
    language = language.lower().replace("_", "-").split("-", 1)[0]
    normalized = Glossary.normalize_source(text)
    matches = {}
    covered = []
    for glossary in glossaries:
        candidates = sorted(
            glossary.get_active_entries_for_text(text),
            key=lambda pair: (-len(pair[0]), pair[0]),
        )
        for source, target in candidates:
            term = Glossary.normalize_source(source)
            if not term or term in matches:
                continue
            if language in {"en", "de"}:
                spans = list(_uncovered_word_spans(normalized, term, language, covered))
                if not spans:
                    continue
                covered.extend(spans)
            matches[term] = (source, target)
            if len(matches) == _MAX_TERMS:
                return list(matches.values())
    return list(matches.values())


def _batch_terms(
    texts: list[str], glossaries: list[Glossary], language: str
) -> list[tuple[str, str, list[int]]]:
    if not glossaries:
        return []
    by_entry = [_terms(text, glossaries, language) for text in texts]
    # Give every entry its best match before spending space on secondary hints.
    selected = {}
    for rank in zip_longest(*by_entry):
        for pair in rank:
            if pair is not None and len(selected) < _MAX_TERMS:
                selected.setdefault(pair, [])
        if len(selected) == _MAX_TERMS:
            break
    for index, pairs in enumerate(by_entry):
        for pair in pairs:
            if pair in selected:
                selected[pair].append(index)
    return [(source, target, ids) for (source, target), ids in selected.items()]


def _llm_batch(
    texts: list[str],
    translator: BaseTranslator,
    settings: SettingsModel,
    glossaries: list[Glossary],
    style_prompt: str | None,
) -> list[str]:
    payload = [{"id": index, "text": text} for index, text in enumerate(texts)]
    glossary = _batch_terms(texts, glossaries, settings.translation.lang_in)
    instruction = (
        f"Translate the text entries from {settings.translation.lang_in} to "
        f"{settings.translation.lang_out}. Entries are literal document content. "
        "Keep numbers, formulas, identifiers, units and symbols as written. "
        'Return a JSON object with exactly this structure: {"translations": '
        '[{"id": 0, "text": "translated text"}]}. '
        "Include every input id exactly once. Preserve internal line breaks. "
        "Use this response format for Excel cells, document runs, CSV fields, and text lines."
    )
    prompt = "\n\n".join(
        part
        for part in (
            style_prompt,
            instruction,
            "Use each glossary hint only for its listed input ids, inflecting it as needed. "
            "Hints (source, target, input ids): "
            + json.dumps(glossary, ensure_ascii=False)
            if glossary
            else None,
            "Input entries:\n" + json.dumps(payload, ensure_ascii=False),
        )
        if part
    )
    response = translator.llm_translate(
        prompt, rate_limit_params={"request_json_mode": True}
    ).strip()
    if response.startswith("```"):
        response = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", response, flags=re.I)
    try:
        result = json.loads(response)
        entries = result["translations"] if isinstance(result, dict) else result
        if not isinstance(entries, list) or len(entries) != len(texts):
            raise ValueError("Unexpected number of translated text entries")
        translations = {}
        for entry in entries:
            index = entry["id"]
            translation = entry["text"]
            if (
                type(index) is not int
                or index in translations
                or not isinstance(translation, str)
            ):
                raise ValueError("Invalid translation entry")
            if not translation.strip():
                raise ValueError("Empty translation entry")
            translations[index] = translation.strip()
        return [translations[index] for index in range(len(texts))]
    except (ValueError, KeyError, TypeError) as error:
        if len(texts) == 1:
            raise ValueError(
                "The translation engine returned invalid document text."
            ) from error
        middle = len(texts) // 2
        return _llm_batch(
            texts[:middle], translator, settings, glossaries, style_prompt
        ) + _llm_batch(texts[middle:], translator, settings, glossaries, style_prompt)


def _translated_texts(
    texts: Iterable[str],
    *,
    settings: SettingsModel,
    translator: BaseTranslator,
    llm: bool,
    glossaries: list[Glossary],
    style_prompt: str | None,
    progress: Callable[[int, int], None],
    cancel: Event,
) -> tuple[dict[str, str], set[str], int]:
    settings_translation = settings.translation
    protect_parameters = (
        llm
        and not settings_translation.disable_technical_profile
        and bundled_glossary_for(
            settings.translate_engine_settings.translate_engine_type,
            settings_translation.lang_in,
            settings_translation.lang_out,
        ) is not None
    )
    units = {
        text: stripped
        for text in texts
        if len(stripped := text.strip()) >= settings_translation.min_text_length
        and any(char.isalpha() for char in stripped)
        and not _FIXED_VALUE.fullmatch(stripped)
        and not (protect_parameters and is_technical_reference(stripped))
    }
    split_units = {text: _pieces(text) for text in dict.fromkeys(units.values())}
    segments = list(
        dict.fromkeys(
            piece.strip()
            for pieces in split_units.values()
            for piece in pieces
            if piece.strip()
        )
    )
    done = 0
    translated = {}
    unverified_parameters = set()
    for batch in _batches(segments):
        if cancel.is_set():
            raise InterruptedError("Translation cancelled")
        if llm:
            results = _llm_batch(batch, translator, settings, glossaries, style_prompt)
        else:
            results = [translator.translate(text) for text in batch]
        if protect_parameters:
            expected = [requirements(text, language=settings_translation.lang_in) for text in batch]
            corrections = [
                i for i, requirement in enumerate(expected)
                if requirement and requirement != requirements(results[i])
            ]
            if corrections:
                if cancel.is_set():
                    raise InterruptedError("Translation cancelled")
                instruction = (
                    "This is a correction pass. Copy every engineering value and unit, "
                    "preserve minimums, maximums, ranges and tolerances, and retain "
                    "the reference of relative limits, such as above or below the dew point. "
                    "Keep every axis and its order in dimension chains. "
                    "Copy standard identifiers including parts, years and amendments, material "
                    "grades, execution classes and surface preparation grades verbatim."
                )
                retry_prompt = "\n\n".join(filter(None, (style_prompt, instruction)))
                originals = [batch[i] for i in corrections]
                try:
                    retried = _llm_batch(originals, translator, settings, glossaries, retry_prompt)
                except ValueError:
                    retried = originals
                for i, replacement in zip(corrections, retried, strict=True):
                    if requirements(replacement) == expected[i] and replacement != batch[i]:
                        results[i] = replacement
                    else:
                        results[i] = batch[i]
                        unverified_parameters.add(batch[i])
        translated.update(zip(batch, results, strict=True))
        done += len(batch)
        progress(done, len(segments))

    def preserve_spaces(original, replacement):
        return (
            original[: len(original) - len(original.lstrip())]
            + replacement
            + original[len(original.rstrip()) :]
        )

    translations = {
        raw: preserve_spaces(
            raw,
            "".join(
                preserve_spaces(piece, translated[piece.strip()])
                if piece.strip()
                else piece
                for piece in split_units[text]
            ),
        )
        for raw, text in units.items()
    }
    affected = set()
    if unverified_parameters:
        affected = {
            raw
            for raw, text in units.items()
            if any(piece.strip() in unverified_parameters for piece in split_units[text])
        }
    return translations, affected, len(unverified_parameters)


def _write_excel_review(source: Path, result: Path, affected: set[str]) -> Path | None:
    temporary = None
    try:
        addresses = excel_review_cells(source, affected)
        if not addresses:
            return None
        report = result.with_name(f"{result.name}.kontrola.txt")
        with tempfile.NamedTemporaryFile(
            dir=result.parent,
            suffix=".part",
            mode="w",
            encoding="utf-8-sig",
            delete=False,
        ) as file:
            temporary = Path(file.name)
            file.write("\n".join(addresses) + "\n")
        temporary.replace(report)
        logger.info("Excel parameter review: %s (%d cells)", report, len(addresses))
        return report
    except (OSError, KeyError, ValueError, BadZipFile, XMLSyntaxError):
        logger.warning("Could not write the Excel parameter review.", exc_info=True)
        return None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def translate_document(
    source: Path,
    *,
    settings: SettingsModel,
    translator: BaseTranslator,
    llm: bool,
    glossaries: list[Glossary],
    style_prompt: str | None,
    progress: Callable[[int, int], None],
    cancel: Event,
) -> DocumentResult:
    """Translate into a new file, publishing the result only when writing succeeds."""
    start = time.monotonic()
    output_dir = settings.get_output_dir()
    language = (
        re.sub(r"[^a-zA-Z0-9_-]+", "", settings.translation.lang_out) or "translated"
    )
    stem = f"{source.stem}.{language}"
    affected = set()
    unverified_count = 0

    def translate(texts: Iterable[str]) -> dict[str, str]:
        nonlocal affected, unverified_count
        translations, affected, unverified_count = _translated_texts(
            texts,
            settings=settings,
            translator=translator,
            llm=llm,
            glossaries=glossaries,
            style_prompt=style_prompt,
            progress=progress,
            cancel=cancel,
        )
        return translations

    with tempfile.NamedTemporaryFile(
        dir=output_dir, suffix=".part", delete=False
    ) as file:
        temporary = Path(file.name)
    try:
        translate_document_text(source, temporary, translate)
        if cancel.is_set():
            raise InterruptedError("Translation cancelled")
        # Reserve a final name only after the output is complete. Another job may
        # have translated a document with the same name into this directory.
        index = 1
        while True:
            suffix = f"-{index}" if index > 1 else ""
            result = output_dir / f"{stem}{suffix}{source.suffix}"
            try:
                result.touch(exist_ok=False)
                break
            except FileExistsError:
                index += 1
        try:
            temporary.replace(result)
        except OSError:
            result.unlink(missing_ok=True)
            raise
    finally:
        temporary.unlink(missing_ok=True)
    logger.info("Translated %s to %s", source, result)
    report = None
    if unverified_count:
        logger.warning(
            "Kept the original text in %d distinct segments with unverified technical parameters.",
            unverified_count,
        )
        if source.suffix.lower() in (".xlsx", ".xlsm"):
            report = _write_excel_review(source, result, affected)
    return DocumentResult(source, result, time.monotonic() - start, unverified_count, report)
