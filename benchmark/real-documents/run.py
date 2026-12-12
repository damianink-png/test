"""Read public documents and test bounded sample translations and spreadsheet integrity."""

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pymupdf as fitz
from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter
import requests
import xlrd
from requirements import case_checks, cases, compare as compare_constraints
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from langdetect import DetectorFactory, LangDetectException, detect_langs


ROOT = Path(__file__).parent
REPO = ROOT.parent.parent
LIMIT = 24 * 1024 * 1024
XML_LIMIT = 128 * 1024 * 1024
DetectorFactory.seed = 0
TERMS = re.compile(r'\b(weld\w*|schweiß\w*|paint\w*|lackier\w*|coa(?:t|ti)\w*|beschicht\w*|steel|stahl\w*|galvani\w*|verzink\w*|alloy\w*|legier\w*|bolt\w*|schraub\w*|werkstoff\w*|material\w*|machin\w*|bohr\w*|roughness|rauheit)\b',re.I)
CODES = re.compile(r'\b(?:EN ISO|ASTM|DIN|ISO|EN)\s+[A-Z]?\d+(?:[-.:]\d+)*\b|\b[SA]\d{3}[A-Z\d]+\b',re.I)


spec = importlib.util.spec_from_file_location('benchmark_document_formats', REPO/'PDFMathTranslate-next-PL/pdf2zh_next/document_formats.py')
formats = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = formats
spec.loader.exec_module(formats)
spec = importlib.util.spec_from_file_location('benchmark_term_evaluation', REPO/'benchmark/hy-large/run.py')
term_runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(term_runner)


def table(path,delimiter=','):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream,delimiter=delimiter))


def glossary_groups(entries):
    groups = defaultdict(list)
    for source, target in entries.values():
        words = re.findall(r'\w+', source.casefold())
        if words:
            groups[words[0]].append((source, target))
    return groups


def comparison_indexes(directory, contextual=False):
    def pairs(path):
        return {
            ' '.join(row['source'].lower().split()): (row['source'], row['target'])
            for row in table(path)
        }

    baseline, expanded = {}, {}
    for language in ('en', 'de'):
        bundled = pairs(REPO / f'PDFMathTranslate-next-PL/pdf2zh_next/assets/glossaries/technical-{language}-pl.csv')
        if contextual:
            previous = pairs(ROOT / 'glossary-xl' / 'xl' / f'Zwroty-{language.upper()}-PL.csv')
            xl = pairs(directory / f'Zwroty-{language.upper()}-PL.csv')
            if not xl or not xl.items() - previous.items():
                raise ValueError(f'The contextual {language} glossary must contain updated entries')
        else:
            previous = pairs(directory / 'baseline' / f'Zwroty-{language.upper()}-PL.csv')
            xl = pairs(directory / 'xl' / f'Zwroty-{language.upper()}-PL.csv')
            if not previous or not previous.items() <= xl.items() or not xl.keys() - previous.keys():
                raise ValueError(f'The XL glossary must preserve and extend the previous {language} glossary')
        baseline[language] = glossary_groups({**bundled, **previous})
        expanded[language] = glossary_groups({**bundled, **xl})
    return baseline, expanded


def glossary_indexes(reviewed=False, comparison=None, contextual=False):
    if comparison is not None:
        return comparison_indexes(comparison, contextual)
    baseline = {}
    expanded = {}
    extras = {'en':{},'de':{}}
    for row in table(REPO/'benchmark/hy-large/terms.tsv','\t'):
        for lang in extras:
            extras[lang][row[lang].casefold()]=(row[lang],row['pl'])
    for row in table(REPO/'benchmark/hy-glossary/terminy.tsv','\t'):
        extras[row['jezyk']][row['zrodlo'].casefold()]=(row['zrodlo'],row['polski'])
    for lang in extras:
        original={row['source'].casefold():(row['source'],row['target']) for row in table(
            REPO/f'PDFMathTranslate-next-PL/pdf2zh_next/assets/glossaries/technical-{lang}-pl.csv')}
        if reviewed:
            enriched = original.copy()
            for row in table(ROOT/'reviewed-glossary-changes.csv'):
                if row['language'] != lang:
                    continue
                source = row['source']
                key = source.casefold()
                if enriched.get(key) != (source, row['reviewed_target']):
                    raise ValueError(f'The review CSV and the app glossary disagree on {source}')
                if row['previous_target']:
                    original[key] = (source, row['previous_target'])
                else:
                    original.pop(key, None)
        else:
            enriched={**original,**extras[lang]}
        for fields, dest in ((original,baseline),(enriched,expanded)):
            dest[lang] = glossary_groups(fields)
    return baseline,expanded


def matching(text, groups):
    words=set(re.findall(r'\w+',text.casefold()))
    found=[]
    for word in sorted(words):
        for source,target in groups.get(word,[]):
            if re.search(rf'(?<!\w){re.escape(source)}(?!\w)',text,re.I):
                found.append((source,target))
    return sorted(found,key=lambda pair:(-len(pair[0]),pair[0]))[:12]


def reference_terms(text, pairs):
    covered = []
    for pair in sorted(set(pairs), key=lambda pair: (-len(pair[0]), pair[0])):
        matches = [
            match.span()
            for match in re.finditer(rf'(?<!\w){re.escape(pair[0])}(?!\w)', text, re.I)
        ]
        if any(not any(left <= start and end <= right for left, right in covered)
               for start, end in matches):
            yield pair
            covered.extend(matches)


def download(client, row, path):
    with client.get(row['url'],stream=True,timeout=(8,28)) as response:
        response.raise_for_status()
        if not response.url.startswith('https://'):
            raise ValueError('The source redirected outside HTTPS')
        length=response.headers.get('Content-Length')
        if length and length.isdecimal() and int(length)>LIMIT:
            raise ValueError('Remote input exceeds 24 MiB')
        total=0
        digest=hashlib.sha256()
        with path.open('wb') as stream:
            for block in response.iter_content(chunk_size=65536):
                total+=len(block)
                if total>LIMIT:
                    raise ValueError('Input exceeds 24 MiB')
                stream.write(block)
                digest.update(block)
        content_sha=digest.hexdigest()
    if row.get('content_sha256') and content_sha != row['content_sha256']:
        raise ValueError('LFS object checksum differs from pinned repository source')
    if row.get('git_blob'):
        identity=hashlib.sha1(f'blob {total}\0'.encode()+path.read_bytes()).hexdigest()
        if identity!=row['git_blob']:
            raise ValueError('Blob checksum differs from pinned repository source')
    return total,content_sha


def excel_signature(path):
    result=[]
    with ZipFile(path) as book:
        if sum(x.file_size for x in book.infolist())>XML_LIMIT:
            raise ValueError('Uncompressed workbook exceeds 128 MiB')
        for name in sorted(book.namelist()):
            if re.fullmatch(r'xl/worksheets/[^/]+\.xml',name):
                root=ET.fromstring(book.read(name))
                for cell in root.iter():
                    if cell.tag.rsplit('}',1)[-1]!='c':
                        continue
                    for formula in cell:
                        if formula.tag.rsplit('}',1)[-1]=='f':
                            result.append((name,cell.get('r'),tuple(sorted(formula.attrib.items())),formula.text))
    return result


def worksheet_cells(root):
    namespace = f'{{{formats.etree.QName(root).namespace}}}'
    row_index = 0
    for row in root.iter(f'{namespace}row'):
        row_index = int(row.get('r', row_index + 1))
        column = 0
        for cell in row.iterchildren(f'{namespace}c'):
            coordinate = cell.get('r')
            if coordinate:
                row_number, column = coordinate_to_tuple(coordinate)
            else:
                column += 1
                row_number = row_index
                coordinate = f'{get_column_letter(column)}{row_number}'
            yield coordinate, row_number, column, cell


def excel_cells(path, position=None):
    with ZipFile(path) as book:
        if sum(member.file_size for member in book.infolist()) > XML_LIMIT:
            raise ValueError('Uncompressed workbook exceeds 128 MiB')
        overrides, defaults = formats._package_content_types(book)
        workbook, relationships = formats._excel_workbook(book, path.suffix, overrides, defaults)
        linked_strings = next((name for kind, name in relationships.values() if kind == 'sharedStrings'), None)
        shared = ()
        if linked_strings:
            shared = tuple(formats._xml(book.read(linked_strings)).findall('{*}si'))
        parts = formats._xml(book.read(workbook)).findall('./{*}sheets/{*}sheet')
        for sheet in parts[:5] if position is None else parts:
            label = sheet.get('name', '')
            if position is not None and label != position[0]:
                continue
            relation = next((value for key, value in sheet.attrib.items() if key.endswith('}id')), None)
            kind, name = relationships.get(relation, ('', ''))
            if kind != 'worksheet':
                continue
            root = formats._xml(book.read(name))
            for coordinate, row, col, cell in worksheet_cells(root):
                if position is not None:
                    if coordinate != position[1]:
                        continue
                elif row > 240 or col > 36:
                    continue
                groups = tuple(group.text for group in formats._excel_cell_groups(cell, shared))
                if groups:
                    yield f'{label}!{coordinate}', groups


def excel_cell_translation(client, groups, sample, result, language, glossary):
    if len(groups) == 1 and groups[0] == sample:
        return {sample: result}
    translations = {}
    for value in dict.fromkeys(groups):
        stripped = value.strip()
        if not stripped or not re.search(r'[a-zäöüß]{2}', stripped, re.I) or CODES.fullmatch(stripped):
            continue
        if stripped == sample.strip():
            translated = result
        else:
            translated, truncated = llm(client, stripped, language, matching(stripped, glossary))
            if truncated:
                continue
        translations[value] = value[:len(value)-len(value.lstrip())] + translated + value[len(value.rstrip()):]
    return translations


def readable(text):
    text=' '.join(text.split())
    if len(text)<12 or sum(ch.isalpha() for ch in text)<8:
        return ''
    return text


def excerpt_score(text):
    return (5*len(TERMS.findall(text))+min(len(text),400)/80+len(CODES.findall(text))*2)


def limit_excerpt(text):
    if len(text)<=440:
        return text
    heading=text[:440]
    natural=max(heading.rfind('. '),heading.rfind('; '))
    if natural>=160:
        return heading[:natural+1]
    boundary=heading.rfind(' ')
    return heading[:boundary] if boundary>=120 else heading


def extract(path, kind, difference_indexes=None, language='auto'):
    choices=[]
    meta={}
    if kind=='pdf':
        with path.open('rb') as stream:
            if b'%PDF-' not in stream.read(1024):
                raise ValueError('Missing PDF header')
        with fitz.open(str(path)) as pdf:
            if pdf.needs_pass:
                raise ValueError('Password-protected PDF')
            meta['pages']=pdf.page_count
            pages=set(range(min(16,pdf.page_count)))
            if pdf.page_count>16:
                pages.update((i*pdf.page_count)//12 for i in range(1,12))
            meta['pages_sampled']=len(pages)
            for i in sorted(pages):
                for block in pdf[i].get_text('blocks'):
                    if len(block)>6 and block[6]!=0:
                        continue
                    piece=readable(block[4])
                    if piece:
                        choices.append((piece,f'p. {i+1}'))
    elif kind in {'xlsx','xlsm'}:
        meta['formula_count']=len(excel_signature(path))
        for location, groups in excel_cells(path):
            original = ''.join(groups)
            if readable(original) and len(original) <= 440:
                choices.append((original, location))
    elif kind=='xls':
        book=xlrd.open_workbook(str(path),on_demand=True)
        try:
            meta['sheets']=book.nsheets
            for i in range(min(book.nsheets,5)):
                sheet=book.sheet_by_index(i)
                for y in range(min(sheet.nrows,240)):
                    for x,cell in enumerate(sheet.row(y)[:36]):
                        if cell.ctype==xlrd.XL_CELL_TEXT and (candidate:=readable(cell.value)):
                            choices.append((candidate,f'{sheet.name}!R{y+1}C{x+1}'))
        finally:
            book.release_resources()
    elif kind in {'docx', 'pptx'}:
        with ZipFile(path) as book:
            if sum(member.file_size for member in book.infolist()) > XML_LIMIT:
                raise ValueError('Uncompressed Office file exceeds 128 MiB')
            if kind == 'docx':
                part_names = [name for name in book.namelist()
                              if re.fullmatch(r'word/(document|header\d+|footer\d+)\.xml', name)]
                groups = formats._word_paragraphs
            else:
                part_names = [name for name in book.namelist()
                              if re.fullmatch(r'ppt/slides/slide\d+\.xml', name)]
                groups = formats._slide_paragraphs
            if not part_names or '[Content_Types].xml' not in book.namelist():
                raise ValueError('Missing Office document parts')
            for name in sorted(part_names)[:25]:
                root = formats._xml(book.read(name))
                for index, group in enumerate(groups(root), 1):
                    if candidate := readable(group.text):
                        choices.append((candidate, f'{name} #{index}'))
    else:
        contents=path.read_bytes()
        if b'\x00' in contents[:200] and not contents.startswith((b'\xff\xfe',b'\xfe\xff')):
            raise ValueError('A text-format source contains binary data')
        if contents.startswith((b'\xff\xfe',b'\xfe\xff')):
            text=contents.decode('utf-16')
        else:
            text=contents.decode('utf-8-sig',errors='replace')
        if kind=='csv':
            try:
                dialect=csv.Sniffer().sniff(text[:4096], delimiters=',;\t|')
            except csv.Error:
                dialect='excel'
            for i, cells in enumerate(csv.reader(io.StringIO(text),dialect)):
                if i>=300:
                    break
                for j,cell in enumerate(cells[:40]):
                    if (candidate:=readable(cell)):
                        choices.append((candidate,f'R{i+1}C{j+1}'))
        else:
            for i,line in enumerate(text.splitlines()[:420],1):
                if candidate:=readable(line):
                    choices.append((candidate,f'L{i}'))
    if not choices:
        return '',None,meta
    ranked = sorted(choices, key=lambda item: excerpt_score(item[0]), reverse=True)
    if difference_indexes:
        possible = [difference_indexes[language]] if language in difference_indexes else difference_indexes.values()

        def compare(item):
            sample = limit_excerpt(item[0])
            return (any(matching(sample, index) for index in possible), excerpt_score(item[0]))

        candidate, location = max(ranked[:35], key=compare)
    else:
        candidate, location = ranked[0]
    return limit_excerpt(candidate), location, meta


def language_hint(sample, hint):
    if hint in ('en','de'):
        return hint
    try:
        guesses=detect_langs(sample)
    except LangDetectException:
        return None
    if not guesses or guesses[0].lang not in ('en','de') or guesses[0].prob<0.56:
        return None
    return guesses[0].lang


def llm(client, text, language, hints):
    name={'en':'English','de':'German'}[language]
    vocabulary=''
    if hints:
        vocabulary='Reference the following translations:\n'+'\n'.join(f'{a} translates to {b}' for a,b in hints)+'\n\n'
    prompt=(vocabulary+f'Translate the following {name} text into Polish. Preserve part numbers, standards, '
            f'dimensions, numbers and units. Output only the translation.\n\n{text}')
    body={'messages':[{'role':'user','content':prompt}], 'temperature':0.7,'top_p':0.6,'top_k':20,
          'repeat_penalty':1.05,'seed':42,'max_tokens':400}
    response=client.post('http://127.0.0.1:11436/v1/chat/completions',json=body,timeout=(5,135))
    response.raise_for_status()
    choice = response.json()['choices'][0]
    result=choice['message']['content'].strip()
    if not result:
        raise ValueError('Model returned an empty translation')
    return result, choice.get('finish_reason') == 'length'


def preserved(source,target):
    normalize=lambda item:' '.join(item.casefold().split())
    codes={normalize(code) for code in CODES.findall(source)}
    expected=Counter(re.findall(r'\d+(?:[.,]\d+)?',source.replace(',','.')))
    actual=Counter(re.findall(r'\d+(?:[.,]\d+)?',target.replace(',','.')))
    units = re.compile(
        r'(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(mm|cm|m|µm|μm|kg|g|mpa|kpa|pa|kn|n|bar|psi|°\s*[cf]|%)'
        r'(?![\w²³])', re.I,
    )
    def number_units(text):
        return Counter(
            (number.replace(',', '.'), unit.casefold().replace('μ', 'µ').replace(' ', ''))
            for number, unit in units.findall(text)
        )
    source_units, result_units = number_units(source), number_units(target)
    return {'standard_codes_kept':sum(code in normalize(target) for code in codes),'standard_codes':len(codes),
            'numeric_tokens_kept':sum((expected&actual).values()),'numeric_tokens':sum(expected.values()),
            'numeric_tokens_added':sum((actual - expected).values()),
            'values_with_units':sum(source_units.values()),
            'values_with_units_kept':sum((source_units & result_units).values())}


def different_glossary_entries(baseline, candidate):
    return {
        language: {
            word: [pair for pair in pairs if pair not in baseline[language].get(word, [])]
            for word, pairs in groups.items()
        }
        for language, groups in candidate.items()
    }


def shard_rows(manifest,shard,count):
    for row in manifest:
        seed=hashlib.sha256(row['url'].encode()).hexdigest()
        if int(seed[:8],16)%count==shard:
            yield row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--shard',type=int,required=True)
    p.add_argument('--shards',type=int,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--local-root',type=Path)
    p.add_argument('--only-read',action='store_true')
    glossaries = p.add_mutually_exclusive_group()
    glossaries.add_argument('--reviewed-glossary',action='store_true')
    glossaries.add_argument('--comparison-glossaries',type=Path)
    glossaries.add_argument('--contextual-glossary',type=Path)
    p.add_argument('--cases',type=Path)
    p.add_argument('--manifest',type=Path,default=ROOT/'manifest.jsonl')
    p.add_argument('--limit',type=int)
    args=p.parse_args()
    manifest=[json.loads(line) for line in args.manifest.read_text(encoding='utf-8').splitlines()]
    manifest.extend(cases(args.cases))
    docs=list(shard_rows(manifest,args.shard,args.shards))
    if args.limit:
        docs=docs[:args.limit]
    contextual = args.contextual_glossary is not None
    comparison = args.contextual_glossary or args.comparison_glossaries
    baseline,expanded=glossary_indexes(args.reviewed_glossary, comparison, contextual)
    differences = different_glossary_entries(baseline, expanded)
    sampling_terms = differences
    if contextual:
        old_base, old_xl = comparison_indexes(ROOT / 'glossary-xl')
        sampling_terms = different_glossary_entries(old_base, old_xl)
    new_terms = {
        language: {pair for pairs in groups.values() for pair in pairs}
        for language, groups in differences.items()
    }
    candidate_terms = {
        language: {pair for pairs in groups.values() for pair in pairs}
        for language, groups in expanded.items()
    }
    args.out.parent.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    with requests.Session() as client, args.out.open('w',encoding='utf-8') as output:
        retry = Retry(total=1, connect=1, status=1, allowed_methods={'GET'},
                      status_forcelist=(429, 502, 503, 504), respect_retry_after_header=False)
        client.mount('https://', HTTPAdapter(max_retries=retry))
        for n,row in enumerate(docs,1):
            outcome={k:row[k] for k in ('id','family','source','format','url','detail')}
            phase='download'
            try:
                with tempfile.TemporaryDirectory(prefix='bench-doc-') as name:
                    path=Path(name)/f'input.{row["format"]}'
                    if 'text' in row:
                        path.write_text(row['text'], encoding='utf-8')
                    elif args.local_root:
                        path=args.local_root/Path(urlsplit_safe(row['url'])).name
                    else:
                        outcome['bytes'],outcome['sha256']=download(client,row,path)
                    phase='read'
                    is_industry = not row['family'].endswith('-fixture')
                    indexes = sampling_terms if is_industry else None
                    sample,location,meta=extract(path,row['format'],indexes,row['lang'])
                    outcome.update(meta)
                    outcome['location']=location
                    if not sample:
                        outcome['status']='structure-only'
                    elif (language:=language_hint(sample,row['lang'])) is None or args.only_read:
                        outcome['status']='read-only'
                    else:
                        phase='translation'
                        outcome['language']=language
                        outcome['sample_sha256']=hashlib.sha256(sample.encode()).hexdigest()
                        old_hints=matching(sample,baseline[language])
                        old, old_truncated = llm(client,sample,language,old_hints)
                        outcome['before']=preserved(sample,old)
                        if contextual:
                            outcome['before'].update(compare_constraints(sample,old))
                        outcome['base_truncated'] = old_truncated
                        after_hints=matching(sample,expanded[language]) if is_industry else old_hints
                        result=old
                        if after_hints!=old_hints or 'text' in row:
                            expanded_truncated = old_truncated
                            if after_hints != old_hints:
                                result, expanded_truncated = llm(client,sample,language,after_hints)
                            outcome['expanded_truncated'] = expanded_truncated
                            outcome['after']=preserved(sample,result)
                            if contextual:
                                outcome['after'].update(compare_constraints(sample,result))
                                checked = reference_terms(sample, [
                                    pair for pair in old_hints + after_hints if pair in candidate_terms[language]
                                ])
                            elif comparison:
                                checked = reference_terms(sample, old_hints + after_hints)
                            else:
                                checked = [pair for pair in after_hints if pair not in old_hints]
                            outcome['term_checks'] = [
                                {
                                    'source': source, 'target': target,
                                    'old': term_runner.term_present(old, [target]),
                                    'new': term_runner.term_present(result, [target]),
                                    'kind': 'added' if (source, target) in new_terms[language] else 'existing',
                                }
                                for source, target in checked
                            ]
                        if 'text' in row:
                            outcome['control_before'] = case_checks(row, old)
                            outcome['control_after'] = case_checks(row, result)
                        outcome['status']='translated-sample'
                        if row['format'] in {'xlsx','xlsm'}:
                            phase = 'xlsx-roundtrip'
                            sheet, _, coordinate = location.rpartition('!')
                            position = (sheet, coordinate)
                            _, groups = next(excel_cells(path, position))
                            cell_glossary = expanded[language] if is_industry else baseline[language]
                            replacements = excel_cell_translation(
                                client, groups, sample, result, language, cell_glossary
                            ) if len(groups) != 1 or result != sample else {}
                            expected = tuple(replacements.get(group, group) for group in groups)
                            if expected != groups:
                                output_path = Path(name)/f'edited.{row["format"]}'
                                formats.translate_document_text(path, output_path, lambda values: replacements)
                                outcome['excel_formula_signature_equal'] = excel_signature(path) == excel_signature(output_path)
                                _, written = next(excel_cells(output_path, position))
                                outcome['excel_sample_rewritten'] = ''.join(written) == ''.join(expected)
                                outcome['excel_sample_style_groups'] = len(groups)
            except Exception as error:
                outcome['status']=phase+'-error'
                message=str(error).splitlines()[0] if str(error).splitlines() else ''
                outcome['error']=type(error).__name__+': '+re.sub(r'https?://\S+','[URL]',message)[:120]
            counts[outcome['status']]+=1
            print(json.dumps(outcome,ensure_ascii=False),file=output,flush=True)
            if n%10==0 or n==len(docs):
                print(f'Shard {args.shard}: {n}/{len(docs)} documents — {dict(counts)}',flush=True)


def urlsplit_safe(url):
    from urllib.parse import unquote, urlsplit
    return unquote(urlsplit(url).path)


if __name__=='__main__':
    main()
