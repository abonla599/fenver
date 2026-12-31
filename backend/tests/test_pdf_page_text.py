"""Ordinary PDF page boundaries and honest text-layer extraction."""
import pytest
import pymupdf

from app.core import uploads


def pdf(pages):
    with pymupdf.open() as doc:
        for content in pages:
            page = doc.new_page()
            if content:
                page.insert_text((72, 72), content)
        return doc.tobytes()


def test_pdf_page_order_and_unreadable_page(tmp_path, monkeypatch):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    blob = pdf(["First page", "", "Third page"])
    item = local.save("report.pdf", blob, owner="fixture")
    result = local.read_text(item["id"], owner="fixture")
    assert result.splitlines() == [
        "〔PDF：仅提取可读文本层，页码为文件实际页序；不含图片文字或版式〕",
        "〔PDF 第 1 页〕", "First page",
        "〔PDF 第 2 页：未提取到文字〕",
        "〔PDF 第 3 页〕", "Third page",
    ]
    assert item["preview"] == result
    assert item["size"] == len(blob)
    monkeypatch.setattr(uploads, "store", local)
    assert result in uploads.build_user_content("Summarize", [item["id"]], False, "fixture")


def test_pdf_all_blank_still_rejected(tmp_path):
    local = uploads.UploadStore(directory=str(tmp_path / "uploads"))
    with pytest.raises(uploads.UploadError, match="未提取到文字.*OCR"):
        local.save("blank.pdf", pdf(["", ""]), owner="fixture")


def test_pdf_keeps_physical_not_printed_page_numbers():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "Preface")
        doc.new_page().insert_text((72, 72), "Chapter")
        doc.set_page_labels([{"startpage": 0, "prefix": "A", "style": "r", "firstpagenum": 5}])
        blob = doc.tobytes()
    result = uploads._pdf_text(blob)
    assert "〔PDF 第 1 页〕\nPreface" in result
    assert "〔PDF 第 2 页〕\nChapter" in result


def test_pdf_single_page_text_keeps_line_breaks():
    result = uploads._pdf_text(pdf(["Line one\nLine two"]))
    assert "Line one\nLine two" in result


def test_pdf_image_only_page_is_not_claimed_as_text():
    with pymupdf.open() as doc:
        first = doc.new_page()
        first.insert_text((72, 72), "Readable")
        page = doc.new_page()
        image = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 2, 2), False)
        image.clear_with(200)
        page.insert_image(pymupdf.Rect(0, 0, 100, 100), pixmap=image)
        blob = doc.tobytes()
    result = uploads._pdf_text(blob)
    assert "〔PDF 第 1 页〕\nReadable" in result
    assert result.endswith("〔PDF 第 2 页：未提取到文字〕")
