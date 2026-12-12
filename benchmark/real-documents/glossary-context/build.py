"""Combine the earlier supplement with context-specific phrases and audited repairs."""

import csv
from collections import Counter
import json
from pathlib import Path
import unicodedata

ROOT = Path(__file__).parent
BENCH = ROOT.parent
APP = BENCH.parent.parent / 'PDFMathTranslate-next-PL/pdf2zh_next/assets/glossaries'


def key(term):
    return ' '.join(unicodedata.normalize('NFKC', term).lower().split())


def read(path, separator=','):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=separator))


def write(path, fields, rows):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    original = read(ROOT / 'phrases.tsv', '\t')
    esco = read(ROOT / 'esco-phrases.tsv', '\t')
    corrections = read(ROOT / 'reviewed-xl.tsv', '\t')
    totals = {}
    evidence = []
    for language in ('en', 'de'):
        label = f'Zwroty-{language.upper()}-PL.csv'
        baseline = {key(row['source']): row for row in read(BENCH/'glossary-xl/baseline'/label)}
        xl = {key(row['source']): row for row in read(BENCH/'glossary-xl/xl'/label)}
        built_in = {key(row['source']): row for row in read(APP/f'technical-{language}-pl.csv')}
        new = baseline.copy()
        counts = Counter()

        def add(source, target, domain, origin, reference=''):
            identity = key(source)
            if identity in new or identity in built_in:
                counts['existing'] += 1
                return
            assert source and source[0].isalpha() and target and target[0].isalpha(), (source, target)
            new[identity] = dict(source=source, target=target, tgt_lng='pl')
            evidence.append(dict(language=language, source=source, target=target, domain=domain,
                                 origin=origin, reference=reference))
            counts[origin] += 1

        for correction in corrections:
            if correction['language'] != language:
                continue
            source, previous = correction['source'], correction['previous_target']
            record = xl.get(key(source))
            assert record and key(record['target']) == key(previous), correction
            if correction['target']:
                add(source, correction['target'], '', 'korekta XL')
            else:
                assert key(source) not in new and key(source) not in built_in, correction
                counts['excluded audited entries'] += 1

        for row in original:
            add(row[language], row['pl'], row['domain'], 'opracowanie')
        for row in esco:
            add(row[language], row['pl'], row['domain'], 'ESCO 1.2.1', row['reference'])
        write(ROOT/label, ['source','target','tgt_lng'], (new[term] for term in sorted(new)))
        assert baseline.items() <= new.items()
        totals[language] = {
            'entries':len(new), 'preserved':len(baseline), 'new':len(new)-len(baseline),
            'new_or_corrected_against_xl':sum(row != xl.get(term) for term,row in new.items()), **counts,
        }
    write(ROOT/'sources.csv', ['language','source','target','domain','origin','reference'],evidence)
    (ROOT/'inventory.json').write_text(json.dumps(totals,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(totals,ensure_ascii=False))


if __name__ == '__main__':
    main()
