from pathlib import Path

from pdf2zh_next.config.translate_engine_model import TRANSLATION_ENGINE_METADATA_MAP

GLOSSARY_DIRECTORY = Path(__file__).with_name("assets") / "glossaries"
BUNDLED_GLOSSARIES = {
    "en": GLOSSARY_DIRECTORY / "technical-en-pl.csv",
    "de": GLOSSARY_DIRECTORY / "technical-de-pl.csv",
}

TECHNICAL_SYSTEM_PROMPT = (
    "Translate engineering drawings, manuals and inspection records into idiomatic Polish. "
    "Use the supplied glossary in context and inflect terms where needed. Prefer the most "
    "specific glossary phrase when matches overlap. Preserve standards "
    "references, material grades, revision and part identifiers, dimensions, tolerances, "
    "decimal separators, units, formulas and markup placeholders exactly as given. "
    "Keep each action verb, its object, any negation and conditions together. "
    "Preserve the force of requirements, prohibitions and recommendations. "
    "For workshop and BOM instructions use natural Polish instruction forms such as "
    "'oczyścić' and 'nie spawać' when the source instructs the reader to act. "
    "Keep the direction of limits and the reference of relative values, such as a minimum "
    "temperature difference above the dew point. "
    "Translate short labels as well as running text. Follow the requested response format."
)


def _base_language(language: str) -> str:
    return language.lower().replace("_", "-").split("-", 1)[0]


def bundled_glossary_for(engine: str | None, source: str, target: str) -> Path | None:
    metadata = TRANSLATION_ENGINE_METADATA_MAP.get(engine or "")
    if metadata is None or not metadata.support_llm or _base_language(target) != "pl":
        return None
    return BUNDLED_GLOSSARIES.get(_base_language(source))
