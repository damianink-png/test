"""Freeze contextual samples, canonical terms, and the current glossary hints."""

import csv
import json
from collections import defaultdict
from pathlib import Path

from pdf2zh_next.config.model import SettingsModel, TranslationSettings
from pdf2zh_next.config.translate_engine_model import OllamaSettings
from pdf2zh_next.document_translation import _terms
from pdf2zh_next.high_level import _get_glossaries


ROOT = Path(__file__).parent
AREAS = {
    'spawanie': ('welding instructions', 'Schweißanweisung', 'welding log', 'Schweißprotokoll'),
    'badania': ('inspection plan', 'Prüfplan', 'inspection report', 'Prüfbericht'),
    'powłoki': ('coating specification', 'Beschichtungsspezifikation', 'coating log', 'Beschichtungsprotokoll'),
    'obróbka': ('machining instructions', 'Bearbeitungsanweisung', 'shop record', 'Werkstattprotokoll'),
    'montaż': ('assembly drawing', 'Montagezeichnung', 'assembly checklist', 'Montageprüfliste'),
    'jakość': ('quality plan', 'Qualitätsplan', 'acceptance record', 'Abnahmeprotokoll'),
}


def make_sentence(language, phase, phrase, ref, area):
    en_doc, de_doc, en_log, de_log = AREAS[area]
    if language == 'en':
        if phase == 'd1':
            return f'Before starting work, verify the entry “{phrase}” in the {en_doc} for reference {ref}.'
        if phase == 'd2':
            return f'Use the {en_log} to record the item “{phrase}” and retain reference {ref} when reporting any discrepancy.'
        return f'If the entry “{phrase}” in the {en_doc} is unclear, record it under {ref} before releasing the part.'
    if phase == 'd1':
        return f'Vor Arbeitsbeginn den Eintrag „{phrase}“ im Dokument {de_doc} zur Referenz {ref} prüfen.'
    if phase == 'd2':
        return f'Den Punkt „{phrase}“ im Dokument {de_log} festhalten und bei einer Abweichung die Referenz {ref} beibehalten.'
    return f'Ist der Eintrag „{phrase}“ im Dokument {de_doc} unklar, diesen vor Freigabe des Bauteils unter {ref} protokollieren.'


def csv_rows(path, delimiter='\t'):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def prepare():
    previous_overrides = defaultdict(list)
    for row in csv_rows(ROOT.parent/'hy-glossary'/'terminy.tsv'):
        previous_overrides[row['jezyk']].append((row['zrodlo'], row['polski']))
    rows = csv_rows(ROOT/'terms.tsv')
    assert len(rows) == 144
    grouped = defaultdict(list)
    for language in ('en', 'de'):
        settings = SettingsModel(translation=TranslationSettings(lang_in=language, lang_out='pl'),
                                 translate_engine_settings=OllamaSettings())
        base = _get_glossaries(settings)
        assert len(base[0].entries) == {'en': 7453, 'de': 5460}[language]
        for number, row in enumerate(rows, 1):
            source = row[language]
            pair_id = f'{language.upper()}{number:03d}'
            sample = {'pair': pair_id, 'language': language, 'source': source, 'target': row['pl'],
                      'aliases': list(filter(None, row['aliases'].split('|'))), 'domain': row['domain'], 'cases': []}
            for phase in ('d1', 'd2', 'v1'):
                case_id = f'{pair_id}-{phase.upper()}'
                identifier = f'QC-{case_id}'
                sentence = make_sentence(language, phase, source, identifier, row['domain'])
                selected = _terms(sentence, base)
                active = [(s, t) for s, t in previous_overrides[language] if s.casefold() in sentence.casefold()]
                superseded = {s.casefold() for s, _ in active}
                hints = active + [pair for pair in selected if pair[0].casefold() not in superseded]
                sample['cases'].append({'id': case_id, 'phase': phase, 'reference': identifier,
                                        'sentence': sentence, 'hints': hints})
            grouped[(language,row['domain'])].append(sample)
    shards = [{'shard': f'{lang}-{index}', 'language': lang, 'pairs': grouped[(lang,domain)]}
              for lang in ('en','de') for index,domain in enumerate(AREAS,1)]
    assert len(shards)==12 and all(len(s['pairs'])==24 for s in shards)
    (ROOT/'cases.json').write_text(json.dumps(shards,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')


if __name__ == '__main__':
    prepare()
