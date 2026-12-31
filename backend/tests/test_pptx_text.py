"""Ordinary PowerPoint text extraction with isolated, synthetic slide content."""
import io
import re
import zipfile
from pathlib import Path

import pytest
from app.core import uploads


P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def deck(slides, *, order=None, missing_relationship=False):
    """Create a minimal presentation with explicit relationship ordering."""
    order = order if order is not None else list(range(1, len(slides) + 1))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        ids = "".join(f'<p:sldId id="{256+i}" r:id="rId{i}"/>' for i in order)
        z.writestr("ppt/presentation.xml", f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>')
        rels = "".join(f'<Relationship Id="rId{i}" Type="{R}/slide" Target="slides/slide{i}.xml"/>' for i in range(1, len(slides) + 1) if not missing_relationship)
        z.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships xmlns="{REL}">{rels}</Relationships>')
        for i, content in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree><p:sp><p:txBody>{content}</p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
    return buf.getvalue()


def para(text):
    return f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p>"


def test_powerpoint_upload_order_blank_slide_preview_and_injection(tmp_path, monkeypatch):
    blob = deck([para("第二页 &amp; 细节"), para("第一张") + para("第二段"), ""], order=[2, 1, 3])
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    item = local.save("介绍.pptx", blob, owner="fixture")
    text = local.read_text(item["id"], owner="fixture")
    assert text.splitlines() == [
        "〔演示文稿：仅提取幻灯片中的可读文字，不含版式、图像或备注〕",
        "〔幻灯片 1〕", "第一张", "第二段",
        "〔幻灯片 2〕", "第二页 & 细节",
        "〔幻灯片 3：未提取到文字〕",
    ]
    assert item["kind"] == "text" and item["preview"] == text
    monkeypatch.setattr(uploads, "store", local)
    assert text in uploads.build_user_content("概括这份幻灯片", [item["id"]], False, "fixture")


def test_blank_deck_is_not_a_fake_text_document(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(uploads.UploadError, match="未提取到文字"):
        local.save("空白.pptx", deck(["", ""]), owner="fixture")


def test_missing_slide_relationship_is_reported_not_silently_skipped(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(uploads.UploadError, match="幻灯片关系"):
        local.save("不完整.pptx", deck([para("合成内容")], missing_relationship=True), owner="fixture")


def test_picker_lists_powerpoint_and_document_tables_align():
    page = (Path(__file__).resolve().parents[1] / "app/web/static/index.html").read_text(encoding="utf-8")
    tag = re.search(r'<input[^>]*id="fileInput"[^>]*>', page).group()
    assert ".pptx" in re.search(r'accept="([^"]+)"', tag).group(1).split(",")
    assert ".pptx" in uploads.DOC_EXTS
    assert set(uploads.DOC_MIMES) == set(uploads.DOC_EXTRACTORS) == uploads.DOC_EXTS


def test_normal_slide_text_line_breaks(tmp_path):
    content = '<a:p><a:r><a:t>行一</a:t></a:r><a:br/><a:r><a:t>行二</a:t></a:r></a:p>'
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    item = local.save("多行.pptx", deck([content]), owner="fixture")
    assert local.read_text(item["id"], owner="fixture").endswith("〔幻灯片 1〕\n行一\n行二")


def test_new_format_has_bounded_read_and_slide_count(tmp_path, monkeypatch):
    from app.core import pptx_text
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    blob = deck([para("第一张"), para("第二张")])
    with monkeypatch.context() as scope:
        scope.setattr(pptx_text, "MAX_SLIDES", 1)
        with pytest.raises(uploads.UploadError, match="超过 1 张"):
            local.save("两页.pptx", blob, owner="fixture")
    with monkeypatch.context() as scope:
        scope.setattr(pptx_text, "MAX_XML_BYTES", 20)
        with pytest.raises(uploads.UploadError, match="读取上限"):
            local.save("两页.pptx", blob, owner="fixture")
    assert not list((tmp_path / "uploads").glob("*.txt"))


def test_nonpresentation_file_reports_readable_error(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(uploads.UploadError, match="无法打开"):
        local.save("普通文字.pptx", b"not a presentation", owner="fixture")
