"""Text attachment previews, model context and unchanged original downloads."""
import codecs
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import uploads


class TextAttachmentEncodingTest(unittest.TestCase):
    SOURCE = "姓名,城市\r\n王明,北京\r\n"
    EXPECTED = "姓名,城市\n王明,北京\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = uploads.UploadStore(self.tmp.name)

    def assert_decoded(self, raw):
        rec = self.store.save("contacts.csv", raw, owner="alice")
        self.assertEqual(rec["preview"], self.EXPECTED)
        self.assertEqual(self.store.read_text(rec["id"], owner="alice"), self.EXPECTED)
        self.assertEqual(self.store.read_text(rec["id"], owner="bob"), "")
        self.assertIsNone(self.store.get(rec["id"], "bob"))
        self.assertEqual(Path(self.store.get(rec["id"], "alice")["path"]).read_bytes(), raw)
        self.assertEqual(rec["size"], len(raw))
        with patch.object(uploads, "store", self.store):
            content = uploads.build_user_content("请读取", [rec["id"]], False, owner="alice")
        self.assertIn(self.EXPECTED, content)

    def test_utf8(self):
        self.assert_decoded(self.SOURCE.encode("utf-8"))

    def test_utf8_bom(self):
        self.assert_decoded(self.SOURCE.encode("utf-8-sig"))

    def test_utf16_both_byte_orders(self):
        for bom, encoding in [(codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")]:
            with self.subTest(encoding=encoding):
                self.assert_decoded(bom + self.SOURCE.encode(encoding))

    def test_utf32_bom_both_byte_orders(self):
        for bom, encoding in [(codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be")]:
            with self.subTest(encoding=encoding):
                self.assert_decoded(bom + self.SOURCE.encode(encoding))

    def test_gb18030(self):
        self.assert_decoded(self.SOURCE.encode("gb18030"))

    def test_gb18030_four_byte_character(self):
        raw = "姓名𠀀".encode("gb18030")
        rec = self.store.save("notes.txt", raw, owner="alice")
        self.assertEqual(rec["preview"], "姓名𠀀")

    def test_unrecognized_encoding_warns(self):
        rec = self.store.save("notes.txt", b"ordinary\xff", owner="alice")
        self.assertIn("编码未识别", rec["preview"])
        self.assertIn("ordinary", rec["preview"])

    def test_malformed_bom_warns_without_guessing_other_encoding(self):
        raw = codecs.BOM_UTF16_LE + "姓名".encode("utf-16-le") + b"x"
        rec = self.store.save("notes.txt", raw, owner="alice")
        self.assertIn("编码未识别", rec["preview"])
        self.assertIn("姓名", rec["preview"])
        self.assertEqual(Path(self.store.get(rec["id"], "alice")["path"]).read_bytes(), raw)

    def test_plaintext_size_limit_unchanged(self):
        with self.assertRaises(uploads.UploadError):
            self.store.save("too-large.csv", b"a" * (uploads.MAX_TEXT_BYTES + 1), owner="alice")

    def test_truncation_is_decoded_characters_not_bytes(self):
        raw = ("中文" * 600).encode("gb18030")
        rec = self.store.save("long.txt", raw, owner="alice")
        self.assertEqual(self.store.read_text(rec["id"], owner="alice", max_chars=3),
                         f"中文中\n…（已截断，原文件 {len(raw)} 字节）")
        self.assertTrue(rec["preview"].startswith("中文" * 200))

    def test_extracted_document_path_stays_utf8(self):
        with patch.dict(uploads.DOC_EXTRACTORS, {".pdf": lambda _: "第1页\r\n正文"}):
            rec = self.store.save("sample.pdf", b"%PDF-1.4\n", owner="alice")
        self.assertEqual(rec["preview"], "第1页\n正文")
        self.assertEqual(self.store.read_text(rec["id"], owner="alice"), "第1页\n正文")


if __name__ == "__main__":
    unittest.main()
