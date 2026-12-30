"""Isolated real save_interaction body tests; no Chroma, model, account or HTTP."""
import ast
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1] / "app"
SIGNALS = SimpleNamespace(**runpy.run_path(str(APP / "memory" / "signals.py")))


def _real_save_method():
    path = APP / "pipeline.py"
    module = ast.parse(path.read_text(encoding="utf-8"))
    pipeline = next(node for node in module.body
                    if isinstance(node, ast.ClassDef) and node.name == "ChatPipeline")
    method = next(node for node in pipeline.body
                  if isinstance(node, ast.FunctionDef) and node.name == "save_interaction")
    # Execute the production function exactly, avoiding heavy startup and real storage.
    scope = {"signals": SIGNALS}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), scope)
    return scope["save_interaction"]


_SAVE = _real_save_method()


def _calls(text):
    calls = []

    def search(owner, quote, top_k):
        calls.append(("search", owner, quote, top_k))
        return []

    def add(owner, quote, metadata):
        calls.append(("add", owner, quote, metadata))

    # A deletion attempt would raise; only search and add are available.
    pipeline = SimpleNamespace(user_id="synthetic-owner",
                               memory=SimpleNamespace(search_memory=search, add_memory=add))
    _SAVE(pipeline, text)
    return calls


class TestExplicitSaveOptout(unittest.TestCase):
    def test_negative_intent_never_searches_or_adds(self):
        examples = [
            "不要记住我叫测试甲",
            "不要把我叫测试甲保存到长期记忆",
            "请不要把我叫测试甲写入长期记忆",
            "不要保存我的姓名到长期记忆，我叫测试甲",
            "请不要将我叫测试甲加入长期记忆",
            "别把我叫测试甲记录到长期记忆",
            "别将我叫测试甲存进长期记忆",
            "不用把我叫测试甲写到记忆",
            "我叫测试甲。请勿保存到长期记忆。",
            "记住我叫测试甲。算了，不要记住。",
            "忘掉我叫测试甲",
            "请删除我叫测试甲的记忆",
            "请从长期记忆中删除我叫测试甲",
            "Please don't remember that I like test tea. Call me Test A.",
            "Do not store my name in memory. Call me Test A.",
            "Please don't write my name to long-term memory. Call me Test A.",
            "I don't want you to save my name to memory. Call me Test A.",
            "Please forget that. Call me Test A.",
            "Please remove my saved memory. Call me Test A.",
            "记住我叫测试甲。忘掉。",
            "Call me Test A. Forget it.",
            "Please forget password. Call me Test A.",
            "请忘记密码，我叫测试甲。",
        ]
        for example in examples:
            with self.subTest(example=example):
                self.assertEqual(_calls(example), [])
                self.assertIsNone(SIGNALS.classify(example))

    def test_positive_intent_original_semantics_and_metadata(self):
        examples = [
            ("不要忘记我叫测试甲", "profile", "durable"),
            ("别忘记我叫测试甲", "instruction", "durable"),
            ("我叫测试甲", "profile", "durable"),
            ("记住，以后回答都要短", "instruction", "durable"),
            ("我今天背完了80个单词", "progress", "time-bound"),
            ("不对，我叫测试甲", "correction", "durable"),
            ("Please remember that I like test tea", "instruction", "durable"),
            ("我不记得这道题。我叫测试甲", "profile", "durable"),
            ("什么是长期记忆。我叫测试甲", "profile", "durable"),
            ("我叫测试甲。如何删除长期记忆？", "profile", "durable"),
            ("我叫测试甲。不要删除长期记忆。", "profile", "durable"),
            ("忘记密码怎么办？我叫测试甲", "profile", "durable"),
            ("Forget password help? Call me Test A.", "instruction", "durable"),
        ]
        for example, kind, scope in examples:
            with self.subTest(example=example):
                got = SIGNALS.classify(example)
                self.assertIsNotNone(got)
                self.assertEqual((got.kind, got.scope), (kind, scope))
                self.assertEqual(_calls(example), [
                    ("search", "synthetic-owner", got.quote, 3),
                    ("add", "synthetic-owner", got.quote, {"kind": kind, "scope": scope}),
                ])

    def test_ordinary_turns_remain_non_signals(self):
        for example in ("帮我把这句话改顺一点", "不要读取历史聊天记录",
                        "如何删除记忆？", "忘记密码怎么办", "翻译一下：hello world"):
            with self.subTest(example=example):
                self.assertEqual(_calls(example), [])
                self.assertIsNone(SIGNALS.classify(example))
