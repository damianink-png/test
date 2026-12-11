"""Freeze source URLs and provenance without republishing the input documents."""

import html
import json
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit
from xml.etree import ElementTree as ET

import requests


ROOT = Path(__file__).parent
LIMIT = 24 * 1024 * 1024
rows = []
seen_urls = set()
seen_blobs = set()


def github(*args):
    p = subprocess.run(['gh', *args], text=True, capture_output=True, check=True)
    return json.loads(p.stdout)


def add(url, family, source, kind, lang='auto', size=None, blob=None, detail=''):
    if url in seen_urls or (blob and blob in seen_blobs) or (size and size > LIMIT):
        return
    seen_urls.add(url)
    if blob:
        seen_blobs.add(blob)
    rows.append({'url': url, 'family': family, 'source': source, 'format': kind, 'lang': lang,
                 'size': size, 'git_blob': blob, 'detail': detail})


def repo_files(repo, path, extensions, family, cap=1500):
    meta = github('api', f'repos/{repo}')
    commit = github('api', f'repos/{repo}/commits/{meta["default_branch"]}')['sha']
    children = github('api', f'repos/{repo}/contents/{path}?ref={commit}')
    hits = [{'path':x['name'],'size':x.get('size',0),'sha':x['sha']}
            for x in children if x['type']=='file']
    for child in children:
        if child['type']=='dir':
            tree=github('api',f'repos/{repo}/git/trees/{child["sha"]}?recursive=1')['tree']
            hits.extend({**x,'path':child['name']+'/'+x['path']} for x in tree if x['type']=='blob')
    before=len(rows)
    for entry in sorted(hits,key=lambda x:x['path'].casefold()):
        kind=Path(entry['path']).suffix.lower().lstrip('.')
        if kind not in extensions or not 100 <= entry.get('size',0) <= LIMIT:
            continue
        url=f'https://raw.githubusercontent.com/{repo}/{commit}/{quote(path+"/"+entry["path"])}'
        add(url,family,repo,kind,size=entry['size'],blob=entry['sha'],detail=entry['path'])
        if len(rows)-before>=cap:
            break
    print(repo,path,len(rows)-before,flush=True)


def get(url):
    r=requests.get(url,timeout=(8,25))
    r.raise_for_status()
    return r


def bom_search():
    found=[]
    for suffix in ('xlsx','csv'):
        try:
            hits=github('search','code','--extension',suffix,'--filename','BOM','--limit','80',
                        '--json','path,repository,url')
            found.extend((row,suffix) for row in hits if not row['repository']['isPrivate'] and not row['repository']['isFork'])
        except subprocess.CalledProcessError:
            continue
    def license_id(repo):
        try:
            return repo,(github('api',f'repos/{repo}').get('license') or {}).get('spdx_id','')
        except subprocess.CalledProcessError:
            return repo,''
    repos=sorted({h['repository']['nameWithOwner'] for h,_ in found})
    allowed=('MIT','Apache-2.0','GPL-','LGPL-','BSD-','CC-','EUPL-','MPL-','CERN-','Unlicense')
    with ThreadPoolExecutor(max_workers=8) as pool:
        licenses=dict(pool.map(license_id,repos))
    for row,suffix in found:
        repo=row['repository']['nameWithOwner']
        raw_path=urlsplit(row['url']).path.removeprefix('/'+repo+'/blob/')
        if not licenses[repo].startswith(allowed) or not re.match(r'^[a-f0-9]{40}/',raw_path):
            continue
        if not re.search(r'(?i)bom|bill.of.materials',row['path']):
            continue
        if re.search(r'(?i)weapon|missile|firearm|ammunition',repo+'/'+row['path']):
            continue
        add(f'https://raw.githubusercontent.com/{repo}/{raw_path}','bom',repo,suffix,
            detail=f'{row["path"]} | repo license {licenses[repo]}')


def us_technical_rules():
    stem='CFR-2025-title29-vol5'
    domain=f'https://www.govinfo.gov/content/pkg/{stem}'
    root=ET.fromstring(get(domain+f'/xml/{stem}.xml').content)
    for section in root.iter('SECTION'):
        number=section.findtext('SECTNO','')
        subject=section.findtext('SUBJECT','')
        match=re.search(r'\b1910\.(\d+)\s*$',number)
        if not match or not subject or '[Reserved]' in subject:
            continue
        code=int(match[1])
        family='welding' if 251<=code<=255 else 'coating' if code in {94,107,108,124,125,126} else 'industrial_requirements'
        add(f'{domain}/pdf/{stem}-sec1910-{code}.pdf',family,'GovInfo – OSHA 29 CFR 1910 (2025)','pdf','en',detail=subject)


def german_laws():
    picks={
        'A':r'Arbeitsstätten|Arbeitsmedizin|Arbeitsschutz|Aufzugs',
        'B':r'Bauprodukt|Betriebssicherheit|Bauarbeiten|Bergverordnung',
        'D':r'Druckgerät|Druckbehälter',
        'E':r'Eisenbahn.*(Bau|Betrieb)|Energieeinspar|Elektro',
        'G':r'Gefahrstoff|Gerätesicherheit|Gebäudeenergie|Geräusch',
        'K':r'Kessel|Korrosion|Kraftfahr',
        'L':r'Lärmschutz|Lastaufnahm',
        'M':r'Maschinen|Metall|Mess- und Eich',
        'P':r'Produktsicherheit|Persönliche Schutzausrüstung',
        'S':r'Schiff.*(Bau|Sicherheit)|Stahl|Schweißen|Spritzlack',
        'T':r'technisch|Transport',
        'V':r'Verkehr.*(Bau|Sicherheit)|Verpackung',
        'W':r'Wärme|Wasser|Werkstoff',
    }
    def index(item):
        letter,pattern=item
        url=f'https://www.gesetze-im-internet.de/Teilliste_{letter}.html'
        try:
            result=get(url)
        except requests.RequestException:
            return []
        found=[]
        for chunk in re.split(r'(?=<p><a href=)',result.text,flags=re.I):
            titles=re.findall(r'<abbr\s+title="([^"]+)"',chunk,re.I)
            if not titles or not re.search(pattern,titles[0],re.I):
                continue
            if re.search(r'Waffen|Munition|Sprengstoff|Kernkraft',titles[0],re.I):
                continue
            pdf=re.search(r'href="([^"<>]+\.pdf)"',chunk,re.I)
            if pdf:
                found.append((urljoin(url,html.unescape(pdf[1])),html.unescape(titles[0])))
        return found[:14]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(index,picks.items()):
            for url,title in result:
                add(url,'industrial_requirements','Gesetze im Internet – Niemcy','pdf','de',detail=title)


def official_documents():
    def indexed_pdfs(url, family, source, language, pattern):
        try:
            body=get(url).text
        except requests.RequestException:
            return
        for href in re.findall(pattern,body,re.I):
            add(urljoin(url,html.unescape(href)),family,source,'pdf',language,detail=url)
    for number,family in {'5006':'welding','5008':'coating','5001':'steel_requirements','5005':'materials','5019':'materials','5009':'welding'}.items():
        indexed_pdfs(f'https://standards.nasa.gov/standard/nasa/nasa-std-{number}',family,'NASA Technical Standards','en',
                     r'href="([^"<>]+\.pdf)"')
    for topic,family in [('Schweißen','welding'),('Beschichten','coating'),('Metallbau','steel_requirements'),('Korrosionsschutz','coating')]:
        url=f'https://publikationen.dguv.de/search?sSearch={quote(topic)}'
        try:
            page=get(url).text
        except requests.RequestException:
            continue
        links=list(dict.fromkeys(re.findall(r'href="(https://publikationen\.dguv\.de/regelwerk/[^"]+/\d+/[^"?#]+)"',page)))[:20]
        for link in links:
            indexed_pdfs(link,family,'DGUV – publikacje branżowe','de',r'href="(/widgets/pdf/download/article/\d+)"')
    specs={'05 05 23.16':'welding','05 05 23.13':'steel_requirements','05 12 00':'steel_requirements',
           '05 21 00':'steel_requirements','05 30 00':'steel_requirements','05 40 00':'steel_requirements',
           '05 50 00':'steel_requirements','05 51 00':'steel_requirements','05 52 00':'steel_requirements',
           '05 58 00':'steel_requirements','09 90 00':'coating','09 96 00':'coating','09 97 13.27':'coating',
           '09 97 13.17':'coating','09 97 13.26':'coating','09 97 13.00 40':'coating'}
    def probe(item):
        number,family=item
        url='https://www.wbdg.org/FFC/DOD/UFGS/'+quote('UFGS '+number+'.pdf')
        try:
            r=requests.head(url,allow_redirects=True,timeout=10)
            if r.ok and 'pdf' in r.headers.get('Content-Type','').lower():
                return url,family,number
        except requests.RequestException:
            pass
        return None
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(probe,specs.items()):
            if result:
                url,family,number=result
                add(url,family,'WBDG – UFGS','pdf','en',detail=number)


def main():
    for function in (us_technical_rules,german_laws,official_documents):
        function()
    bom_search()
    repo_files('FreeCAD/FreeCAD','src/Mod/Material/Resources/Materials',{'fcmat','csv','txt','yml','yaml'},'materials',360)
    for kind in ('xlsx','xlsm','xls','csv'):
        repo_files('LibreOffice/core',f'sc/qa/unit/data/{kind}',{kind},'spreadsheet-fixture',480)
    repo_files('apache/poi','test-data/spreadsheet',{'xlsx','xlsm','xls','csv'},'spreadsheet-fixture',700)
    repo_files('ClosedXML/ClosedXML','ClosedXML.Tests/Resource/Examples',{'xlsx','xlsm','csv'},'spreadsheet-fixture',280)
    repo_files('mozilla/pdf.js','test/pdfs',{'pdf'},'pdf-fixture',1100)
    rows.sort(key=lambda row:(row['family'],row['source'],row['url']))
    assert len(rows)>=2000, len(rows)
    assert {row['family'] for row in rows}>={'bom','materials','welding','coating','spreadsheet-fixture','pdf-fixture'}
    assert {'pdf','xlsx','csv'}<={row['format'] for row in rows}
    for i,row in enumerate(rows,1):
        row['id']=f'DOC-{i:04d}'
    manifest=ROOT/'manifest.jsonl'
    manifest.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows),encoding='utf-8')
    summary={'documents':len(rows),'by_family':dict(Counter(r['family'] for r in rows)),
             'by_format':dict(Counter(r['format'] for r in rows)),'sources':dict(Counter(r['source'] for r in rows))}
    (ROOT/'inventory.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='sources'},ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
