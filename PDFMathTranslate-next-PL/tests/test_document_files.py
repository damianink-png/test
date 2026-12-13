import csv
import json
from threading import Event
from zipfile import ZipFile

import pytest
from lxml import etree
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.model import TranslationSettings
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.document_formats import translate_document_text
from pdf2zh_next.document_translation import translate_document
from pdf2zh_next.high_level import _get_glossaries
from pdf2zh_next.high_level import _get_system_prompt
from pdf2zh_next.technical_requirements import is_technical_reference
from pdf2zh_next.technical_requirements import requirements

XLS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAW = "http://schemas.openxmlformats.org/drawingml/2006/main"
PPT = "http://schemas.openxmlformats.org/presentationml/2006/main"
OPC = "http://schemas.openxmlformats.org/package/2006/content-types"


def _office_file(path, parts):
    """Build the OPC parts read by the translator."""
    overrides = "".join(
        f'<Override PartName="/{part}" ContentType="{content_type}"/>'
        for part, _, content_type in parts
        if content_type
    )
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml", f'<Types xmlns="{OPC}">{overrides}</Types>'
        )
        for part, contents, _ in parts:
            archive.writestr(part, contents)


def _translated(values):
    outputs = {
        "Kehlnaht": "spoina pachwinowa",
        "Durchgangsbohrung": "otwór przelotowy",
        "Prüfbericht": "protokół badania",
        "Stückliste": "wykaz części",
        "Text": "=1+1",
    }
    return {
        text: text[: len(text) - len(text.lstrip())]
        + outputs[text.strip()]
        + text[len(text.rstrip()) :]
        for text in values
        if text.strip() in outputs
    }


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
def test_excel_preserves_formulas_styles_and_package_parts(tmp_path, suffix):
    source = tmp_path / f"Input{suffix}"
    destination = tmp_path / f"Output{suffix}"
    macro = suffix == ".xlsm"
    sheet = (
        f'<worksheet xmlns="{XLS}"><sheetData><row r="1">'
        '<c r="A1" s="1" t="s"><v>0</v></c>'
        '<c r="B1" s="2"><v>20</v></c>'
        '<c r="C1" s="2"><f>B1*2</f><v>40</v></c>'
        '<c r="D1" t="inlineStr"><is><t>Durchgangsbohrung</t></is></c>'
        '<c r="E1" t="str"><f>&quot;Kehlnaht&quot;</f><v>Kehlnaht</v></c>'
        '</row></sheetData><mergeCells><mergeCell ref="A2:D2"/></mergeCells></worksheet>'
    )
    strings = (
        f'<sst xmlns="{XLS}"><si><r><rPr><b/></rPr><t>Kehl</t></r>'
        "<r><rPr><b/></rPr><t>naht</t></r></si></sst>"
    )
    parts = [
        (
            "xl/workbook.xml",
            b"<workbook />",
            "application/vnd.ms-excel.sheet.macroEnabled.main+xml"
            if macro
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        ),
        (
            "xl/worksheets/sheet1.xml",
            sheet,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
        ),
        (
            "xl/sharedStrings.xml",
            strings,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml",
        ),
        ("xl/styles.xml", b"<styles />", None),
    ]
    if macro:
        parts.append(("xl/vbaProject.bin", b"unexecuted-vba-test-fixture", None))
    _office_file(source, parts)
    before = source.read_bytes()

    translate_document_text(source, destination, _translated)

    assert source.read_bytes() == before
    ns = {"s": XLS}
    with ZipFile(destination) as archive:
        assert archive.read("xl/styles.xml") == b"<styles />"
        if macro:
            assert archive.read("xl/vbaProject.bin") == b"unexecuted-vba-test-fixture"
        result = etree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert result.findtext(".//s:c[@r='C1']/s:f", namespaces=ns) == "B1*2"
        assert result.findtext(".//s:c[@r='B1']/s:v", namespaces=ns) == "20"
        assert result.findtext(".//s:c[@r='E1']/s:v", namespaces=ns) == "Kehlnaht"
        assert result.find(".//s:c[@r='A1']", ns).get("s") == "1"
        assert (
            result.findtext(".//s:c[@r='D1']/s:is/s:t", namespaces=ns)
            == "otwór przelotowy"
        )
        shared = etree.fromstring(archive.read("xl/sharedStrings.xml"))
        assert shared.findtext(".//s:t", namespaces=ns) == "spoina pachwinowa"
        assert len(shared.findall(".//s:b", ns)) == 2


def test_excel_uses_default_workbook_type_and_actual_relationships(tmp_path):
    source = tmp_path / "input.xlsx"
    output = tmp_path / "translated.xlsx"
    relationships = "http://schemas.openxmlformats.org/package/2006/relationships"
    relation_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with ZipFile(source, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{OPC}">'
            '<Default Extension="xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/deleted.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{relationships}"><Relationship Id="rId1" '
            f'Type="{relation_type}/officeDocument" Target="/xl/book.xml"/></Relationships>',
        )
        archive.writestr(
            "xl/_rels/book.xml.rels",
            f'<Relationships xmlns="{relationships}"><Relationship Id="rId1" '
            f'Type="{relation_type}/worksheet" Target="worksheets/actual.xml"/>'
            "</Relationships>",
        )
        archive.writestr("xl/book.xml", f'<workbook xmlns="{XLS}"/>')
        archive.writestr(
            "xl/worksheets/actual.xml",
            f'<worksheet xmlns="{XLS}"><sheetData><row r="1">'
            '<c r="A1" t="inlineStr"><is><r><rPr><b/></rPr><t>Kehlnaht</t></r>'
            '<r><rPr><i/></rPr><t>Prüfbericht</t></r></is></c>'
            '<c r="B1"><f>SUM(1,2)</f><v>3</v></c>'
            "</row></sheetData></worksheet>",
        )

    translate_document_text(source, output, _translated)

    with ZipFile(output) as archive:
        assert "xl/worksheets/deleted.xml" not in archive.namelist()
        root = etree.fromstring(archive.read("xl/worksheets/actual.xml"))
        bold, italic = root.findall(".//{*}r")
        assert bold.find("{*}rPr/{*}b") is not None
        assert bold.findtext("{*}t") == "spoina pachwinowa"
        assert italic.find("{*}rPr/{*}i") is not None
        assert italic.findtext("{*}t") == "protokół badania"
        assert root.findtext(".//{*}c[@r='B1']/{*}f") == "SUM(1,2)"


def test_word_and_powerpoint_retain_fields_and_style(tmp_path):
    docx = tmp_path / "Report.docx"
    docx_out = tmp_path / "Report.pl.docx"
    document = (
        f'<w:document xmlns:w="{WORD}"><w:body><w:p>'
        "<w:r><w:rPr><w:b/></w:rPr><w:t>Prüf</w:t></w:r>"
        "<w:r><w:rPr><w:b/></w:rPr><w:t>bericht</w:t></w:r>"
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        "<w:r><w:instrText>PAGE</w:instrText></w:r>"
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        "<w:r><w:t>Kehlnaht</w:t></w:r>"
        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:body></w:document>'
    )
    _office_file(
        docx,
        [
            (
                "word/document.xml",
                document,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
            )
        ],
    )
    translate_document_text(docx, docx_out, _translated)
    with ZipFile(docx_out) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
        ns = {"w": WORD}
        assert root.findtext(".//w:t", namespaces=ns) == "protokół badania"
        assert root.findtext(".//w:instrText", namespaces=ns) == "PAGE"
        assert root.findall(".//w:t", ns)[-1].text == "Kehlnaht"
        assert len(root.findall(".//w:b", ns)) == 2

    pptx = tmp_path / "Slides.pptx"
    pptx_out = tmp_path / "Slides.pl.pptx"
    slide = (
        f'<p:sld xmlns:p="{PPT}" xmlns:a="{DRAW}"><a:p>'
        '<a:r><a:rPr b="1"/><a:t>Stückliste</a:t></a:r>'
        '<a:fld type="slidenum"><a:t>1</a:t></a:fld></a:p></p:sld>'
    )
    _office_file(
        pptx,
        [
            (
                "ppt/presentation.xml",
                b"<presentation />",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
            ),
            (
                "ppt/slides/slide1.xml",
                slide,
                "application/vnd.openxmlformats-officedocument.presentationml.slide+xml",
            ),
        ],
    )
    translate_document_text(pptx, pptx_out, _translated)
    with ZipFile(pptx_out) as archive:
        root = etree.fromstring(archive.read("ppt/slides/slide1.xml"))
        ns = {"a": DRAW}
        assert root.findtext(".//a:r/a:t", namespaces=ns) == "wykaz części"
        assert root.find(".//a:rPr", ns).get("b") == "1"
        assert root.findtext(".//a:fld/a:t", namespaces=ns) == "1"


def test_csv_and_txt_preserve_layout_and_keep_formulas(tmp_path):
    source = tmp_path / "items.csv"
    output = tmp_path / "items.pl.csv"
    source.write_bytes('Kehlnaht;=2+2;12,5\r\n"Stückliste";Text;"a;b"\r\n'.encode())
    translate_document_text(source, output, _translated)
    with output.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.reader(stream, delimiter=";")) == [
            ["spoina pachwinowa", "=2+2", "12,5"],
            ["wykaz części", "'=1+1", "a;b"],
        ]

    source = tmp_path / "notes.txt"
    output = tmp_path / "notes.pl.txt"
    source.write_bytes("  Prüfbericht\r\n\r\nKehlnaht\n12,5".encode("utf-16"))
    translate_document_text(source, output, _translated)
    assert (
        output.read_bytes()
        == "  protokół badania\r\n\r\nspoina pachwinowa\n12,5".encode()
    )


def test_editable_files_use_the_matching_builtin_glossary(tmp_path):
    settings = SettingsModel(
        translation=TranslationSettings(lang_in="de", output=str(tmp_path)),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )
    source = tmp_path / "notes.txt"
    source.write_text("Kehlnaht\nKehlnaht\n12,5 mm\nS355JR", encoding="utf-8")
    calls = []

    class Model:
        def llm_translate(self, prompt, rate_limit_params):
            calls.append(prompt)
            assert "spoina pachwinowa" in prompt
            rows = json.loads(prompt.split("Input entries:\n", 1)[1])
            assert rows == [{"id": 0, "text": "Kehlnaht"}]
            return '{"translations":[{"id":0,"text":"spoina pachwinowa"}]}'

    result = translate_document(
        source,
        settings=settings,
        translator=Model(),
        llm=True,
        glossaries=_get_glossaries(settings),
        style_prompt=_get_system_prompt(settings),
        progress=lambda *_: None,
        cancel=Event(),
    )
    assert result.translated_path.read_text(encoding="utf-8") == (
        "spoina pachwinowa\nspoina pachwinowa\n12,5 mm\nS355JR"
    )
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("source", "language", "equivalent", "changed"),
    [
        (
            "Apply only when the surface is at least 3 °C above the dew point.",
            "en",
            "Nakładać, gdy powierzchnia jest co najmniej o 3°C cieplejsza od punktu rosy.",
            "Nakładać, gdy powierzchnia jest co najmniej o 3°C poniżej punktu rosy.",
        ),
        (
            "Die Oberfläche muss mindestens 3 °C über dem Taupunkt liegen.",
            "de",
            "Temperatura powierzchni musi być o co najmniej 3 °C powyżej punktu rosy.",
            "Temperatura powierzchni musi wynosić co najmniej 3 °C.",
        ),
        ("R≤0.8 mm", "en", "R ≤ 0,8 mm", "R ≥ 0,8 mm"),
        ("Toleranz ±0,05 mm", "de", "Tolerancja ±0.05 mm", "Tolerancja ±0,5 mm"),
        ("Thickness from 80 to 120 µm", "en", "Grubość od 80 do 120 μm", "Grubość od 80 do 120 mm"),
        ("At least 1,200 mm", "en", "Co najmniej 1 200 mm", "Co najmniej 1,2 mm"),
        ("Clearance 0.8 mm", "en", "Odstęp 0,8 mm", "Odstęp 0,8 cm"),
    ],
)
def test_technical_measurements_respect_direction_units_and_reference(
    source, language, equivalent, changed
):
    expected = requirements(source, language=language)
    assert expected
    assert requirements(equivalent) == expected
    assert requirements(changed) != expected


@pytest.mark.parametrize(
    ("source", "equivalent", "changed", "identifier"),
    [
        (
            "Apply coatings in accordance with EN ISO 12944-5.",
            "Nakładać powłoki zgodnie z EN ISO 12944‑5.",
            "Nakładać powłoki zgodnie z EN ISO 12944-4.",
            ("standard", "ENISO", "12944-5"),
        ),
        (
            "Welding per EN 1090-2:2018+A1:2024, execution class EXC2.",
            "Spawanie wg EN 1090-2:2018 + A1:2024, klasa wykonania EXC 2.",
            "Spawanie wg EN 1090-2:2018, klasa wykonania EXC 2.",
            ("standard", "EN", "1090-2:2018+A1:2024"),
        ),
        (
            "Nach DIN EN ISO 5817:2023 prüfen.",
            "Sprawdzić zgodnie z DIN EN ISO 5817:2023.",
            "Sprawdzić zgodnie z PN-EN ISO 5817:2023.",
            ("standard", "DINENISO", "5817:2023"),
        ),
        (
            "Ausführung nach PN-EN ISO/IEC 17025:2017.",
            "Wykonać zgodnie z PN‑EN ISO / IEC 17025:2017.",
            "Wykonać zgodnie z PN‑EN ISO / IEC 17025:2019.",
            ("standard", "PNENISO/IEC", "17025:2017"),
        ),
        (
            "Welding per AWS D1.1/D1.1M:2020.",
            "Spawanie wg AWS D1.1/D1.1M:2020.",
            "Spawanie wg AWS D1.1/D1.1M:2015.",
            ("standard", "AWS", "D1.1/D1.1M:2020"),
        ),
        (
            "Use ASTM A36/A36M-19 plates.",
            "Stosować blachy według ASTM A36/A36M‑19.",
            "Stosować blachy według ASTM A572/A572M‑19.",
            ("standard", "ASTM", "A36/A36M-19"),
        ),
        (
            "Werkstoff S355J2+N, Ausführungsklasse EXC3.",
            "Stal S355J2 + N, klasa wykonania EXC 3.",
            "Stal S235JR, klasa wykonania EXC 3.",
            ("steel-grade", "S355J2+N"),
        ),
        (
            "Use X5CrNi18-10 sheet.",
            "Użyć blachy X5CrNi18‑10.",
            "Użyć blachy X2CrNi18-10.",
            ("steel-grade", "X5CRNI18-10"),
        ),
        (
            "Execution class EXC3.",
            "Klasa wykonania EXC 3.",
            "Klasa wykonania EXC2.",
            ("execution-class", "EXC3"),
        ),
        (
            "Strahlen auf Sa 2½.",
            "Oczyścić strumieniowo do Sa 2,5.",
            "Oczyścić strumieniowo do Sa 2.",
            ("surface-preparation", "SA2.5"),
        ),
    ],
)
def test_technical_identifiers_survive_translation(source, equivalent, changed, identifier):
    expected = requirements(source)
    assert expected[identifier] == 1
    assert requirements(equivalent) == expected
    assert requirements(changed) != expected


def test_standalone_codes_and_measurements_are_distinguished():
    assert is_technical_reference("PN-EN ISO 12944-5:2019")
    assert is_technical_reference("Sa 2 1/2")
    assert requirements("Sa 2 1/2") == requirements("Sa 2,5")
    assert not is_technical_reference("EN ISO 5817 must be followed")
    assert not requirements("Lengths are shown in section 2.4.")
    assert requirements("DIN 933. 12 mm clearance") == {
        ("standard", "DIN", "933"): 1,
        **requirements("12 mm clearance"),
    }
    assert requirements("EN 10025-2 / S355JR") == requirements(
        "Stal S355JR według EN 10025-2."
    )


def test_editable_profile_checks_changed_codes_and_bypasses_standalone_codes(tmp_path):
    source = tmp_path / "specification.csv"
    norm = "Inspect according to EN ISO 5817:2023."
    grade = "Supply plates in S355J2+N."
    surface = "Prepare the surface to Sa 2½."
    source.write_text(f"PN-EN ISO 12944-5:2019\n{norm}\n{grade}\n{surface}\n", encoding="utf-8")
    settings = SettingsModel(
        translation=TranslationSettings(lang_in="en", lang_out="pl", output=str(tmp_path)),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )
    calls = []

    class Model:
        def llm_translate(self, prompt, rate_limit_params):
            entries = json.loads(prompt.split("Input entries:\n", 1)[1])
            calls.append([entry["text"] for entry in entries])
            if len(calls) == 1:
                outputs = [
                    "Sprawdzić wg EN ISO 5817:2014.",
                    "Dostarczyć blachy S235JR.",
                    "Przygotować powierzchnię do Sa 2,5.",
                ]
            else:
                assert "standard identifiers including parts, years and amendments" in prompt
                outputs = ["Sprawdzić wg EN ISO 5817:2023.", "Dostarczyć blachy stalowe."]
            return json.dumps({"translations": [
                {"id": entry["id"], "text": text}
                for entry, text in zip(entries, outputs, strict=True)
            ]})

    result = translate_document(
        source, settings=settings, translator=Model(), llm=True, glossaries=[],
        style_prompt=None, progress=lambda *_: None, cancel=Event(),
    )
    assert calls == [[norm, grade, surface], [norm, grade]]
    assert result.unverified_parameter_segments == 1
    with result.translated_path.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.reader(stream)) == [
            ["PN-EN ISO 12944-5:2019"],
            ["Sprawdzić wg EN ISO 5817:2023."],
            [grade],
            ["Przygotować powierzchnię do Sa 2,5."],
        ]


def test_editable_technical_profile_retries_only_suspect_fragments(tmp_path):
    settings = SettingsModel(
        translation=TranslationSettings(lang_in="en", lang_out="pl", output=str(tmp_path)),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )
    source = tmp_path / "requirements.txt"
    dew_point = "Apply only when the surface is at least 3 °C above the dew point."
    limit = "The gap shall not exceed 0.8 mm."
    normal = "Check the weld."
    source.write_text(f"{dew_point}\n{limit}\n{normal}\n", encoding="utf-8")
    calls = []

    class Model:
        def llm_translate(self, prompt, rate_limit_params):
            entries = json.loads(prompt.split("Input entries:\n", 1)[1])
            texts = [entry["text"] for entry in entries]
            calls.append(texts)
            if len(calls) == 1:
                output = ["Nakładać przy temperaturze co najmniej 3 °C.",
                          "Szczelina musi wynosić co najmniej 0,8 mm.", "Sprawdzić spoinę."]
            else:
                assert "correction pass" in prompt
                output = ["Powierzchnia musi być co najmniej o 3 °C powyżej punktu rosy.",
                          "Szczelina musi wynosić co najmniej 0,8 mm."]
            return json.dumps({"translations": [
                {"id": entry["id"], "text": text}
                for entry, text in zip(entries, output, strict=True)
            ]})

    result = translate_document(
        source, settings=settings, translator=Model(), llm=True, glossaries=[],
        style_prompt=_get_system_prompt(settings), progress=lambda *_: None, cancel=Event(),
    )
    assert calls == [[dew_point, limit, normal], [dew_point, limit]]
    assert result.unverified_parameter_segments == 1
    assert result.parameter_review_path is None
    assert result.translated_path.read_text(encoding="utf-8").splitlines() == [
        "Powierzchnia musi być co najmniej o 3 °C powyżej punktu rosy.",
        limit,
        "Sprawdzić spoinę.",
    ]


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
def test_excel_report_lists_affected_shared_and_inline_cells(tmp_path, suffix):
    source = tmp_path / f"Input{suffix}"
    relation_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    relation_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    limit = "The gap shall not exceed 0.8 mm."
    translated_title = "Sprawdzić spoinę."
    sheet = (
        f'<worksheet xmlns="{XLS}"><sheetData><row r="7">'
        '<c r="Z7" t="s"><v>0</v></c>'
        f'<c t="inlineStr"><is><t xml:space="preserve"> {limit} </t></is></c>'
        f'<c r="AB7" t="str"><f>A1</f><v>{limit}</v></c>'
        '<c r="AC7" t="inlineStr"><is><t>Check the weld.</t></is></c>'
        '</row></sheetData></worksheet>'
    )
    second_sheet = (
        f'<worksheet xmlns="{XLS}"><sheetData><row r="12">'
        '<c r="B12" t="s"><v>0</v></c></row></sheetData></worksheet>'
    )
    _office_file(source, [
        (
            "xl/workbook.xml",
            f'<workbook xmlns="{XLS}" xmlns:r="{relation_type}"><sheets>'
            '<sheet name="Pomiary spoin" sheetId="1" r:id="rId1"/>'
            '<sheet name="Quality &amp; Tests\' log" sheetId="2" r:id="rId2"/>'
            '</sheets></workbook>',
            f"{mime}.sheet.main+xml"
            if suffix == ".xlsx"
            else "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{relation_ns}">'
            f'<Relationship Id="rId1" Type="{relation_type}/worksheet" Target="worksheets/actual.xml"/>'
            f'<Relationship Id="rId2" Type="{relation_type}/worksheet" Target="/xl/worksheets/extra.xml"/>'
            f'<Relationship Id="rId3" Type="{relation_type}/sharedStrings" Target="strings.xml"/>'
            '</Relationships>',
            None,
        ),
        ("xl/worksheets/actual.xml", sheet, f"{mime}.worksheet+xml"),
        ("xl/worksheets/extra.xml", second_sheet, f"{mime}.worksheet+xml"),
        ("xl/strings.xml", f'<sst xmlns="{XLS}"><si><t>{limit}</t></si></sst>',
         f"{mime}.sharedStrings+xml"),
    ])
    settings = SettingsModel(
        translation=TranslationSettings(lang_in="en", lang_out="pl", output=str(tmp_path)),
        translate_engine_settings=OpenAISettings(openai_api_key="test-key"),
    )

    class Model:
        def llm_translate(self, prompt, rate_limit_params):
            entries = json.loads(prompt.split("Input entries:\n", 1)[1])
            return json.dumps({"translations": [
                {"id": entry["id"], "text": "Szczelina wynosi co najmniej 0,8 mm."
                 if entry["text"] == limit else translated_title}
                for entry in entries
            ]})

    result = translate_document(
        source, settings=settings, translator=Model(), llm=True, glossaries=[],
        style_prompt=None, progress=lambda *_: None, cancel=Event(),
    )
    assert result.unverified_parameter_segments == 1
    assert result.parameter_review_path.read_text(encoding="utf-8-sig").splitlines() == [
        "'Pomiary spoin'!Z7",
        "'Pomiary spoin'!AA7",
        "'Quality & Tests'' log'!B12",
    ]
    with ZipFile(source) as incoming, ZipFile(result.translated_path) as archive:
        root = etree.fromstring(archive.read("xl/worksheets/actual.xml"))
        assert root.findtext(".//{*}c[@r='AC7']/{*}is/{*}t") == translated_title
        assert root.findtext(".//{*}c[@r='AB7']/{*}f") == "A1"
        implicit_cell = next(cell for cell in root.iter(f"{{{XLS}}}c") if cell.get("r") is None)
        assert implicit_cell.findtext("{*}is/{*}t") == f" {limit} "
        assert archive.read("xl/strings.xml") == incoming.read("xl/strings.xml")
