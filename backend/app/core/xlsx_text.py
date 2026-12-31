"""Bounded read-only extraction of stored cells in ordinary XLSX worksheets.

Preserves workbook order and sparse cell addresses. No formula evaluation,
format reconstruction, macro execution, or access to linked resources.
"""
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SHEET = _R[1:-1] + "/worksheet"
_SHARED = _R[1:-1] + "/sharedStrings"
_SHEET_PART = re.compile(r"(?:/xl/|)worksheets/([a-zA-Z0-9_.-]+\.xml)\Z")
_FORBIDDEN = re.compile(r"<!\s*(?:doctype|entity)", re.IGNORECASE)
_CELL = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})\Z")
_INTEGER = re.compile(r"[0-9]{1,7}\Z")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?\Z")
MAX_XML_BYTES = 16 * 1024 * 1024
MAX_OUTPUT_CHARS = 2 * 1024 * 1024
MAX_SHEETS = 100
MAX_CELLS = 100_000


class SpreadsheetError(ValueError):
    pass


def _rich_text(node):
    if node is None:
        return ""
    parts = []
    for child in node:
        if child.tag == _S + "t":
            parts.append(child.text or "")
        elif child.tag == _S + "r":
            text = child.find(_S + "t")
            if text is not None:
                parts.append(text.text or "")
    return "".join(parts)


def _stored_cell(cell, shared):
    kind = cell.get("t", "n")
    raw = cell.findtext(_S + "v")
    if kind == "inlineStr":
        value = _rich_text(cell.find(_S + "is"))
    elif raw is None or raw == "":
        value = None
    elif kind == "s":
        if not _INTEGER.fullmatch(raw) or int(raw) >= len(shared):
            raise SpreadsheetError("该 .xlsx 的共享文字索引无效")
        value = shared[int(raw)]
    elif kind == "n":
        if not _NUMBER.fullmatch(raw):
            raise SpreadsheetError("该 .xlsx 含无效的数值单元格")
        value = {"raw_number": raw}
    elif kind == "b" and raw in {"0", "1"}:
        value = raw == "1"
    elif kind == "e":
        value = {"error": raw}
    elif kind == "str":
        value = raw
    elif kind == "d":
        value = {"raw_date": raw}
    else:
        raise SpreadsheetError("该 .xlsx 含暂不支持的单元格类型")
    if cell.find(_S + "f") is not None:
        # Only report last saved value. Missing cache is explicitly unknown.
        return {"formula_cached": value}
    return value


def extract_spreadsheet_text(blob: bytes) -> str:
    remaining = MAX_XML_BYTES
    output = []
    output_chars = 0
    cell_count = 0
    any_data = False

    def append(line):
        nonlocal output_chars
        output_chars += len(line) + 1
        if output_chars > MAX_OUTPUT_CHARS:
            raise SpreadsheetError("该 .xlsx 提取内容超过读取上限，请拆分工作簿")
        output.append(line)

    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise SpreadsheetError("该 .xlsx 含重复文档部件")

            def xml(part):
                nonlocal remaining
                try:
                    with archive.open(part) as stream:
                        raw = stream.read(remaining + 1)
                except KeyError:
                    raise SpreadsheetError("该 .xlsx 缺少必要文档部件") from None
                if len(raw) > remaining:
                    raise SpreadsheetError("该 .xlsx 解压后的表格结构超过读取上限")
                remaining -= len(raw)
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    raise SpreadsheetError("该 .xlsx 使用暂不支持的 XML 编码") from None
                if _FORBIDDEN.search(text):
                    raise SpreadsheetError("该 .xlsx 含不支持的 XML 声明")
                try:
                    return ET.fromstring(text)
                except ET.ParseError:
                    raise SpreadsheetError("该 .xlsx 表格结构无法解析") from None

            book = xml("xl/workbook.xml")
            if book.tag != _S + "workbook":
                raise SpreadsheetError("该 .xlsx 暂不支持此工作簿格式")
            sheets = book.findall(_S + "sheets/" + _S + "sheet")
            if len(sheets) > MAX_SHEETS:
                raise SpreadsheetError(f"该 .xlsx 超过 {MAX_SHEETS} 张工作表，请分批上传")
            if not sheets:
                return ""
            relationships = xml("xl/_rels/workbook.xml.rels")
            if relationships.tag != _REL + "Relationships":
                raise SpreadsheetError("该 .xlsx 的工作表关系无法解析")
            parts = {}
            shared_part = None
            for rel in relationships.findall(_REL + "Relationship"):
                kind = rel.get("Type")
                if kind not in {_SHEET, _SHARED}:
                    continue
                ident = rel.get("Id")
                target = rel.get("Target") or ""
                if not ident or ident in parts or rel.get("TargetMode", "Internal") != "Internal":
                    raise SpreadsheetError("该 .xlsx 的工作表关系不受支持")
                if kind == _SHEET:
                    match = _SHEET_PART.fullmatch(target)
                    if not match:
                        raise SpreadsheetError("该 .xlsx 的工作表关系不受支持")
                    parts[ident] = "xl/worksheets/" + match.group(1)
                else:
                    if shared_part is not None or target not in {"sharedStrings.xml", "/xl/sharedStrings.xml"}:
                        raise SpreadsheetError("该 .xlsx 的共享文字关系不受支持")
                    shared_part = "xl/sharedStrings.xml"
                    parts[ident] = None
            shared = []
            if shared_part is not None:
                strings = xml(shared_part)
                if strings.tag != _S + "sst":
                    raise SpreadsheetError("该 .xlsx 的共享文字结构不受支持")
                shared = [_rich_text(si) for si in strings.findall(_S + "si")]
            append("〔工作簿：按单元格地址提取原始保存值；未还原样式、日期数字格式、图表或合并区域；"
                   "公式仅显示缓存值（可能过时，null 表示未保存），不重新计算。隐藏工作表不读取〕")
            seen_parts = set()
            for sheet in sheets:
                state = sheet.get("state", "visible")
                if state in {"hidden", "veryHidden"}:
                    continue
                name = sheet.get("name")
                part = parts.get(sheet.get(_R + "id"))
                if state != "visible" or not name or part is None or part in seen_parts:
                    raise SpreadsheetError("该 .xlsx 的工作表关系缺失、重复或不受支持")
                seen_parts.add(part)
                ws = xml(part)
                data = ws.find(_S + "sheetData")
                if ws.tag != _S + "worksheet" or data is None:
                    raise SpreadsheetError("该 .xlsx 的工作表结构不受支持")
                append("〔工作表 " + json.dumps(name, ensure_ascii=False) + "〕")
                seen_rows = set()
                has_data = False
                for row in data.findall(_S + "row"):
                    row_id = row.get("r") or ""
                    if (not _INTEGER.fullmatch(row_id) or not 1 <= int(row_id) <= 1048576
                            or int(row_id) in seen_rows):
                        raise SpreadsheetError("该 .xlsx 的行坐标不受支持")
                    seen_rows.add(int(row_id))
                    pieces = []
                    row_chars = 2
                    seen_cells = set()
                    for cell in row.findall(_S + "c"):
                        cell_count += 1
                        if cell_count > MAX_CELLS:
                            raise SpreadsheetError("该 .xlsx 单元格超过读取上限，请拆分工作簿")
                        address = cell.get("r") or ""
                        match = _CELL.fullmatch(address)
                        column = match.group(1) if match else ""
                        col_index = 0
                        for ch in column:
                            col_index = col_index * 26 + ord(ch) - ord("A") + 1
                        if (not match or int(match.group(2)) != int(row_id) or col_index > 16384
                                or address in seen_cells):
                            raise SpreadsheetError("该 .xlsx 的单元格坐标不受支持")
                        seen_cells.add(address)
                        value = _stored_cell(cell, shared)
                        if value is not None:
                            # Check each fragment before accumulating the row:
                            # shared strings can be referenced many times.
                            payload = json.dumps({address: value}, ensure_ascii=False,
                                                 separators=(",", ":"))[1:-1]
                            row_chars += len(payload) + 1
                            if output_chars + row_chars > MAX_OUTPUT_CHARS:
                                raise SpreadsheetError("该 .xlsx 提取内容超过读取上限，请拆分工作簿")
                            pieces.append(payload)
                    if pieces:
                        append("{" + ",".join(pieces) + "}")
                        has_data = any_data = True
                if not has_data:
                    append("〔此工作表未提取到数据〕")
            return "\n".join(output) if any_data else ""
    except SpreadsheetError:
        raise
    except (zipfile.BadZipFile, RuntimeError, ValueError, OSError, zlib.error, NotImplementedError):
        raise SpreadsheetError("该 .xlsx 无法打开，请用 Excel 或 WPS 另存后再上传") from None
