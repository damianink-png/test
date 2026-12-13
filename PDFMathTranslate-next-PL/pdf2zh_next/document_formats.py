"""Read and replace text in supported editable documents without converting them."""

import codecs
import csv
import io
import posixpath
import re
import shutil
from collections.abc import Callable
from collections.abc import Iterable
from copy import copy
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

import chardet
from lxml import etree

PDF_EXTENSION = ".pdf"
EDITABLE_EXTENSIONS = (".xlsx", ".xlsm", ".docx", ".pptx", ".csv", ".txt")
SUPPORTED_EXTENSIONS = (PDF_EXTENSION, *EDITABLE_EXTENSIONS)

_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_DRAWINGML_PARAGRAPHS = (
    "{http://schemas.openxmlformats.org/drawingml/2006/main}p",
    "{http://purl.oclc.org/ooxml/drawingml/main}p",
)
_EXCEL_WORKBOOK_ROOTS = (
    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}workbook",
    "{http://purl.oclc.org/ooxml/spreadsheetml/main}workbook",
)
_OFFICE_PARTS = {
    ".xlsx": ("spreadsheetml.worksheet+xml", "spreadsheetml.sharedStrings+xml"),
    ".xlsm": ("spreadsheetml.worksheet+xml", "spreadsheetml.sharedStrings+xml"),
    ".docx": (
        "wordprocessingml.document.main+xml",
        "wordprocessingml.header+xml",
        "wordprocessingml.footer+xml",
        "wordprocessingml.footnotes+xml",
        "wordprocessingml.endnotes+xml",
    ),
    ".pptx": ("presentationml.slide+xml", "presentationml.notesSlide+xml"),
}
_OFFICE_MAIN = {
    ".xlsx": "spreadsheetml.sheet.main+xml",
    ".xlsm": "ms-excel.sheet.macroEnabled.main+xml",
    ".docx": "wordprocessingml.document.main+xml",
    ".pptx": "presentationml.presentation.main+xml",
}
_EXCEL_PARTS = dict(zip(("worksheet", "sharedStrings"), _OFFICE_PARTS[".xlsx"]))
_EXCEL_RELATION_IDS = (
    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id",
    "{http://purl.oclc.org/ooxml/officeDocument/relationships}id",
)
_EXCEL_CELL_REFERENCE = re.compile(r"([A-Z]{1,3})[1-9][0-9]{0,6}")
_EXCEL_ROW_NUMBER = re.compile(r"[1-9][0-9]{0,6}")

TranslateTexts = Callable[[Iterable[str]], dict[str, str]]


@dataclass
class TextGroup:
    nodes: list[etree._Element]

    @property
    def text(self) -> str:
        return "".join(node.text or "" for node in self.nodes)

    def replace(self, translation: str) -> None:
        # These runs share the same style. Keep their formatting and XML structure.
        first, *rest = self.nodes
        first.text = translation
        if translation != translation.strip():
            first.set(_XML_SPACE, "preserve")
        for node in rest:
            node.text = None


def _xml(data: bytes) -> etree._Element:
    root = etree.fromstring(
        data,
        parser=etree.XMLParser(resolve_entities=False, no_network=True),
    )
    if root.getroottree().docinfo.doctype:
        raise ValueError("DOCTYPE is not supported in Office documents")
    return root


def _same_style_runs(items, ns: str, *, run_property="rPr"):
    previous_style = None
    current = []
    for node in items:
        texts = (
            node.findall(f"{ns}t") if node is not None and node.tag == f"{ns}r" else []
        )
        if not texts:
            if current:
                yield TextGroup(current)
                current = []
            continue

        style = node.find(f"{ns}{run_property}")
        style_key = etree.tostring(style, with_tail=False) if style is not None else b""
        if current and style_key != previous_style:
            yield TextGroup(current)
            current = []
        current.extend(texts)
        previous_style = style_key
    if current:
        yield TextGroup(current)


def _excel_strings(root):
    ns = f"{{{etree.QName(root).namespace}}}"
    if root.tag == f"{ns}sst":
        for string in root.iterchildren(f"{ns}si"):
            yield from _excel_text_groups(string)
    elif root.tag == f"{ns}worksheet":
        for cell in root.iter(f"{ns}c"):
            if cell.get("t") in ("str", "inlineStr"):
                yield from _excel_cell_groups(cell, ())


def _excel_text_groups(string):
    ns = f"{{{etree.QName(string).namespace}}}"
    if string.find(f"{ns}rPh") is not None:
        return
    direct = string.find(f"{ns}t")
    if direct is not None:
        yield TextGroup([direct])
    else:
        yield from _same_style_runs(string, ns)


def _excel_cell_groups(cell, shared_strings):
    ns = f"{{{etree.QName(cell).namespace}}}"
    if cell.find(f"{ns}f") is not None:
        return
    kind = cell.get("t")
    if kind == "s":
        index = cell.findtext(f"{ns}v", "")
        if index.isascii() and index.isdecimal() and len(index) <= 10:
            if (index := int(index)) < len(shared_strings):
                yield from _excel_text_groups(shared_strings[index])
    elif kind == "inlineStr":
        string = cell.find(f"{ns}is")
        if string is not None:
            yield from _excel_text_groups(string)
    elif kind == "str":
        value = cell.find(f"{ns}v")
        if value is not None:
            yield TextGroup([value])


def _word_paragraphs(root):
    ns = f"{{{etree.QName(root).namespace}}}"
    field_depth = 0

    def plain_runs(nodes):
        nonlocal field_depth
        for node in nodes:
            if node.tag == f"{ns}r":
                field_char = node.find(f"{ns}fldChar")
                if field_char is not None:
                    field_type = field_char.get(f"{ns}fldCharType")
                    if field_type == "begin":
                        field_depth += 1
                    elif field_type == "end":
                        field_depth = max(0, field_depth - 1)
                # Process mixed runs in place so text never moves across a break or tab.
                text_children = [child for child in node if child.tag != f"{ns}rPr"]
                if (
                    not field_depth
                    and text_children
                    and all(child.tag == f"{ns}t" for child in text_children)
                ):
                    yield node
                else:
                    yield None
                    if not field_depth and field_char is None:
                        for child in text_children:
                            if child.tag == f"{ns}t":
                                yield TextGroup([child])
            elif node.tag in (
                f"{ns}hyperlink",
                f"{ns}ins",
                f"{ns}smartTag",
                f"{ns}sdtContent",
            ):
                yield None
                yield from plain_runs(node)
                yield None
            else:
                yield None

    for paragraph in root.iter(f"{ns}p"):
        runs = []
        for item in plain_runs(paragraph):
            if isinstance(item, TextGroup):
                yield from _same_style_runs(runs, ns)
                runs = []
                yield item
            else:
                runs.append(item)
        yield from _same_style_runs(runs, ns)


def _slide_paragraphs(root):
    for paragraph in root.iter(*_DRAWINGML_PARAGRAPHS):
        yield from _same_style_runs(
            paragraph, f"{{{etree.QName(paragraph).namespace}}}"
        )


def _package_content_types(archive):
    try:
        root = _xml(archive.read("[Content_Types].xml"))
    except KeyError as error:
        raise ValueError("Missing Office package content types") from error
    overrides = {}
    defaults = {}
    for entry in root:
        if not isinstance(entry.tag, str):
            continue
        kind = etree.QName(entry).localname
        mime_type = entry.get("ContentType", "")
        if kind == "Override":
            overrides[unquote(entry.get("PartName", "")).lstrip("/")] = mime_type
        elif kind == "Default":
            defaults[entry.get("Extension", "").lower()] = mime_type
    return overrides, defaults


def _package_relationships(archive, part=""):
    directory, filename = posixpath.split(part)
    relationships = posixpath.join(directory, "_rels", f"{filename}.rels")
    if relationships not in archive.namelist():
        return {}
    links = {}
    for entry in _xml(archive.read(relationships)):
        if not isinstance(entry.tag, str) or entry.get("TargetMode") == "External":
            continue
        target = unquote(entry.get("Target", ""))
        if not target:
            continue
        path = posixpath.normpath(posixpath.join(directory, target)).lstrip("/")
        links[entry.get("Id")] = (entry.get("Type", "").rsplit("/", 1)[-1], path)
    return links


def _excel_workbook(archive, extension, overrides, defaults):
    files = set(archive.namelist())
    workbook = next(
        (part for kind, part in _package_relationships(archive).values()
         if kind == "officeDocument"),
        None,
    )
    if workbook is None:
        workbook = next(
            (part for part, kind in overrides.items()
             if part in files and kind.endswith(_OFFICE_MAIN[extension])),
            None,
        )
    if workbook is None or workbook not in files:
        raise ValueError(f"Missing workbook part for {extension}")
    kind = overrides.get(workbook)
    if kind is None:
        suffix = posixpath.splitext(workbook)[1][1:].lower()
        kind = defaults.get(suffix, "")
        if _xml(archive.read(workbook)).tag not in _EXCEL_WORKBOOK_ROOTS:
            raise ValueError(f"File contents do not match {extension}")
    if extension == ".xlsx" and kind.endswith(_OFFICE_MAIN[".xlsm"]):
        raise ValueError("Macro-enabled workbook must use the .xlsm extension")
    if not kind.endswith(_OFFICE_MAIN[extension]):
        raise ValueError(f"File contents do not match {extension}")
    return workbook, _package_relationships(archive, workbook)


def _excel_archive_parts(archive, extension, overrides, defaults):
    _, relationships = _excel_workbook(archive, extension, overrides, defaults)
    names = set(archive.namelist())
    parts = {
        part: kind for part, kind in overrides.items()
        if part in names and kind.endswith(_OFFICE_PARTS[extension])
    }
    for kind, part in relationships.values():
        if kind in _EXCEL_PARTS:
            if part not in names:
                raise ValueError(f"Missing referenced workbook part: {part}")
            parts[part] = _EXCEL_PARTS[kind]
    return parts


def _column_name(index: int) -> str:
    letters = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def excel_review_cells(source: Path, texts: set[str]) -> list[str]:
    """Find every cell containing an affected text group in the original workbook."""
    with ZipFile(source) as archive:
        overrides, defaults = _package_content_types(archive)
        workbook, links = _excel_workbook(
            archive, source.suffix.lower(), overrides, defaults
        )
        workbook_root = _xml(archive.read(workbook))
        shared_strings = []
        for kind, part in links.values():
            if kind == "sharedStrings":
                shared_strings = _xml(archive.read(part)).findall("{*}si")
                break
        else:
            # Some workbooks list the shared-string part only in the content types.
            parts = set(archive.namelist())
            for part, mime in overrides.items():
                if part in parts and mime.endswith(_EXCEL_PARTS["sharedStrings"]):
                    shared_strings = _xml(archive.read(part)).findall("{*}si")
                    break

        addresses = []
        for sheet in workbook_root.findall("{*}sheets/{*}sheet"):
            relation_id = sheet.get(_EXCEL_RELATION_IDS[0]) or sheet.get(_EXCEL_RELATION_IDS[1])
            kind, part = links.get(relation_id, ("", ""))
            if kind != "worksheet":
                continue
            name = sheet.get("name", "").replace("'", "''")
            root = _xml(archive.read(part))
            row_index = 0
            for row in root.findall("{*}sheetData/{*}row"):
                row_number = row.get("r", "")
                row_index = (
                    int(row_number) if _EXCEL_ROW_NUMBER.fullmatch(row_number) else row_index + 1
                )
                column_index = 0
                for cell in row.iterchildren("{*}c"):
                    reference = cell.get("r", "")
                    match = _EXCEL_CELL_REFERENCE.fullmatch(reference)
                    if match:
                        column_index = 0
                        for letter in match[1]:
                            column_index = column_index * 26 + ord(letter) - ord("A") + 1
                    else:
                        column_index += 1
                        reference = f"{_column_name(column_index)}{row_index}"
                    if any(
                        group.text in texts
                        for group in _excel_cell_groups(cell, shared_strings)
                    ):
                        addresses.append(f"'{name}'!{reference}")
        return addresses


def _translate_archive(
    source: Path, destination: Path, translate: TranslateTexts
) -> None:
    extension = source.suffix.lower()
    with ZipFile(source) as incoming:
        if any(name.startswith("_xmlsignatures/") for name in incoming.namelist()):
            raise ValueError("Digitally signed Office documents need an unsigned copy")
        overrides, defaults = _package_content_types(incoming)
        if extension in (".xlsx", ".xlsm"):
            parts = _excel_archive_parts(incoming, extension, overrides, defaults)
        else:
            if not any(
                value.endswith(_OFFICE_MAIN[extension]) for value in overrides.values()
            ):
                raise ValueError(f"File contents do not match {extension}")
            parts = overrides

        groups_by_part = {}
        roots = {}
        for part, kind in parts.items():
            if not kind.endswith(_OFFICE_PARTS[extension]):
                continue
            root = _xml(incoming.read(part))
            if extension in (".xlsx", ".xlsm"):
                groups = list(_excel_strings(root))
            elif extension == ".docx":
                groups = list(_word_paragraphs(root))
            else:
                groups = list(_slide_paragraphs(root))
            if groups:
                roots[part] = root
                groups_by_part[part] = groups

        translations = translate(
            group.text for groups in groups_by_part.values() for group in groups
        )
        modified = {}
        for part, groups in groups_by_part.items():
            changed = False
            for group in groups:
                current = group.text
                translated = translations.get(current, current)
                if current != translated:
                    group.replace(translated)
                    changed = True
            if changed:
                modified[part] = etree.tostring(
                    roots[part].getroottree(), encoding="UTF-8", xml_declaration=True
                )

        # Copy intact parts verbatim, including formulas, drawings, styles and VBA.
        with ZipFile(destination, "w") as outgoing:
            outgoing.comment = incoming.comment
            for info in incoming.infolist():
                output_info = copy(info)
                if info.filename in modified:
                    outgoing.writestr(output_info, modified[info.filename])
                else:
                    with (
                        incoming.open(info) as member,
                        outgoing.open(
                            output_info, "w", force_zip64=info.file_size >= 2**31
                        ) as output,
                    ):
                        shutil.copyfileobj(member, output)


def _read_text(source: Path) -> str:
    content = source.read_bytes()
    if content.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return content.decode("utf-32")
    if content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return content.decode("utf-16")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        encoding = chardet.detect(content)["encoding"]
        if not encoding:
            raise ValueError("Use UTF-8 for this text file") from None
        return content.decode(encoding)


def _formula_like(text: str) -> bool:
    return text.lstrip().startswith(("=", "+", "-", "@"))


def _translate_csv(source: Path, destination: Path, translate: TranslateTexts) -> None:
    text = _read_text(source)
    eol = re.search(r"\r\n|\n|\r", text)
    try:
        dialect = csv.Sniffer().sniff(text[:16384], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(
        csv.reader(io.StringIO(text, newline=""), dialect, skipinitialspace=False)
    )
    translations = translate(
        cell for row in rows for cell in row if not _formula_like(cell)
    )
    # UTF-8 BOM lets Excel recognize Polish accents in the downloadable CSV.
    with destination.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(
            output, dialect, lineterminator=eol.group() if eol else "\n"
        )
        for row in rows:
            translated_row = []
            for cell in row:
                translated = translations.get(cell, cell)
                if translated != cell and _formula_like(translated):
                    translated = "'" + translated
                translated_row.append(translated)
            writer.writerow(translated_row)


def _translate_txt(source: Path, destination: Path, translate: TranslateTexts) -> None:
    parts = re.split(r"(\r\n|\n|\r)", _read_text(source))
    translations = translate(parts[::2])
    destination.write_bytes(
        "".join(translations.get(item, item) for item in parts).encode("utf-8")
    )


def translate_document_text(
    source: Path, destination: Path, translate: TranslateTexts
) -> None:
    """Rewrite supported text runs into a new document using a batch callback."""
    extension = source.suffix.lower()
    if extension in _OFFICE_PARTS:
        _translate_archive(source, destination, translate)
    elif extension == ".csv":
        _translate_csv(source, destination, translate)
    elif extension == ".txt":
        _translate_txt(source, destination, translate)
    else:
        raise ValueError(f"Unsupported editable document format: {extension}")
