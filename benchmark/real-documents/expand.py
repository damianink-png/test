"""Build the expanded corpus from the original audit and additional public sources."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import quote, urljoin, urlsplit
from xml.etree import ElementTree as ET

import requests

import collect as corpus


ROOT = Path(__file__).parent
WORK_TERMS = re.compile(
    r'weld|coat|paint|steel|metal|corros|galvani|fabricat|rigging|bolt|machin|hoist|'
    r'crane|workshop|grind|abrasiv|pressure vessel|ventilat|fasten|lifting|construction|'
    r'concrete|structur|scaffold|respirator|solvent|forklift|material handling', re.I,
)
EXCLUDED = re.compile(r'ammunition|armament|firearm|miss[il]+le|weapon|gunpowder|nuclear|ordnance|explosive|munitions|ammunit', re.I)
GERMAN_TOPICS = (
    ('Schweißarbeiten', 'welding'), ('Schweißen', 'welding'), ('Schneidarbeiten', 'welding'),
    ('Lackieren', 'coating'), ('Lackierarbeiten', 'coating'), ('Korrosionsschutz', 'coating'),
    ('Oberflächenbehandlung', 'coating'), ('Beschichten', 'coating'),
    ('Metallbau', 'steel_requirements'), ('Stahlbau', 'steel_requirements'),
    ('Stahl', 'steel_requirements'), ('Oberflächentechnik', 'materials'),
    ('Schleifen', 'machining'), ('Zerspanung', 'machining'), ('Drehmaschine', 'machining'),
    ('Bohren', 'machining'), ('CNC', 'machining'), ('Metall', 'machining'),
    ('Metallbearbeitung', 'machining'), ('Blechbearbeitung', 'machining'),
    ('Kühlschmierstoffe', 'machining'), ('Pressen', 'machining'),
    ('Kran', 'industrial_requirements'), ('Lastaufnahme', 'industrial_requirements'),
    ('Anschlagmittel', 'industrial_requirements'), ('Arbeitsmittel', 'industrial_requirements'),
    ('Gefahrstoffe', 'industrial_requirements'), ('Druckbehälter', 'industrial_requirements'),
    ('Metallindustrie', 'industrial_requirements'), ('Maschinensicherheit', 'industrial_requirements'),
    ('Bauarbeiten', 'industrial_requirements'), ('Gerüstbau', 'industrial_requirements'),
    ('Lüftung', 'industrial_requirements'),
)


def previous_rows(path):
    old_rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    for row in old_rows:
        if row['family'] == 'bom' or EXCLUDED.search(row['url'] + row['detail']):
            continue
        if row['source'].startswith('Gesetze im Internet'):
            yield row
            continue
        corpus.add(row['url'], row['family'], row['source'], row['format'], row['lang'],
                   row['size'], row['git_blob'], row['detail'])
    return


def mirror_laws(old_laws):
    repo = 'bundestag/gesetze'
    revision = corpus.github('api', f'repos/{repo}/commits/master')['sha']

    def resolve(row):
        code = urlsplit(row['url']).path.strip('/').split('/')[0]
        if not re.fullmatch(r'[a-z0-9_]+', code):
            return None
        url = f'https://raw.githubusercontent.com/{repo}/{revision}/{code[0]}/{code}/index.md'
        try:
            body = corpus.get(url).content
            if len(body) >= 500:
                return row, url, len(body)
        except requests.RequestException:
            pass
        return None

    with ThreadPoolExecutor(max_workers=10) as pool:
        for record in pool.map(resolve, old_laws):
            if record:
                row, url, size = record
                corpus.add(url, row['family'], 'bundestag/gesetze – niemieckie archiwum przepisów',
                           'txt', 'de', size=size, detail=row['detail'])


def more_german():
    root = 'https://publikationen.dguv.de'

    def search(topic):
        query, family = topic
        url = f'{root}/search?sSearch={quote(query)}&sPerPage=96'
        try:
            body = corpus.get(url).text
        except requests.RequestException:
            return []
        hits = {}
        for match in re.finditer(r'href="https://publikationen\.dguv\.de/regelwerk/[^"]+?/(\d+)/([^"?#]+)"', body):
            item, name = match.groups()
            if not EXCLUDED.search(name):
                hits.setdefault(item, name)
        return [(item, name, family) for item, name in list(hits.items())[:50]]

    with ThreadPoolExecutor(max_workers=6) as pool:
        hits = {}
        for page in pool.map(search, GERMAN_TOPICS):
            for item, name, family in page:
                hits.setdefault(item, (name, family))

    def probe(item):
        identifier, (name, family) = item
        url = f'{root}/widgets/pdf/download/article/{identifier}'
        if url in corpus.seen_urls:
            return None
        try:
            result = requests.head(url, timeout=(6, 12), allow_redirects=True)
            if result.ok and 'pdf' in result.headers.get('Content-Type', '').casefold():
                return url, name, family
        except requests.RequestException:
            pass
        return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        for record in pool.map(probe, list(hits.items())[:410]):
            if record:
                url, name, family = record
                corpus.add(url, family, 'DGUV – publikacje branżowe', 'pdf', 'de', detail=name)


def more_us_rules():
    def read(volume):
        stem, part = volume
        domain = f'https://www.govinfo.gov/content/pkg/CFR-2025-{stem}'
        try:
            document = ET.fromstring(corpus.get(f'{domain}/xml/CFR-2025-{stem}.xml').content)
        except (requests.RequestException, ET.ParseError):
            return []
        matches = []
        for element in document.iter('SECTION'):
            section = element.findtext('SECTNO', '')
            title = element.findtext('SUBJECT', '')
            match = re.fullmatch(r'§\s*(\d+)\.(\d+)', section.strip())
            if not match or not title or '[Reserved]' in title or EXCLUDED.search(title):
                continue
            if part and match[1] != part:
                continue
            if not part and not WORK_TERMS.search(title):
                continue
            category = 'welding' if re.search(r'weld', title, re.I) else 'coating' if re.search(r'coat|paint|solvent', title, re.I) else 'industrial_requirements'
            url = f'{domain}/pdf/CFR-2025-{stem}-sec{match[1]}-{match[2]}.pdf'
            matches.append((url, category, title))
        return matches

    volumes = [('title29-vol8','1926'),('title29-vol9','1926'),('title29-vol7','1915'),
               ('title30-vol1',None),('title30-vol2',None),('title40-vol12',None),
               ('title40-vol13',None),('title40-vol32',None),('title49-vol3',None)]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for report in pool.map(read, volumes):
            for url, family, title in report[:240]:
                corpus.add(url, family, 'GovInfo – dodatkowe sekcje CFR (2025)', 'pdf', 'en', detail=title)


def recover_boms(old):
    jobs = [row for row in old if row['family'] == 'bom' and not EXCLUDED.search(row['url'] + row['detail'])]
    corpus.bom_search()
    jobs.extend(row for row in corpus.rows if row['family'] == 'bom')
    corpus.rows[:] = [row for row in corpus.rows if row['family'] != 'bom']
    for row in jobs:
        corpus.seen_urls.discard(row['url'])

    def verify(row):
        url = row['url']
        if EXCLUDED.search(url + row['detail']):
            return
        try:
            with requests.get(url, stream=True, timeout=(6, 12)) as response:
                response.raise_for_status()
                header = next(response.iter_content(4096), b'')
            oid = None
            if row['format'] == 'xlsx':
                if header.startswith(b'version https://git-lfs.github.com/spec/v1'):
                    match = re.search(rb'^oid sha256:([a-f0-9]{64})$', header, re.M)
                    if not match:
                        return
                    oid = match[1].decode('ascii')
                    url = url.replace('://raw.githubusercontent.com/', '://media.githubusercontent.com/media/', 1)
                    with requests.get(url, stream=True, timeout=(6, 12)) as response:
                        response.raise_for_status()
                        header = next(response.iter_content(4096), b'')
                if not header.startswith(b'PK\x03\x04'):
                    return
            elif not header or b'\x00' in header[:100] or header.startswith((b'PK\x03\x04', b'version https://git-lfs.github.com/')):
                return
            return url, row, oid
        except requests.RequestException:
            return

    with ThreadPoolExecutor(max_workers=10) as pool:
        for record in pool.map(verify, {row['url']: row for row in jobs}.values()):
            if record:
                url, row, oid = record
                if url not in corpus.seen_urls:
                    corpus.add(url, 'bom', row['source'], row['format'], row['lang'], detail=row['detail'])
                    if oid:
                        corpus.rows[-1]['content_sha256'] = oid


def fixture_sources():
    paths = [
        ('LibreOffice/core','sc/qa/unit/data/functions',{'xlsx','xlsm','xls','csv'},'spreadsheet-fixture',260),
        ('LibreOffice/core','sc/qa/unit/data/contentCSV',{'csv'},'spreadsheet-fixture',200),
        ('ClosedXML/ClosedXML','ClosedXML.Tests/Resource/Other',{'xlsx','xlsm','csv'},'spreadsheet-fixture',200),
        ('ClosedXML/ClosedXML','ClosedXML.Tests/Resource/TryToLoad',{'xlsx','xlsm'},'spreadsheet-fixture',180),
        ('LibreOffice/core','sw/qa/extras/ooxmlexport',{'docx'},'office-fixture',1450),
        ('LibreOffice/core','sw/qa/extras/ooxmlimport',{'docx'},'office-fixture',350),
        ('LibreOffice/core','sw/qa/extras/uiwriter',{'docx','pdf'},'office-fixture',380),
        ('LibreOffice/core','sd/qa/unit/data',{'pptx','pdf'},'office-fixture',920),
        ('apache/poi','test-data/document',{'docx'},'office-fixture',230),
        ('apache/poi','test-data/slideshow',{'pptx'},'office-fixture',220),
        ('nissl-lab/npoi','testcases/test-data/spreadsheet',{'xlsx','xlsm','xls','csv'},'spreadsheet-fixture',430),
        ('qpdf/qpdf','qpdf/qtest/qpdf',{'pdf'},'pdf-fixture',760),
        ('veraPDF/veraPDF-corpus','PDF_A-1b',{'pdf'},'pdf-fixture',1000),
        ('py-pdf/pypdf','resources',{'pdf'},'pdf-fixture',300),
    ]
    for args in paths:
        try:
            corpus.repo_files(*args)
        except Exception as error:
            print(f'Skipped {args[0]}/{args[1]}: {type(error).__name__}', flush=True)


def main():
    old_file = ROOT / 'manifest.jsonl'
    old = [json.loads(line) for line in old_file.read_text(encoding='utf-8').splitlines()]
    laws = list(previous_rows(old_file))
    mirror_laws(laws)
    print('After German legal archive:', len(corpus.rows), flush=True)
    more_us_rules()
    print('After new CFR sections:', len(corpus.rows), flush=True)
    more_german()
    print('After new DGUV documents:', len(corpus.rows), flush=True)
    recover_boms(old)
    fixture_sources()
    rows = sorted(corpus.rows, key=lambda row: (row['family'], row['source'], row['url']))
    rows = [row for row in rows if not EXCLUDED.search(row['detail'] + ' ' + row['source'] + ' ' + row['url'])]
    assert len(rows) > 4000
    assert sum(row['lang'] == 'de' for row in rows) > 114
    assert sum(row['family'] == 'bom' and row['format'] == 'xlsx' for row in rows) > 30
    for index, row in enumerate(rows, 1):
        row['id'] = f'EXT-{index:05d}'
    inventory = {
        'documents': len(rows),
        'new_urls': len({row['url'] for row in rows} - {row['url'] for row in old}),
        'by_family': dict(Counter(row['family'] for row in rows)),
        'by_format': dict(Counter(row['format'] for row in rows)),
        'by_language_hint': dict(Counter(row['lang'] for row in rows)),
        'bom_formats': dict(Counter(row['format'] for row in rows if row['family'] == 'bom')),
        'sources': dict(Counter(row['source'] for row in rows)),
    }
    (ROOT / 'manifest-expanded.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
    (ROOT / 'inventory-expanded.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in inventory.items() if key != 'sources'}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
