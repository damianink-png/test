"""Summarize completed and partial shards without republishing source excerpts."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT=Path(__file__).parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,required=True)
    p.add_argument('--report',type=Path,required=True)
    args=p.parse_args()
    manifest={row['id']:row for line in (ROOT/'manifest.jsonl').read_text(encoding='utf-8').splitlines()
              for row in [json.loads(line)]}
    received={}
    status=Counter()
    formats=defaultdict(Counter)
    families=defaultdict(Counter)
    terms=defaultdict(lambda:{'documents':set(),'supported':set(),'regressed':set()})
    total=Counter()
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
            if 'before' in record:
                total['translations']+=1
                total['base_numbers']+=record['before']['numeric_tokens']
                total['base_numbers_kept']+=record['before']['numeric_tokens_kept']
                total['base_standard_codes']+=record['before']['standard_codes']
                total['base_standard_codes_kept']+=record['before']['standard_codes_kept']
            if 'after' in record:
                total['parallel_glossary_comparisons']+=1
            for term in record.get('term_checks',[]):
                group=terms[record['language'],term['source'],term['target']]
                group['documents'].add(record.get('sha256') or record['id'])
                if term['new'] and not term['old']:
                    group['supported'].add(record.get('sha256') or record['id'])
                if term['old'] and not term['new']:
                    group['regressed'].add(record.get('sha256') or record['id'])
    summary={'scheduled':len(manifest),'reported':len(received),'missing':len(manifest)-len(received),
             'status':dict(status),'formats':formats,'families':families,'checks':dict(total)}
    args.report.mkdir(parents=True,exist_ok=True)
    (args.report/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (args.report/'document-status.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream,delimiter=';')
        writer.writerow(['ID','URL','Źródło','Kategoria','Format','Stan','Język próbki','Strona/komórka','SHA256',
                         'Strony PDF','Liczba formuł','Formuły zachowane po zapisie','Błąd'])
        for id_,row in manifest.items():
            result=received.get(id_,{})
            writer.writerow([id_,row['url'],row['source'],row['family'],row['format'],result.get('status','brak wyniku'),
                             result.get('language',''),result.get('location',''),result.get('sha256',''),result.get('pages',''),
                             result.get('formula_count',''),result.get('excel_formula_signature_equal',''),result.get('error','')])
    with (args.report/'glossary-review.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream,delimiter=';')
        writer.writerow(['Język','Termin','Sugerowany odpowiednik','Różne dokumenty','Trafienia po zmianie','Regresje','Status'])
        for (language,source,target),group in sorted(terms.items(),key=lambda x:(-len(x[1]['supported']),x[0])):
            evidence=len(group['supported'])
            worse=len(group['regressed'])
            writer.writerow([language,source,target,len(group['documents']),evidence,worse,
                             'do weryfikacji' if evidence>=2 and not worse else 'za mało dowodów'])
    lines=['# Test publicznego korpusu dokumentów','',f'Zaplanowano {len(manifest)} plików. Zapisano {len(received)} wyników.',
           '', '| Status | Liczba |','| --- | ---: |']
    lines.extend(f'| {key} | {value} |' for key,value in sorted(status.items()))
    if len(received)!=len(manifest):
        lines.append(f'| Brak rekordu | {len(manifest)-len(received)} |')
    lines.extend(['','Test mierzy odczyt, przekład wybranych fragmentów i techniczne kontrole.',
                  'Plik `glossary-review.csv` zawiera propozycje do sprawdzenia na podstawie powtarzalnych wyników.'])
    (args.report/'Raport.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines))


if __name__=='__main__':
    main()
