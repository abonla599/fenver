"""Per-turn memory privacy across an ordinary SSE run's async lifecycle.

Exercise the exact route and producer bodies, real StreamRun/SSE buffers and
isolated SessionStore while substituting only providers/credentials, storage
lookups and upstream output. No HTTP service, Chroma, real data or paid call.
The HTTP + isolated Chroma single-turn counterpart is test_memory_signals.py;
this specifically composes privacy with reconnect, cancellation and scope change.
"""
import ast
from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
import sys
import threading
from types import ModuleType, SimpleNamespace

import pytest
from starlette.datastructures import Headers
from fastapi import HTTPException

from app.core import stream_events as se, stream_runs
from app.core import calculator_display
from app.session.session_store import SessionStore
from app.memory import signals
from tests.test_memory_intent_truthfulness import _pipeline


OPT_OUT = "本轮不要读取我的长期记忆，我叫测试隐私姓名"
NORMAL = "继续讨论普通学习计划"


def _payload(frame):
    return json.loads(next(row[6:] for row in frame.splitlines() if row.startswith("data: ")))


def _request(sid, query, provider):
    return SimpleNamespace(session_id=sid, provider=provider, device_context_ref=None,
                           messages=[{"role": "system", "content": "EXPLICIT_PERSONA"},
                                     {"role": "user", "content": query}], reply_to=None)


def _http(owner, cursor=None):
    headers = [("x-fenver-expected-owner", owner)]
    if cursor is not None:
        headers.append(("last-event-id", cursor))
    return SimpleNamespace(headers=Headers(headers=dict(headers)))


@pytest.mark.parametrize("terminal", ["completed", "cancelled"])
@pytest.mark.parametrize("privacy_turn", [
    OPT_OUT,
    OPT_OUT + "。请删除全部记忆。解释一下光合作用",
])
def test_async_read_optout_is_owned_by_original_run_and_not_next_turn(tmp_path, monkeypatch, terminal, privacy_turn):
    store = SessionStore(str(tmp_path / "sessions.json"))
    alice = SimpleNamespace(user_id="owner-a", role="user")
    bob = SimpleNamespace(user_id="owner-b", role="user")
    aid = store.create("model-first", alice.user_id)["session_id"]
    bid = store.create("model-next", bob.user_id)["session_id"]
    release = threading.Event()
    seen = []
    admitted = []
    lookups = []
    launched = []
    traces = []

    class FakePipeline:
        text_of = staticmethod(lambda content: content)

        def __new__(cls, user_id):
            pipe = _pipeline([])  # exact production method bodies, existing harness
            pipe.user_id = user_id
            pipe.tools_schema = []
            pipe.inject_context.__func__.__globals__["read_preference"] = lambda owner: (
                lookups.append(("preference", owner)), "PREF:" + owner)[1]
            pipe.memory = SimpleNamespace(
                search_memory=lambda owner, query, top_k: (
                    lookups.append(("memory", owner)),
                    [("MEM:" + owner, .9, {"memory_id": "mid:" + owner})])[1],
                add_memory=lambda owner, *a, **k: lookups.append(("write", owner)))
            return pipe

    def fake_prepare(request, principal):
        admitted.append((principal.user_id, request.provider))
        provider = {"id": request.provider, "model": request.provider}
        return provider, deepcopy(request.messages), request.messages[-1]["content"], None

    def require_owner(sid, principal):
        if store.get(sid, principal.user_id) is None:
            raise HTTPException(404)

    class SyntheticCancelled(Exception):
        pass

    def fake_events(model, messages, *, user_id, provider_id, cancel_event, **kwargs):
        seen.append((user_id, provider_id, deepcopy(messages)))
        yield se.content_frame("首段")
        if messages[-1]["content"] == privacy_turn:
            # Hold the admitted upstream while the HTTP reader disappears,
            # an independent owner sends a turn, and the original reader
            # resumes (or cancels). No wall-clock sleep or external request.
            assert release.wait(8), "test did not settle the synthetic upstream"
            if cancel_event.is_set():
                raise SyntheticCancelled
        yield se.content_frame("末段")

    stream_stub = ModuleType("app.core.streaming")
    stream_stub.StreamCancelled = SyntheticCancelled
    stream_stub.stream_chat_events = fake_events
    stream_stub.begin_trace = lambda: None
    stream_stub.collect_steps = lambda: []
    stream_stub.end_trace = lambda: None
    monkeypatch.setitem(sys.modules, "app.core.streaming", stream_stub)

    class Reader:
        def __init__(self, frames, **kwargs):
            self.frames = frames
            self.status_code = kwargs.get("status_code", 200)

    # Extract production functions unchanged apart from route decorators.
    source = Path(__file__).resolve().parents[1] / "app" / "main.py"
    names = {"stream_chat_endpoint", "cancel_stream_run", "launch_stream_run", "_produce_stream",
             "_parse_last_event_id", "_ordinary_plain_user_input", "_with_reply_context"}
    functions = [node for node in ast.parse(source.read_text(encoding="utf-8")).body
                 if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in functions} == names
    for node in functions:
        node.decorator_list = []
    scope = dict(threading=threading, sys=sys, json_module=json, stream_runs=stream_runs,
                 memory_signals=signals, calculator_display=calculator_display,
                 stream_events=se, sessions_store=store, ChatPipeline=FakePipeline,
                 USE_PIPELINE=True, _current_chat_stream_version=None,
                 ChatRequest=object, Request=object, Principal=object, CurrentPrincipal=None,
                 private_screen_turn=SimpleNamespace(SCREEN_UNSUPPORTED="unsupported"),
                 HTTPException=HTTPException, StreamingResponse=Reader,
                 JSONResponse=lambda status_code, content: SimpleNamespace(status_code=status_code, content=content),
                 CANNOT_RESUME={"code": "cannot_resume"},
                 _prepare_chat=fake_prepare, _resolve_reply=lambda *a: None,
                 _throttle_chat=lambda *a: None, _shadow_gate=lambda *a: None,
                 _require_session_owner=require_owner,
                 bind_provider=lambda *a, **kw: nullcontext(),
                 scheduled_action_tools=SimpleNamespace(proposal_scope=lambda *a: nullcontext(),
                                                       augment_schema=lambda schema: schema),
                 credits=SimpleNamespace(shadow_limit_exceeded=lambda _: False,
                                         SHADOW_STOP_MESSAGE="limit"),
                 config_store=SimpleNamespace(stream_no_reader_grace_seconds=lambda: 1),
                 ProviderError=ValueError, UploadError=OSError, hide_paths=str,
                 _fail_reason=lambda e: traces.append(str(e)) or str(e))
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), scope)
    start = scope["launch_stream_run"]

    def tracked_launch(run, *args, **kwargs):
        thread = start(run, *args, **kwargs)
        launched.append((run, thread))
        return thread

    scope["launch_stream_run"] = tracked_launch
    endpoint = scope["stream_chat_endpoint"]
    stream_runs.clear_all_for_tests()
    try:
        first = endpoint(_request(aid, privacy_turn, "model-first"), _http(alice.user_id), alice)
        assert _payload(next(first.frames))["type"] == "start"
        first_content = _payload(next(first.frames))
        assert first_content["text"] == "首段"
        run, thread = launched[0]
        cursor = f"{run.run_id}:{first_content['seq']}"
        first.frames.close()  # genuine SSE reader detach, producer still alive
        assert thread.is_alive()
        assert lookups == []  # explicit privacy applies before upstream begins

        # Scope change to another owner is genuinely a new ordinary turn.
        bframes = list(endpoint(_request(bid, NORMAL, "model-next"), _http(bob.user_id), bob).frames)
        assert _payload(bframes[-1])["status"] == "completed"
        assert lookups == [("memory", "owner-b"), ("preference", "owner-b")]
        assert "MEM:owner-b" in seen[1][2][0]["content"]
        assert "PREF:owner-b" in seen[1][2][0]["content"]
        assert "owner-a" not in seen[1][2][0]["content"]

        denied = endpoint(_request(bid, NORMAL, "model-next"), _http(bob.user_id, cursor), bob)
        assert denied.status_code == 410
        assert len(admitted) == len(launched) == len(seen) == 2
        # The reconnect body deliberately changes the provider and drops the
        # privacy instruction. It is a cursor replay, not a new turn/admission.
        resumed = endpoint(_request(aid, NORMAL, "model-next"), _http(alice.user_id, cursor), alice)
        if terminal == "cancelled":
            assert scope["cancel_stream_run"](run.run_id, alice)["status"] == "cancelled"
        release.set()
        af = [_payload(frame) for frame in resumed.frames]
        assert af[-1]["status"] == terminal
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert len(admitted) == len(launched) == len(seen) == 2
        assert seen[0][:2] == ("owner-a", "model-first")
        assert "MEM:" not in seen[0][2][0]["content"] and "PREF:" not in seen[0][2][0]["content"]
        if privacy_turn != OPT_OUT:
            assert "不得声称已经删除" in seen[0][2][0]["content"]
            assert "未自动检索或注入长期记忆和历史偏好" in seen[0][2][0]["content"]
        assert lookups == [("memory", "owner-b"), ("preference", "owner-b")]
        arows = store.get(aid, alice.user_id)["messages"]
        brows = store.get(bid, bob.user_id)["messages"]
        assert len(arows) == len(brows) == 2
        assert not arows[-1].get("memory_ids")
        assert brows[-1]["memory_ids"] == ["mid:owner-b"]

        # A subsequent fresh request by the original owner (now selecting the
        # new model) can retrieve again. Nothing leaks from the prior owner or
        # persists as a global/per-session opt-out switch.
        after = list(endpoint(_request(aid, NORMAL, "model-next"), _http(alice.user_id), alice).frames)
        assert _payload(after[-1])["status"] == "completed"
        assert seen[2][:2] == ("owner-a", "model-next")
        assert "MEM:owner-a" in seen[2][2][0]["content"]
        assert "PREF:owner-a" in seen[2][2][0]["content"]
        assert "owner-b" not in seen[2][2][0]["content"]
        assert lookups == [("memory", "owner-b"), ("preference", "owner-b"),
                           ("memory", "owner-a"), ("preference", "owner-a")]
        arows = store.get(aid, alice.user_id)["messages"]
        assert len(arows) == 4
        assert arows[-1]["memory_ids"] == ["mid:owner-a"]
        assert traces == []
    finally:
        release.set()
        for _, worker in launched:
            worker.join(timeout=5)
        stream_runs.clear_all_for_tests()
