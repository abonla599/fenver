"""Synthetic workbook extraction: explicit sheet and cell coordinates."""
import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from app.core import uploads

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def workbook(sheets, *, order=None, shared=None, external=False, hidden=None):
    order = order if order is not None else list(range(1, len(sheets) + 1))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        ids = "".join(f'<sheet name="Plan{i}" sheetId="{i}" r:id="rId{i}"'
                      + (' state="hidden"' if i == hidden else '') + '/>' for i in order)
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets>{ids}</sheets></workbook>')
        rels = "".join(
            f'<Relationship Id="rId{i}" Type="{R}/worksheet" Target="/xl/worksheets/sheet{i}.xml"'
            + (' TargetMode="External"' if external else '') + '/>'
            for i in range(1, len(sheets) + 1))
        if shared is not None:
            rels += f'<Relationship Id="strings" Type="{R}/sharedStrings" Target="sharedStrings.xml"/>'
            z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{S}">{shared}</sst>')
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{REL}">{rels}</Relationships>')
        for i, rows in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", f'<worksheet xmlns="{S}"><sheetData>{rows}</sheetData></worksheet>')
    return data.getvalue()


def test_sparse_sheets_upload_preview_and_prompt(tmp_path, monkeypatch):
    first = '<row r="2"><c r="B2" t="s"><v>0</v></c><c r="D2"><v>12.50</v></c></row>'
    second = '<row r="1"><c r="A1" t="inlineStr"><is><t>第二页</t></is></c></row>'
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    item = local.save("计划.xlsx", workbook([first, second], order=[2, 1], shared="<si><r><t>分</t></r><r><t>类</t></r></si>"), owner="fixture")
    text = local.read_text(item["id"], owner="fixture")
    assert text.index('Plan2') < text.index('Plan1')
    rows = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    assert rows == [{"A1": "第二页"}, {"B2": "分类", "D2": {"raw_number": "12.50"}}]
    assert item["kind"] == "text" and item["preview"] == text
    monkeypatch.setattr(uploads, "store", local)
    assert text in uploads.build_user_content("总结这个表", [item["id"]], False, "fixture")


def test_formula_never_calculated_and_error_boolean_are_explicit(tmp_path):
    rows = '<row r="1"><c r="A1"><f>1+2</f><v>3</v></c><c r="B1"><f>2+2</f></c><c r="C1" t="b"><v>1</v></c><c r="D1" t="e"><v>#N/A</v></c></row>'
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    item = local.save("计算.xlsx", workbook([rows]), owner="fixture")
    data = next(json.loads(line) for line in local.read_text(item["id"], owner="fixture").splitlines() if line.startswith("{"))
    assert data == {"A1":{"formula_cached":{"raw_number":"3"}}, "B1":{"formula_cached":None}, "C1":True,"D1":{"error":"#N/A"}}


def test_empty_and_invalid_workbook_rejected(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(uploads.UploadError, match="未提取到文字"):
        local.save("空白.xlsx", workbook([""]), owner="fixture")
    with pytest.raises(uploads.UploadError, match="无法打开"):
        local.save("错误.xlsx", b"not a workbook", owner="fixture")


def test_external_sheet_not_followed_and_invalid_shared_index(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(uploads.UploadError, match="工作表关系"):
        local.save("外部.xlsx", workbook([""], external=True), owner="fixture")
    rows = '<row r="1"><c r="A1" t="s"><v>7</v></c></row>'
    with pytest.raises(uploads.UploadError, match="共享文字索引"):
        local.save("错误索引.xlsx", workbook([rows], shared="<si><t>one</t></si>"), owner="fixture")


def test_picker_and_extractors_include_xlsx():
    html = (Path(__file__).resolve().parents[1] / "app/web/static/index.html").read_text(encoding="utf-8")
    tag = re.search(r'<input[^>]*id="fileInput"[^>]*>', html).group()
    assert ".xlsx" in re.search(r'accept="([^"]+)"', tag).group(1).split(",")
    assert ".xlsx" in uploads.DOC_EXTS
    assert set(uploads.DOC_MIMES) == set(uploads.DOC_EXTRACTORS) == uploads.DOC_EXTS


def test_bounded_shared_expansion_and_sheet_count(tmp_path, monkeypatch):
    from app.core import xlsx_text
    row = '<row r="1">' + "".join(f'<c r="{c}1" t="s"><v>0</v></c>' for c in "ABCDEFGH") + '</row>'
    blob = workbook([row], shared="<si><t>" + ("x" * 100) + "</t></si>")
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with monkeypatch.context() as scope:
        scope.setattr(xlsx_text, "MAX_OUTPUT_CHARS", 500)
        with pytest.raises(uploads.UploadError, match="提取内容超过读取上限"):
            local.save("重复文字.xlsx", blob, owner="fixture")
    with monkeypatch.context() as scope:
        scope.setattr(xlsx_text, "MAX_XML_BYTES", 30)
        with pytest.raises(uploads.UploadError, match="读取上限"):
            local.save("结构太大.xlsx", blob, owner="fixture")
    with monkeypatch.context() as scope:
        scope.setattr(xlsx_text, "MAX_SHEETS", 1)
        with pytest.raises(uploads.UploadError, match="超过 1 张"):
            local.save("多页.xlsx", workbook([row, row]), owner="fixture")
    assert not list((tmp_path / "uploads").glob("*.txt"))


def test_duplicate_or_inconsistent_address_rejected(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    for rows in ('<row r="1"><c r="A2"><v>1</v></c></row>',
                 '<row r="1"><c r="A1"><v>1</v></c><c r="A1"><v>2</v></c></row>'):
        with pytest.raises(uploads.UploadError, match="单元格坐标"):
            local.save("错误坐标.xlsx", workbook([rows]), owner="fixture")



def test_hidden_worksheet_not_included_in_extracted_text(tmp_path):
    a = '<row r="1"><c r="A1" t="inlineStr"><is><t>visible</t></is></c></row>'
    b = '<row r="1"><c r="A1" t="inlineStr"><is><t>synthetic-hidden</t></is></c></row>'
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    item = local.save("可见表.xlsx", workbook([a, b], hidden=2), owner="fixture")
    text = local.read_text(item["id"], owner="fixture")
    assert '"A1":"visible"' in text
    assert "synthetic-hidden" not in text and "Plan2" not in text
