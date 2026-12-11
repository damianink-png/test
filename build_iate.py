import csv, json, pathlib, re, zipfile, urllib.request, collections
import duckdb
ROOT=pathlib.Path("IATE")
ROOT.mkdir(exist_ok=True)
URL="https://huggingface.co/datasets/alvations/iate-2016/resolve/619d495/data/monolingual/train.parquet"
p=pathlib.Path("iate.parquet")
if not p.exists():
    urllib.request.urlretrieve(URL,p)
con=duckdb.connect()
con.execute("SET memory_limit='3GB'")
con.execute("CREATE TABLE terms AS SELECT term_id, lang, trim(term) AS term, reliability FROM read_parquet(?) WHERE lang IN ('en','de','pl') AND term_type='fullForm' AND reliability>=3 AND length(trim(term)) BETWEEN 2 AND 140",[str(p)])
con.execute("""CREATE TABLE pl AS SELECT term_id, term FROM (SELECT *, row_number() OVER(PARTITION BY term_id ORDER BY reliability DESC, length(term),term) AS rn FROM terms WHERE lang='pl') WHERE rn=1""")
tech=re.compile(r"spaw|zgrzew|lutow|skraw|frez|tocze|tokar|wierc|wiert|szlif|obróbk|obrabiark|gwint|śrub|nakrę|łożysk|przekładn|wałek|wału|sprzęg|dźwign|siłown|hydraul|pneumat|stalow|stali|metalurg|żeliw|alumin|spoin|chropow|toleranc|wymiar|naddat|płaszczyzn|płaskoś|równoległoś|prostopadłoś|osiowoś|czujnik|pomiar|odkształc|napręż|wytrzymałoś|plastycznoś|twardoś|hartow|wyżarz|koroz|powłok|smar|uszczeln|maszyn|konstrukc|mechanicz|elektry|elektron|przemysł|napęd|silnik|zawor|zawór|przewód|bezpiecznik|transformator|ciśnieni|przepływ|gęstoś|lepkoś|temperatur|przewodnoś|obciąż|moment obrot|prędkoś|odlew|odlewn|kuź|blach|kształtown|dźwig|suwnic|żuraw|podnoś|uchwyt|zacisk|wrzecion|narzędzi|ostrze|płytk|materiał|rysunek techn|dokumentacj|norma|normy|specyfikacj|kontrol[aię] jakości|ultradźwięk|radiograf|defekt|pęknię|karb|zmęczeni|sztywnoś|sprężyst|termicz|ciepln|izolacj|rezyst|opornoś|napięci|prąd|sterowan|automatyk|produkc|montaż|demontaż|montow|instalacj|konserwac|eksploatac|przetworn|zasilan|zasilacz|wiertark|szlifier|frezark|tokark|cięci|gięci|walcow|walcark|wykraw|tłocze|tłoczn|matryc|stempel|podkładk|nitow|łącznik|połączeni|przekrój|przekroju|średnic|promień|promieni|długoś|szerokoś|gruboś|wysokoś|geometr|kalibr|wzorcow|metrolog|suwmiar|mikrometr|manometr|termometr|wentylator|sprężark|pompa|pompy|przenośnik|taśmociąg|łańcuch|przegub|podpor|fundament|wspornik|belka|dźwigar|kratownic|zbrojen|beton|ścinan|ściskan|rozciągan|skręcan|wybocze|ugięci|drgan|wibrac|rezonans|hałas|filtr|wymiennik|chłodziw|chłodzen|ogrzewan|nagrzew|węglik|azotow|nawęgl|utlenian|galwan|cynkow|anodow|trawieni|piaskow|śrutow|polerow|malowan|lakier|kompozyt|polimer|tworzyw|spiek|ceramik",re.I)
stats={}
for lang in ('en','de'):
    # Exclude source terms aligned to more than one selected Polish target.
    rows=con.execute("""SELECT min(s.term) AS source, min(p.term) AS target FROM terms s JOIN pl p USING(term_id) WHERE s.lang=? GROUP BY lower(s.term) HAVING count(DISTINCT lower(p.term))=1 ORDER BY lower(min(s.term))""",[lang]).fetchall()
    rows=[(s,t,'pl') for s,t in rows if s.casefold()!=t.casefold() and not re.search(r'[\r\n\x00]',s+t)]
    subset=[r for r in rows if tech.search(r[1])]
    for label,data in [('IATE_XL',rows),('IATE_TECH',subset)]:
        path=ROOT/f'{label}_{lang.upper()}_PL.csv'
        with path.open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f);w.writerow(['source','target','tgt_lng']);w.writerows(data)
        with path.open(encoding='utf-8',newline='') as f:
            rd=csv.DictReader(f);assert rd.fieldnames==['source','target','tgt_lng'];assert sum(1 for _ in rd)==len(data)
        stats[path.name]=len(data)
    assert len(rows)>10000
(ROOT/'STATYSTYKI.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
(ROOT/'README.txt').write_text('''IATE: European Union, 1995–2016. Source: IATE — Inter-Active Terminology for Europe (https://iate.europa.eu/).
Snapshot 2016-04-25; mirror https://huggingface.co/datasets/alvations/iate-2016 .
Reuse under EC Decision 2011/833/EU. Changes: selection of languages, reliability >=3, full forms, one preferred PL target per concept, ambiguous-source removal, keyword filtering, CSV conversion.
IATE_TECH is a heuristic technical subset of IATE_XL, not a manually reviewed dictionary. IATE_XL includes nontechnical terminology. Do not load both versions of the same language together. No guarantee of accuracy.
In PDFMathTranslate-next: Advanced Options > Glossary File; select the appropriate CSV.
''',encoding='utf-8')
print(json.dumps(stats,indent=2))
with zipfile.ZipFile('PDFMathTranslate_IATE_XL.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in ROOT.iterdir():z.write(f,f.name)
with zipfile.ZipFile('PDFMathTranslate_IATE_XL.zip') as z:assert z.testzip() is None
