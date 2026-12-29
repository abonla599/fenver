"""FEI-33: chat control receipts distinguish no-store from actual deletion.

No live model calls or actual account data. The storage tests execute the exact
MemoryManager methods using a small synthetic collection with faulty deletion.
"""
import ast
from pathlib import Path

import pytest

from app.memory import signals
from app.core import calculator_display

ROOT = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize("text", [
    "不要记住这句话", "请不要记住我叫测试姓名", "Please don't remember this",
])
def test_no_store_receipt_never_claims_deletion(text):
    receipt = signals.memory_control_receipt(text)
    assert "不自动新增长期记忆" in receipt
    assert "没有删除" in receipt
    assert "聊天记录" in receipt
    assert signals.classify(text) is None


@pytest.mark.parametrize("text", [
    "忘掉我叫测试姓名", "请从长期记忆中删除我叫测试姓名这条信息",
    "请删除有关我叫测试姓名的记忆", "请删除全部记忆", "Please delete that memory",
    "Please forget that",
])
def test_delete_receipt_does_not_delete_or_claim_success(text):
    receipt = signals.memory_control_receipt(text)
    assert "没有删除" in receipt
    assert "长期记忆" in receipt
    assert "逐条" in receipt
    assert signals.classify(text) is None


@pytest.mark.parametrize("text", [
    "别忘记我叫测试姓名", "不要忘记我叫测试姓名", "我不记得这道题",
    "忘记密码怎么办", "忘记密码？", "如何删除记忆", "不要删除记忆",
    "翻译一下：请删除记忆", "“请删除全部记忆”", "请删除记忆？",
    "不要记住这句话。解释一下光合作用", "不要记住这句话，然后回答问题",
    "Please forget that. Explain calculus",
])
def test_ambiguous_questions_compound_and_positive_requests_are_not_intercepted(text):
    assert signals.memory_control_receipt(text) is None


def _manager():
    path = ROOT / "memory" / "memory_manager.py"
    tree = ast.parse(path.read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MemoryManager")
    cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef)
                and n.name in {"owned_ids", "delete_memories_batch"}]
    scope = {}
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), "exec"), scope)
    return scope["MemoryManager"]()


class Collection:
    def __init__(self, fault=None):
        self.rows = {"own": "a", "own2": "a", "other": "b"}
        self.fault = fault
        self.reads = 0
        self.deleted = []

    def get(self, *, ids, where):
        self.reads += 1
        if self.fault == "before" or (self.fault == "after" and self.reads > 1):
            raise RuntimeError("synthetic store unavailable")
        if self.fault == "malformed-before" or (self.fault == "malformed-after" and self.reads > 1):
            return {}
        if self.fault == "unexpected-id":
            return {"ids": ["not-requested"]}
        return {"ids": [i for i in ids if self.rows.get(i) == where["user_id"]]}

    def delete(self, *, ids):
        self.deleted.append(list(ids))
        if self.fault == "delete":
            raise RuntimeError("synthetic delete error")
        if self.fault == "no-op":
            return None
        for i in ids:
            if self.fault == "partial" and i == "own2":
                continue
            self.rows.pop(i, None)


@pytest.mark.parametrize("fault", ["no-op", "partial", "before", "after", "delete",
                                    "malformed-before", "malformed-after", "unexpected-id"])
def test_unverified_delete_never_returns_positive_count(fault):
    mm = _manager()
    mm.collection = Collection(fault)
    result = mm.delete_memories_batch(["own", "own2", "other"], "a")
    assert "error" in result
    assert result["count"] == 0
    assert mm.collection.rows["other"] == "b"
    assert all("other" not in call for call in mm.collection.deleted)


def test_confirmed_exact_owner_only_erase_and_idempotent_zero():
    mm = _manager()
    mm.collection = Collection()
    assert mm.delete_memories_batch(["own", "own", "other", "missing"], "a")["count"] == 1
    assert mm.collection.rows == {"own2": "a", "other": "b"}
    assert mm.collection.reads == 2
    assert mm.delete_memories_batch(["own", "other", "missing"], "a")["count"] == 0
    assert len(mm.collection.deleted) == 1


def test_mixed_control_guidance_is_truthful_without_intercepting_ordinary_question():
    text = "不要记住这句话。解释一下光合作用"
    assert signals.memory_control_receipt(text) is None
    assert "不得声称已经删除" in signals.memory_control_context(text)
    assert signals.memory_control_context("忘记密码怎么办") is None
    assert signals.memory_control_context("别忘记我叫测试姓名") is None


def _entry_functions(scope):
    """Execute actual main.py function definitions with isolated dependency doubles."""
    path = ROOT / "main.py"
    tree = ast.parse(path.read_text())
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                and node.name in {"chat", "_ordinary_plain_user_input", "stream_chat_endpoint", "_produce_stream"}]
    assert len(selected) == 4
    for fn in selected:
        fn.decorator_list = []
    # All annotations are postponed; only the actual function bodies run.
    future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[future, *selected], type_ignores=[])),
                 str(path), "exec"), scope)
    return scope


@pytest.mark.parametrize("stream", [False, True])
def test_actual_entry_bodies_send_local_receipt_without_model(monkeypatch, stream):
    from contextlib import nullcontext
    from types import SimpleNamespace
    import sys
    import threading
    import uuid
    from app.core import stream_events as se

    message = "请删除全部记忆"
    receipt = signals.memory_control_receipt(message)
    frames = []
    provider = {"id": "synthetic-provider", "model": "synthetic-model"}
    prepared = provider, [{"role": "user", "content": message}], message, None
    run = SimpleNamespace(session_id=None, message_id="synthetic-message",
                          run_id="synthetic-run", cancel_event=threading.Event(),
                          append=frames.append, finish=lambda status: frames.append(("finish", status)))

    def forbidden(*a, **k):
        pytest.fail("local privacy receipt attempted a model/memory call")

    fake_streaming = SimpleNamespace(stream_chat_events=forbidden,
        StreamCancelled=RuntimeError, begin_trace=lambda: None,
        collect_steps=lambda: [], end_trace=lambda: None)
    monkeypatch.setitem(sys.modules, "app.core.streaming", fake_streaming)
    scope = {
        "CurrentPrincipal": None, "memory_signals": signals,
        "calculator_display": calculator_display,
        "_resolve_reply": lambda *a: None, "_throttle_chat": lambda *a: None,
        "_require_session_owner": lambda *a: None, "_shadow_gate": lambda *a: None,
        "_prepare_chat": lambda *a: prepared, "_with_reply_context": lambda m, q: m,
        "bind_provider": lambda *a, **k: nullcontext(),
        "scheduled_action_tools": SimpleNamespace(proposal_scope=lambda *a: nullcontext()),
        "uuid": uuid, "USE_PIPELINE": True, "ChatPipeline": forbidden, "get_llm_response": forbidden,
        "stream_events": se, "HTTPException": RuntimeError, "_current_chat_stream_version": None,
        "stream_runs": SimpleNamespace(create_run=lambda **k: run, sse_frames=lambda r, n: frames),
        "StreamingResponse": lambda body, **k: body,
        "_fail_reason": lambda e: str(e), "sys": sys,
    }
    _entry_functions(scope)
    scope["launch_stream_run"] = lambda *a, **k: scope["_produce_stream"](*a, **k)
    request = SimpleNamespace(device_context_ref=None, session_id=None)
    principal = SimpleNamespace(user_id="synthetic-owner")
    http = SimpleNamespace(headers=SimpleNamespace(getlist=lambda k: [], get=lambda k: None))
    if stream:
        result = scope["stream_chat_endpoint"](request, http, principal)
        assert result is frames
        assert [x["type"] for x in frames[:-1]] == ["start", "content", "done"]
        assert frames[1]["text"] == receipt
        assert frames[2]["status"] == "completed"
        assert frames[-1] == ("finish", "completed")
    else:
        assert scope["chat"](request, http, principal)["reply"] == receipt


@pytest.mark.parametrize("text", [
    "本轮不要读取我的长期记忆。请删除全部记忆。解释一下光合作用",
    "本轮不要参考历史偏好。不要记住我叫测试姓名。解释一下光合作用",
    "Please do not use my long-term memory. Please forget that. Explain calculus",
])
def test_combined_read_and_write_controls_keep_normal_answer_and_both_fences(text):
    from tests.test_memory_intent_truthfulness import _pipeline, _messages, _assert_kept_conversation

    assert signals.skip_stored_context(text)
    assert signals.memory_control_kind(text) in ("forget", "no_store")
    assert signals.memory_control_receipt(text) is None
    assert signals.classify(text) is None
    calls = []
    pipe = _pipeline(calls)
    original = _messages(text)
    from copy import deepcopy
    answer = pipe.process("synthetic-model", deepcopy(original))
    assert answer["reply"] == "synthetic reply" and answer["used_memory_ids"] == []
    # No retrieved memory, historical preference or save dedup/write.
    assert [event[0] for event in calls] == ["model"]
    system = _assert_kept_conversation(calls[0][1], original)
    assert "不得声称已经删除" in system
    assert "未自动检索或注入长期记忆和历史偏好" in system
    assert "未删除已有记忆" in system


def test_plain_retrieval_optout_stays_distinct_from_local_receipt():
    text = "本轮不要读取我的长期记忆"
    assert signals.skip_stored_context(text)
    assert signals.memory_control_kind(text) is None
    assert signals.memory_control_receipt(text) is None
    assert signals.memory_control_context(text) is None


def test_memory_pronoun_uses_only_latest_owner_exchange(tmp_path):
    from app.memory.feedback import for_turn
    from app.session.session_store import SessionStore

    store = SessionStore(str(tmp_path / "turns.json"))
    sid = store.create(model="synthetic-model", owner="a")["session_id"]
    store.add_message(sid, "a", "user", "我想管理长期记忆。")
    store.add_message(sid, "a", "assistant", "你想处理哪条记忆？")
    reply, guard = for_turn("删除那条记录", sid, "a", store)
    assert not guard and "哪条" in reply and "没有删除" in reply
    assert for_turn("把它删了，再回答数学题", sid, "a", store) == (None, True)
    assert for_turn("把它删了", sid, "b", store) == (None, False)
    store.add_message(sid, "a", "user", "现在帮我修改句子。")
    store.add_message(sid, "a", "assistant", "这里有一个重复词。")
    assert for_turn("把它删了", sid, "a", store) == (None, False)


def test_scoped_feedback_matches_sync_at_every_split_and_keeps_process_frames():
    from app.core.stream_events import content_frame
    from app.memory.feedback import correct, corrected_frames

    text = "已经为你删除这条记忆，答案是56。I have deleted it. Next answer: 42"
    expected = correct(text)
    assert "没有删除" in expected
    assert "已经为你删除" not in expected and "I have deleted" not in expected
    assert "答案是56。" in expected and "Next answer: 42" in expected
    step = {"type": "thinking", "text": "合成步骤"}
    for i in range(len(text) + 1):
        frames = list(corrected_frames([content_frame(text[:i]), step, content_frame(text[i:])]))
        assert [f for f in frames if f["type"] != "content"] == [step]
        assert "".join(f["text"] for f in frames if f["type"] == "content") == expected
