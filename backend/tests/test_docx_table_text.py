"""Document structure contracts using generated, non-user Word fixtures."""
import io
import json
import zipfile

from app.core import uploads
from app.core.uploads import UploadStore, UploadError, _docx_text
import pytest


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def document(body):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
    return output.getvalue()


def p(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def row(*cells):
    return "<w:tr>" + "".join(f"<w:tc>{cell}</w:tc>" for cell in cells) + "</w:tr>"


def table(*rows):
    return "<w:tbl>" + "".join(rows) + "</w:tbl>"


def test_simple_table_keeps_rows_empty_cells_and_multiline_text(tmp_path, monkeypatch):
    fixture = document(p("报告前言") + table(
        row(p("项目"), p("数值"), p("备注")),
        row(p("甲"), p(""), p("待确认") + p("第二段")),
        row(p("乙"), p("12"), p("a &amp; b")),
    ) + p("报告结束"))
    local = UploadStore(directory=str(tmp_path / "uploads"))
    record = local.save("报告.docx", fixture, owner="fixture-owner")
    extracted = local.read_text(record["id"], owner="fixture-owner")
    lines = extracted.splitlines()
    assert lines[0] == "报告前言" and lines[-1] == "报告结束"
    assert lines[1] == "〔表格：每行按原单元格顺序〕"
    assert [json.loads(line) for line in lines[2:-2]] == [
        ["项目", "数值", "备注"], ["甲", "", "待确认\n第二段"], ["乙", "12", "a & b"]]
    assert lines[-2] == "〔表格结束〕"
    assert record["preview"] == extracted
    monkeypatch.setattr(uploads, "store", local)
    assert extracted in uploads.build_user_content("阅读此表", [record["id"]], False, "fixture-owner")


def test_complex_table_uses_honest_paragraph_fallback():
    merged = "<w:tcPr><w:gridSpan w:val='2'/></w:tcPr>" + p("合并单元格")
    nested = table(row(p("内表文字")))
    parsed = _docx_text(document(p("前") + table(row(merged, nested)) + p("后")))
    assert parsed.splitlines() == ["前", "〔复杂表格：按段落提取，单元格关系未保留〕", "合并单元格", "内表文字", "后"]


def test_plain_paragraphs_keep_tabs_breaks_and_escapes():
    result = _docx_text(document(p("独立段落") + '<w:p><w:r><w:t>a &amp; b</w:t><w:tab/><w:t>值</w:t><w:br/><w:t>下行</w:t></w:r></w:p>'))
    assert result == "独立段落\na & b\t值\n下行"


def test_empty_table_does_not_create_fake_document(tmp_path):
    local = UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(UploadError, match="未提取到文字"):
        local.save("空表.docx", document(table(row(p(""), p(" ")))), owner="fixture-owner")


@pytest.mark.parametrize("body", [
    table(row(p("甲"), p("乙")), row(p("丙"))),
    table(row("<w:tcPr><w:vMerge w:val='restart'/></w:tcPr>" + p("甲"), p("乙"))),
    '<w:tbl><w:tr><w:trPr><w:gridBefore w:val="1"/></w:trPr><w:tc>' + p("甲") + '</w:tc></w:tr></w:tbl>',
])
def test_nonrectangular_or_merged_rows_never_guess_positions(body):
    parsed = _docx_text(document(body))
    assert parsed.startswith("〔复杂表格：按段落提取，单元格关系未保留〕\n")
    assert "甲" in parsed and "〔表格：每行按原单元格顺序〕" not in parsed


def grid_table(columns, *rows):
    return "<w:tbl><w:tblGrid>" + "<w:gridCol/>" * columns + "</w:tblGrid>" + "".join(rows) + "</w:tbl>"


def merge_cell(text, span=1, vertical=None):
    props = (f'<w:gridSpan w:val="{span}"/>' if span != 1 else "")
    if vertical is not None:
        props += '<w:vMerge/>' if vertical == "continue-default" else f'<w:vMerge w:val="{vertical}"/>'
    return "<w:tcPr>" + props + "</w:tcPr>" + p(text)


def test_explicit_grid_horizontal_and_vertical_merges_keep_anchors(tmp_path, monkeypatch):
    fixture = document(p("前") + grid_table(3,
        row(merge_cell("类别", 2, "restart"), p("数量")),
        row(merge_cell("", 2, "continue-default"), p("2")),
        row(p("甲"), p("乙"), p("3")),
    ) + p("后"))
    local = UploadStore(directory=str(tmp_path / "uploads"))
    rec = local.save("合并表.docx", fixture, owner="fixture")
    result = local.read_text(rec["id"], owner="fixture").splitlines()
    assert result[0] == "前" and result[-1] == "后"
    assert result[1] == "〔合并表格：行列坐标从1开始，跨行跨列为原表范围〕"
    rows = [json.loads(line) for line in result[2:-2]]
    assert rows == [
        {"行": 1, "单元格": [{"列": 1, "跨列": 2, "跨行": 2, "文字": "类别"},
                              {"列": 3, "跨列": 1, "跨行": 1, "文字": "数量"}]},
        {"行": 2, "单元格": [{"列": 3, "跨列": 1, "跨行": 1, "文字": "2"}]},
        {"行": 3, "单元格": [{"列": 1, "跨列": 1, "跨行": 1, "文字": "甲"},
                              {"列": 2, "跨列": 1, "跨行": 1, "文字": "乙"},
                              {"列": 3, "跨列": 1, "跨行": 1, "文字": "3"}]},
    ]
    assert result[-2] == "〔表格结束〕"
    monkeypatch.setattr(uploads, "store", local)
    assert "\n".join(result) in uploads.build_user_content("阅读此表", [rec["id"]], False, "fixture")


def test_horizontal_merge_keeps_empty_cells_and_span_without_duplicate_text():
    result = _docx_text(document(grid_table(3, row(merge_cell("一", 2), p(""))))).splitlines()
    row_info = json.loads(result[1])
    assert row_info["单元格"] == [
        {"列": 1, "跨列": 2, "跨行": 1, "文字": "一"},
        {"列": 3, "跨列": 1, "跨行": 1, "文字": ""},
    ]


@pytest.mark.parametrize("body", [
    grid_table(3, row(merge_cell("甲", 2, "continue"), p("乙"))),
    grid_table(3, row(merge_cell("甲", 2, "restart"), p("乙")),
               row(merge_cell("", 1, "continue"), p("丙"), p("丁"))),
    grid_table(2, row(merge_cell("甲", 2, "restart")), row(merge_cell("不能丢失", 2, "continue"))),
    grid_table(2, row(merge_cell("甲", 3))),
    grid_table(2, row(merge_cell("甲", 0), p("乙"))),
    grid_table(2, row(merge_cell("甲", 2, "unknown"))),
])
def test_inconsistent_or_ambiguous_declared_grid_falls_back_without_losing_text(body):
    result = _docx_text(document(body))
    assert result.startswith("〔复杂表格：按段落提取，单元格关系未保留〕\n")
    assert "甲" in result
    if "不能丢失" in body:
        assert "不能丢失" in result
