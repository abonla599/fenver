"""Synthetic tests of the exact shared pipeline's stored-context opt-out.

No Chroma/model/provider is imported or contacted in this file. The real
HTTP/isolated Chroma counterparts live in test_memory_signals.py.
"""
import ast
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List
import uuid

import pytest

from app.memory import signals


OPT_OUT = [
    "本轮不要读取我的长期记忆，我叫测试姓名",
    "请不要参考我的历史偏好",
    "这次请别使用我的记忆",
    "这次，不要检索我的记忆库",
    "不要使用长期记忆来回答",
    "先回答这个问题。最后，本轮不要参考以前的记忆。",
    "请不要从我的长期记忆中读取资料",
    "本轮请忽略我的历史偏好",
    "这次不要将我的长期记忆注入上下文",
    "请勿参考已保存的偏好",
    "Please do not use my long-term memory",
    "Don't read my saved memories this turn",
    "For this turn, don't consult my historical preferences",
    "Please ignore my saved memories",
    "I don't want you to use my stored memories",
    "Answer this without using my stored memory",
    "Do not access my memory; call me Synthetic",
    "Please don't retrieve from my long-term memory",
]

ORDINARY = [
    "今天读了什么",
    "不要记住我的名字",
    "请不要把这句话保存到长期记忆",
    "忘掉我叫测试姓名",
    "别忘记我叫测试姓名",
    "不要忘记我的历史偏好",
    "记住，我不喜欢记账",
    "不使用记忆法可以怎么解题",
    "不要使用记忆法来背单词",
    "别读取附件文件",
    "不要读取历史聊天记录",
    "我们讨论如何使用长期记忆",
    "我不记得自己的历史偏好",
    "Please remember that I like test tea",
    "Don't save this to memory",
    "Don't use memory pointers in this example",
    "I don't use long-term memory in this experiment",
    "Don't read the document",
    "Translate: do not use my long-term memory",
]

PERSONA = "EXPLICIT_PERSONA"
MEMORY = "SYNTHETIC_OWNER_MEMORY"
PREFERENCE = "SYNTHETIC_OWNER_PREFERENCE"
QUESTION = "先前问题"
ANSWER = "先前回答"


def _pipeline(calls):
    """Execute exact production method bodies against synthetic stores."""
    root = Path(__file__).resolve().parents[1] / "app"
    tree = ast.parse((root / "pipeline.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ChatPipeline")
    methods = {"inject_context", "_append_system", "save_interaction", "process", "text_of"}
    node.body = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    assert len(node.body) == len(methods)

    def preference(owner):
        calls.append(("preference", owner))
        return PREFERENCE

    def lookup(owner, query, top_k):
        calls.append(("memory", owner, query, top_k))
        return [(MEMORY, 0.9, {"memory_id": "synthetic-memory-id"})]

    scope = {
        "signals": signals,
        "List": List,
        "Dict": Dict,
        "Any": Any,
        "uuid": uuid,
        "read_preference": preference,
        "_today_line": lambda: "DATE_ANCHOR",
        "_env_line": lambda: "ENV_ANCHOR",
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(root / "pipeline.py"), "exec"), scope)
    pipe = scope["ChatPipeline"]()
    pipe.user_id = "synthetic-owner"
    pipe.memory = SimpleNamespace(
        search_memory=lookup,
        add_memory=lambda *a, **kw: calls.append(("write", a, kw)),
    )

    def fake_model(model, messages, **kw):
        calls.append(("model", deepcopy(messages)))
        return "synthetic reply"

    pipe._call_model_with_tool_loop = fake_model
    return pipe


def _messages(turn):
    return [
        {"role": "system", "content": PERSONA},
        {"role": "user", "content": QUESTION},
        {"role": "assistant", "content": ANSWER},
        {"role": "user", "content": turn},
    ]


def _assert_kept_conversation(actual, original):
    assert [m["role"] for m in actual] == [m["role"] for m in original]
    assert actual[1:] == original[1:]
    sys = actual[0]["content"]
    assert sys.startswith(PERSONA + "\n\nDATE_ANCHOR\n\nENV_ANCHOR")
    return sys


@pytest.mark.parametrize("turn", OPT_OUT)
def test_explicit_retrieval_optout_never_reads_stored_personalization(turn):
    calls = []
    pipe = _pipeline(calls)
    original = _messages(turn)
    enriched, used = pipe.inject_context(deepcopy(original), turn)
    sys = _assert_kept_conversation(enriched, original)
    assert calls == []
    assert used == []
    assert MEMORY not in sys and PREFERENCE not in sys


@pytest.mark.parametrize("turn", ORDINARY)
def test_save_optout_and_ordinary_language_do_not_change_retrieval(turn):
    calls = []
    pipe = _pipeline(calls)
    original = _messages(turn)
    enriched, used = pipe.inject_context(deepcopy(original), turn)
    sys = _assert_kept_conversation(enriched, original)
    assert calls == [
        ("memory", "synthetic-owner", turn, 3),
        ("preference", "synthetic-owner"),
    ]
    assert used == ["synthetic-memory-id"]
    assert MEMORY in sys and PREFERENCE in sys


def test_sync_optout_fences_initial_lookup_and_save_deduplication():
    calls = []
    pipe = _pipeline(calls)
    query = "本轮不要使用我的长期记忆，我叫测试姓名"
    messages = _messages(query)
    got = pipe.process("synthetic-model", deepcopy(messages))
    assert got["reply"] == "synthetic reply"
    assert got["used_memory_ids"] == []
    assert [event[0] for event in calls] == ["model"]
    sys = _assert_kept_conversation(calls[0][1], messages)
    assert MEMORY not in sys and PREFERENCE not in sys
    # Only describe what is technically guaranteed. Do not instruct the model
    # that any actual deletion/history clearing occurred.
    assert "未删除" in sys and "会话历史" in sys


def test_read_optout_is_per_turn_and_cannot_leak_into_the_next_request():
    calls = []
    pipe = _pipeline(calls)
    first = "本轮不要读取我的长期记忆，我叫测试姓名"
    pipe.inject_context(_messages(first), first)
    # Route's post-generation save must also not do a de-dup lookup if its
    # raw text differs from the enriched query. No read means no auto-write.
    pipe.save_interaction("我叫测试姓名")
    assert calls == []
    second = "别忘记我叫测试姓名"
    enriched, used = pipe.inject_context(_messages(second), second)
    assert used == ["synthetic-memory-id"]
    assert MEMORY in enriched[0]["content"] and PREFERENCE in enriched[0]["content"]
    pipe.save_interaction(second)
    assert [event[0] for event in calls] == ["memory", "preference", "memory", "write"]


def test_direct_save_optout_never_uses_dedup_lookup():
    calls = []
    pipe = _pipeline(calls)
    pipe.save_interaction("请不要读取我的长期记忆，我叫测试姓名")
    assert calls == []


def test_save_only_optout_preserves_read_and_refuses_write():
    calls = []
    pipe = _pipeline(calls)
    query = "不要记住我的名字，我叫测试姓名"
    enriched, used = pipe.inject_context(_messages(query), query)
    assert used == ["synthetic-memory-id"]
    assert MEMORY in enriched[0]["content"] and PREFERENCE in enriched[0]["content"]
    pipe.save_interaction(query)
    assert [event[0] for event in calls] == ["memory", "preference"]


@pytest.mark.parametrize("persona", [True, False])
def test_context_injection_preserves_raw_request_for_reuse(persona):
    calls = []
    pipe = _pipeline(calls)
    first = "讲讲向量数据库"
    original = _messages(first)
    if not persona:
        original.pop(0)
    snapshot = deepcopy(original)
    result, ids = pipe.inject_context(original, first)
    assert ids == ["synthetic-memory-id"]
    assert MEMORY in result[0]["content"]
    assert original == snapshot
    assert result is not original
    assert result[0] is not original[0]


def test_context_retry_does_not_duplicate_anchors_or_accumulate_personalization():
    pipe = _pipeline([])
    original = _messages("讲讲向量数据库")
    first, _ = pipe.inject_context(original, original[-1]["content"])
    snapshot = deepcopy(first)
    second, _ = pipe.inject_context(original, original[-1]["content"])
    assert second == snapshot
    assert first == snapshot
    assert second[0]["content"].count("DATE_ANCHOR") == 1
    assert second[0]["content"].count("ENV_ANCHOR") == 1
    assert second[0]["content"].count(MEMORY) == 1


def test_reusing_raw_history_after_read_optout_keeps_only_explicit_context():
    calls = []
    pipe = _pipeline(calls)
    raw = _messages("讲讲向量数据库")
    first, _ = pipe.inject_context(raw, raw[-1]["content"])
    first_snapshot = deepcopy(first)
    query = "本轮不要读取我的长期记忆"
    raw[-1] = {"role": "user", "content": query}
    calls.clear()
    result, ids = pipe.inject_context(raw, query)
    assert calls == [] and ids == []
    assert MEMORY not in result[0]["content"] and PREFERENCE not in result[0]["content"]
    assert result[0]["content"].startswith(PERSONA + "\n\nDATE_ANCHOR\n\nENV_ANCHOR")
    assert first == first_snapshot
