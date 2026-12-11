import csv, json, pathlib, shutil, unicodedata, zipfile
from collections import Counter
ROOT=pathlib.Path("GLOSSARY_V3")
ROOT.mkdir(exist_ok=True)
def load(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        rd=csv.DictReader(f)
        assert rd.fieldnames==["source","target","tgt_lng"], (p,rd.fieldnames)
        return list(rd)
def key(s):return unicodedata.normalize("NFC",s).strip().casefold()
stats={}
for lang in ("EN","DE"):
    # Prefer authored specialized terms, then IATE, then CPV, then Wiktionary.
    inputs=[f"CSV_V3/SPECIALIST_{lang}_PL.csv",f"IATE/IATE_TECH_{lang}_PL.csv",f"CSV_V3/CPV_TECH_{lang}_PL.csv",f"CSV/TECH_XL_{lang}_PL.csv"]
    result={}; contributions={}; conflicts=0
    for p in inputs:
        n=0
        for row in load(p):
            k=key(row["source"])
            if not k or not row["target"].strip() or row["tgt_lng"]!="pl": continue
            if k in result:
                conflicts+=key(result[k]["target"])!=key(row["target"])
                continue
            result[k]=row;n+=1
        contributions[p]=n
    path=ROOT/f"TECH_MASTER_{lang}_PL.csv"
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["source","target","tgt_lng"]);w.writeheader();w.writerows(sorted(result.values(),key=lambda r:key(r["source"])))
    assert len(load(path))==len(result)
    stats[lang]={"rows":len(result),"multiword":sum(" " in r["source"] for r in result.values()),"contributions":contributions,"conflicting_later_entries_ignored":conflicts}
    shutil.copy(f"CSV_V3/SPECIALIST_{lang}_PL.csv",ROOT)
    shutil.copy(f"CSV_V3/CPV_XL_{lang}_PL.csv",ROOT)
    shutil.copy(f"IATE/IATE_XL_{lang}_PL.csv",ROOT)
    shutil.copy(f"CSV/XL_{lang}_PL.csv",ROOT)
shutil.copytree("CSV_V3/DZIEDZINY",ROOT/"DZIEDZINY",dirs_exist_ok=True)
for path,name in [("README.md","LICENSE_WIKTIONARY.md"),("IATE/README.txt","SOURCE_IATE.txt"),("CSV_V3/README.md","SOURCE_CPV_SPECIALIST.md")]:
    shutil.copyfile(path,ROOT/name)
(ROOT/"README.txt").write_text("PDFMathTranslate-next: Advanced Options > Glossary File. Start with TECH_MASTER_EN_PL.csv or TECH_MASTER_DE_PL.csv according to source language. Other CSVs are optional overlapping alternatives, not all to be loaded together. Sources and licensing in included source notes. Original specialist translations are AI-authored, not certified or manually validated. CPV and IATE technical filters are heuristic. v0.2 local dictionary not included. Verify technical requirements against originals. No Windows translation test.",encoding="utf-8")
(ROOT/"STATYSTYKI.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf-8")
with zipfile.ZipFile("PDFMathTranslate_TECH_V3.zip","w",zipfile.ZIP_DEFLATED) as z:
    for p in sorted(ROOT.rglob("*")):
        if p.is_file():z.write(p,p.relative_to(ROOT))
with zipfile.ZipFile("PDFMathTranslate_TECH_V3.zip") as z:assert z.testzip() is None
print(json.dumps(stats,ensure_ascii=False,indent=2))
