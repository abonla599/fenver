"""Run with python3 -m unittest discover -s tools/readonly-display -v."""

import json
import unittest
from pathlib import Path

from readonly_display import readonly_display


CONTRACT = json.loads(Path(__file__).with_name("contract.json").read_text(encoding="utf-8"))
ORIGINAL = CONTRACT["original"]
TEXT = CONTRACT["accepted"]["text"]
LIST = CONTRACT["accepted"]["list"]
TABLE = CONTRACT["accepted"]["table"]


def encode(data):
    return json.dumps(data, ensure_ascii=False)


class DisplayTest(unittest.TestCase):
    def test_shared_contract(self):
        for name, data in CONTRACT["accepted"].items():
            with self.subTest(name=name):
                self.assertEqual(readonly_display(encode(data), ORIGINAL), data)
        for name, data in CONTRACT["fallback"].items():
            with self.subTest(name=name):
                self.assertEqual(readonly_display(encode(data), ORIGINAL), ORIGINAL)

    def test_literal_and_separate_original(self):
        data = dict(TEXT, version=1.0, text="  中文 🌱\n<b>保留</b>  ")
        self.assertEqual(readonly_display(encode(data), ORIGINAL), data)
        original = encode(TABLE)
        for source in (None, TEXT, "", "中文", "{", "null", "[]", "1", "[" * 4000 + "]" * 4000,
                       '{"version":NaN,"version":1,"type":"Text","text":"叶"}'):
            with self.subTest(source=str(source)[:32]):
                self.assertEqual(readonly_display(source, original), original)

    def test_invalid_shapes(self):
        for data in (dict(TEXT, version=True), dict(TEXT, version="1"), dict(TEXT, action=""),
                     dict(TEXT, text="\ufeff \u3000"), dict(LIST, items=[TEXT]), dict(LIST, url=""),
                     dict(TABLE, script=""), dict(TABLE, columns=[]), dict(TABLE, rows=[["叶"]]),
                     dict(TABLE, rows=[["叶", 2]]), dict(TABLE, columns=["列"] * 7, rows=[["值"] * 7])):
            with self.subTest(data=data):
                self.assertEqual(readonly_display(encode(data), ORIGINAL), ORIGINAL)

    def test_inclusive_limits(self):
        for label, limit, make in (
            ("text", 2048, lambda n: dict(TEXT, text="🌱" * 1024 + "叶" * (n - 2048))),
            ("item", 256, lambda n: dict(LIST, items=["叶" * n])),
            ("column", 256, lambda n: dict(TABLE, columns=["叶" * n, "数量"])),
            ("cell", 256, lambda n: dict(TABLE, rows=[["叶" * n, "三片"]])),
            ("items", 20, lambda n: dict(LIST, items=["叶"] * n)),
            ("rows", 20, lambda n: dict(TABLE, rows=TABLE["rows"] * n)),
        ):
            with self.subTest(label=label):
                self.assertEqual(readonly_display(encode(make(limit)), ORIGINAL), make(limit))
                self.assertEqual(readonly_display(encode(make(limit + 1)), ORIGINAL), ORIGINAL)
        # The seedling in the shared text takes two UTF-16 units.
        full = encode(TEXT).ljust(8191)
        self.assertEqual(readonly_display(full, ORIGINAL), TEXT)
        self.assertEqual(readonly_display(full + " ", ORIGINAL), ORIGINAL)
