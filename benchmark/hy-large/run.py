"""Discover missing terminology, then validate the selected hints on new sentences."""

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen


MARKER = re.compile(r'\[\s*([A-Z]{2}\d{3}-[DV]\d)\s*\]', re.I)
BATCH_SIZE = 6


def tokens(text):
    nfd = unicodedata.normalize('NFD', text.casefold().replace('ł', 'l'))
    return re.findall(r'\w+', ''.join(c for c in nfd if not unicodedata.combining(c)))


def word_matches(actual, target):
    if actual == target:
        return True
    if min(len(actual), len(target)) < 4:
        return False
    if actual.startswith(target):
        return len(actual)-len(target) <= 3
    return len(target) >= 5 and actual.startswith(target[:-1]) and abs(len(actual)-len(target)) <= 2


def term_present(text, targets):
    actual = tokens(text)
    for target in targets:
        expected = tokens(target)
        if not expected:
            continue
        for i, first in enumerate(actual):
            if not word_matches(first, expected[0]):
                continue
            position = i + 1
            for word in expected[1:]:
                if position >= len(actual) or not word_matches(actual[position], word):
                    break
                position += 1
            else:
                return True
    return False


def evaluate(text, case, pair):
    return {
        'term_ok': term_present(text, [pair['target'], *pair['aliases']]),
        'reference_ok': case['reference'] in text,
    }


def clean_key(text):
    return ' '.join(tokens(text))


def pack_hints(items):
    entries = {}
    for _, hints in items:
        for source, target in hints:
            entries.setdefault(clean_key(source), (source, target))
    return list(entries.values())


def translate_batch(items, language, metrics):
    hints = pack_hints(items)
    direction = {'en':'English','de':'German'}[language]
    terminology = ''
    if hints:
        terminology = 'Reference the following translations:\n' + '\n'.join(
            f'{source} translates to {target}' for source, target in hints
        ) + '\n\n'
    if len(items) == 1:
        body = items[0][0]['sentence']
        format_rule = 'Output only the translated text.'
    else:
        body = '\n'.join(f'[{case["id"]}] {case["sentence"]}' for case, _ in items)
        format_rule = ('Keep every record identifier in square brackets unchanged, once and in the original order, '
                       'with its translation on the same line. Output only the records.')
    prompt = (terminology + f'Translate the following {direction} text into Polish. '
              f'Translate the technical terms inside quotation marks. Keep alphanumeric references unchanged. '
              f'{format_rule}\n\n{body}')
    request = Request('http://127.0.0.1:11436/v1/chat/completions',
                      data=json.dumps({'messages':[{'role':'user','content':prompt}],
                      'temperature':0.7,'top_p':0.6,'top_k':20,'repeat_penalty':1.05,
                      'seed':42,'max_tokens':120*len(items)}).encode(),
                      headers={'Content-Type':'application/json'})
    metrics['requests'] += 1
    with urlopen(request, timeout=160) as response:
        decoded = json.load(response)['choices'][0]['message']['content'].strip()
    if len(items) == 1:
        if not decoded:
            raise ValueError(f'No translation returned for {items[0][0]["id"]}')
        return [decoded]
    markers = list(MARKER.finditer(decoded))
    if [m.group(1).upper() for m in markers] == [case['id'] for case, _ in items]:
        pieces = [decoded[m.end():markers[i+1].start() if i+1<len(markers) else len(decoded)].strip()
                  for i,m in enumerate(markers)]
        if all(pieces):
            return pieces
    metrics['splits'] += 1
    middle = len(items)//2
    return translate_batch(items[:middle],language,metrics) + translate_batch(items[middle:],language,metrics)


def translate(items, language, metrics, reuse=None):
    results = {}
    for offset in range(0,len(items),BATCH_SIZE):
        group = items[offset:offset+BATCH_SIZE]
        if reuse and all(case['id'] in reuse and hints == case['hints'] for case,hints in group):
            for case,_ in group:
                results[case['id']]=reuse[case['id']]
                metrics['reused']+=1
            continue
        for (case,_), text in zip(group,translate_batch(group,language,metrics),strict=True):
            results[case['id']]=text
        print(f'{language}: {offset+len(group)}/{len(items)} consecutive segments',flush=True)
    assert len(results)==len(items)
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shard',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    shards=json.loads(Path(__file__).with_name('cases.json').read_text(encoding='utf-8'))
    shard=next(x for x in shards if x['shard']==args.shard)
    language=shard['language']
    pairs=shard['pairs']
    metrics=Counter()
    started=perf_counter()
    discover=[(c,c['hints']) for pair in pairs for c in pair['cases'] if c['phase'] in ('d1','d2')]
    print(f'{args.shard}: discovery ({len(discover)} segments)',flush=True)
    discovery=translate(discover,language,metrics)
    candidates={}
    for pair in pairs:
        tests=[c for c in pair['cases'] if c['phase'] in ('d1','d2')]
        missed=[c['id'] for c in tests if not evaluate(discovery[c['id']],c,pair)['term_ok']]
        already_correct=any(clean_key(src)==clean_key(pair['source']) and
                            term_present(tgt,[pair['target'],*pair['aliases']])
                            for c in pair['cases'] for src,tgt in c['hints'])
        if missed and not already_correct:
            candidates[pair['pair']]=missed
    print(f'{args.shard}: validation ({len(pairs)} unseen segments); candidates: {len(candidates)}',flush=True)
    original=[]
    expanded=[]
    for pair in pairs:
        case=next(c for c in pair['cases'] if c['phase']=='v1')
        hints=case['hints']
        original.append((case,hints))
        if pair['pair'] in candidates:
            key=clean_key(pair['source'])
            hints=[[pair['source'],pair['target']]] + [hint for hint in hints if clean_key(hint[0])!=key]
        expanded.append((case,hints))
    control=translate(original,language,metrics)
    updated=translate(expanded,language,metrics,reuse=control)
    rows=[]
    for pair in pairs:
        records=[]
        for case in pair['cases']:
            c=case['id']
            if case['phase']!='v1':
                records.append({**case,'baseline':discovery[c],
                                'baseline_check':evaluate(discovery[c],case,pair)})
            else:
                records.append({**case,'baseline':control[c],'expanded':updated[c],
                                'baseline_check':evaluate(control[c],case,pair),
                                'expanded_check':evaluate(updated[c],case,pair)})
        rows.append({**pair,'cases':records,'candidate':candidates.get(pair['pair'],[])})
    result={'shard':args.shard,'pairs':rows,'stats':dict(metrics),'seconds':round(perf_counter()-started,1)}
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False)+'\n',encoding='utf-8')
    print(f'{args.shard}: finished with {dict(metrics)}',flush=True)


if __name__=='__main__':
    main()
