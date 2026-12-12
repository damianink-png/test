"""Summarize completed and partial shards without republishing source excerpts."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from requirements import cases


ROOT=Path(__file__).parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,required=True)
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--cases',type=Path)
    p.add_argument('--manifest',type=Path,default=ROOT/'manifest.jsonl')
    args=p.parse_args()
    manifest={row['id']:row for line in args.manifest.read_text(encoding='utf-8').splitlines()
              for row in [json.loads(line)]}
    for row in cases(args.cases):
        if row['id'] in manifest:
            raise ValueError(f"Duplicated control ID {row['id']}")
        manifest[row['id']] = row
    received={}
    status=Counter()
    formats=defaultdict(Counter)
    families=defaultdict(Counter)
    terms=defaultdict(lambda:{'documents':set(),'supported':set(),'regressed':set(),'numeric_regression':set()})
    total=Counter()
    by_language = defaultdict(Counter)
    glossary_hits = defaultdict(lambda: defaultdict(Counter))
    controls = defaultdict(lambda: defaultdict(Counter))

    def count_translation(counter, prefix, values, truncated):
        for key, value in values.items():
            counter[prefix + key] += value
        counter[prefix + 'fragments'] += 1
        counter[prefix + 'truncated'] += truncated
        counter[prefix + 'fragments_with_numeric_changes'] += (
            values['numeric_tokens_kept'] != values['numeric_tokens'] or values.get('numeric_tokens_added', 0) > 0
        )
    for path in sorted(args.results.rglob('*.jsonl')):
        for line in path.read_text(encoding='utf-8').splitlines():
            record=json.loads(line)
            if record['id'] not in manifest or record['id'] in received:
                raise ValueError(f'Unexpected or duplicated record {record["id"]}')
            received[record['id']]=record
            phase=record['status']
            status[phase]+=1
            formats[record['format']][phase]+=1
            families[record['family']][phase]+=1
            if record.get('excel_formula_signature_equal') is not None:
                total['excel_roundtrip']+=1
                total['excel_formula_signature_equal']+=record['excel_formula_signature_equal']
                total['excel_text_rewritten']+=record.get('excel_sample_rewritten',False)
                if record.get('excel_sample_style_groups', 0) > 1:
                    total['excel_mixed_style_cells_checked'] += 1
                    total['excel_mixed_style_cells_rewritten'] += record.get('excel_sample_rewritten', False)
            if record.get('excel_formula_signature_equal') is not None:
                if record['formula_count'] > 0:
                    total['saved_workbooks_with_formulas'] += 1
                    total['formulas_inspected'] += record['formula_count']
            if 'before' in record:
                total['translations'] += 1
                language_checks = by_language[record['language']]
                for counter in (total, language_checks):
                    count_translation(counter, 'base_', record['before'], record.get('base_truncated', False))
            if 'control_after' in record and not (record.get('base_truncated') or record.get('expanded_truncated')):
                for variant in ('before', 'after'):
                    checks = record[f'control_{variant}']
                    for language in ('all',record['language']):
                        result = controls[language][variant]
                        result['scored'] += 1
                        result['hits'] += checks['expected_found']
                        result['forbidden'] += checks['forbidden_found']
                        result['constraints'] += checks['constraints_pass']
                        result['all_passed'] += checks['expected_found'] and checks['constraints_pass'] and not checks['forbidden_found']
            if 'after' in record:
                total['parallel_glossary_comparisons'] += 1
                for counter in (total, language_checks):
                    count_translation(counter, 'paired_base_', record['before'], record.get('base_truncated', False))
                    count_translation(counter, 'paired_expanded_', record['after'], record.get('expanded_truncated', False))
                if record.get('base_truncated') or record.get('expanded_truncated'):
                    total['truncated_pairs_removed_from_glossary_review'] += 1
                    continue
                before, after = record['before'], record['after']
                for metric in ('numeric_tokens_kept', 'values_with_units_kept', 'standard_codes_kept', 'technical_constraints_kept'):
                    if before.get(metric, 0) != after.get(metric, 0):
                        change = 'improved' if after.get(metric, 0) > before.get(metric, 0) else 'regressed'
                        total[f'paired_{metric}_{change}'] += 1
            for term in record.get('term_checks',[]):
                group_name = term.get('kind', 'added')
                for language in ('all', record['language']):
                    outcomes = glossary_hits[language][group_name]
                    outcomes['checks'] += 1
                    outcomes['before'] += term['old']
                    outcomes['after'] += term['new']
                    outcomes['gains'] += term['new'] and not term['old']
                    outcomes['losses'] += term['old'] and not term['new']
                group=terms[record['language'],term['source'],term['target']]
                group['documents'].add(record.get('sha256') or record['id'])
                if term['new'] and not term['old']:
                    group['supported'].add(record.get('sha256') or record['id'])
                if term['old'] and not term['new']:
                    group['regressed'].add(record.get('sha256') or record['id'])
                if term['new'] and not term['old'] and 'after' in record:
                    if any(record['after'].get(key, 0) < record['before'].get(key, 0)
                           for key in ('numeric_tokens_kept', 'values_with_units_kept', 'standard_codes_kept')):
                        group['numeric_regression'].add(record.get('sha256') or record['id'])
    summary={'scheduled':len(manifest),'reported':len(received),'missing':len(manifest)-len(received),
             'status':dict(status),'formats':formats,'families':families,'checks':dict(total),
             'translation_by_language':by_language,'paired_term_hits':glossary_hits,'control_cases':controls}
    args.report.mkdir(parents=True,exist_ok=True)
    (args.report/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (args.report/'document-status.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream,delimiter=';')
        writer.writerow(['ID','URL','Źródło','Kategoria','Format','Stan','Język próbki','Strona/komórka','SHA256',
                         'Strony PDF','Liczba formuł','Formuły zachowane po zapisie','Błąd','Tekst sprawdzony po zapisie'])
        for id_,row in manifest.items():
            result=received.get(id_,{})
            writer.writerow([id_,row['url'],row['source'],row['family'],row['format'],result.get('status','brak wyniku'),
                             result.get('language',''),result.get('location',''),result.get('sha256',''),result.get('pages',''),
                             result.get('formula_count',''),result.get('excel_formula_signature_equal',''),result.get('error',''),
                             result.get('excel_sample_rewritten','')])
    if args.cases:
        with (args.report/'control-case-results.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, delimiter=';')
            writer.writerow(['ID', 'Język', 'Temat', 'Tekst źródłowy', 'Stan', 'XL termin', 'XL błąd',
                             'XL warunek', 'Kontekst termin', 'Kontekst błąd', 'Kontekst warunek'])
            for id_, row in manifest.items():
                if row['family'] != 'context-regression':
                    continue
                result = received.get(id_, {})
                checks = ('expected_found', 'forbidden_found', 'constraints_pass')
                writer.writerow([
                    id_, row['lang'], row['topic'], row['text'], result.get('status', 'brak wyniku'),
                    *(result.get(f'control_{variant}', {}).get(check, '')
                      for variant in ('before', 'after') for check in checks),
                ])
    with (args.report/'glossary-review.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream,delimiter=';')
        writer.writerow(['Język','Termin','Sugerowany odpowiednik','Różne dokumenty','Trafienia po zmianie','Regresje terminu','Regresje liczb lub jednostek','Status'])
        for (language,source,target),group in sorted(terms.items(),key=lambda x:(-len(x[1]['supported']),x[0])):
            evidence=len(group['supported'])
            worse=len(group['regressed'])
            numerical = len(group['numeric_regression'])
            state = 'do weryfikacji' if evidence >= 2 and not worse else 'za mało dowodów'
            if numerical:
                state = 'wymaga sprawdzenia liczb w kontekście'
            writer.writerow([language, source, target, len(group['documents']), evidence, worse, numerical, state])
    lines=['# Test publicznego korpusu dokumentów','',f'Zaplanowano {len(manifest)} plików. Zapisano {len(received)} wyników.',
           '', '| Status | Liczba |','| --- | ---: |']
    lines.extend(f'| {key} | {value} |' for key,value in sorted(status.items()))
    if len(received)!=len(manifest):
        lines.append(f'| Brak rekordu | {len(manifest)-len(received)} |')
    lines.extend(['','Test mierzy odczyt, przekład wybranych fragmentów i techniczne kontrole.',
                  'Plik `glossary-review.csv` zawiera propozycje do sprawdzenia na podstawie powtarzalnych wyników.',
                  '', '| Język | Przetłumaczone fragmenty | Porównania słowników |',
                  '| --- | ---: | ---: |'])
    lines.extend(f"| {key} | {value['base_fragments']} | {value['paired_expanded_fragments']} |"
                 for key, value in sorted(by_language.items()))
    if glossary_hits:
        lines.extend(['', '| Język | Hasła | Liczba ocen | Trafienia przed | Trafienia po | Poprawy | Pogorszenia |',
                      '| --- | --- | ---: | ---: | ---: | ---: | ---: |'])
        labels = {'added': 'dodane', 'existing': 'obecne wcześniej'}
        for language, counters in sorted(glossary_hits.items()):
            if language == 'all':
                continue
            for kind, counts in sorted(counters.items()):
                lines.append(
                    f"| {language} | {labels.get(kind, kind)} | {counts['checks']} | "
                    f"{counts['before']} | {counts['after']} | {counts['gains']} | {counts['losses']} |"
                )
    if controls:
        lines.extend(['', '## Przypadki kontrolne', '',
                      '| Język | Wariant | Oceniono | Poprawny termin | Błędna podpowiedź w tekście | Warunek zachowany | Wszystkie kontrole zaliczone |',
                      '| --- | --- | ---: | ---: | ---: | ---: | ---: |'])
        for language, variants in sorted(controls.items()):
            if language == 'all':
                continue
            for variant, label in (('before', 'XL'), ('after', 'kontekstowy')):
                result = variants[variant]
                lines.append(
                    f"| {language} | {label} | {result['scored']} | {result['hits']} | {result['forbidden']} | "
                    f"{result['constraints']} | {result['all_passed']} |"
                )
    (args.report/'Raport.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines))


if __name__=='__main__':
    main()
