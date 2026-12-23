"""Shared chat approval gate, with real ticket persistence and both engine paths."""
import json
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from app.agents import task_approval
from app.agents.task_store import Task
from app.core import approval, streaming, stream_events as se, usage
from app.core.streaming import stream_chat_events as real_stream
from app.tools.executor import ToolOutcome
import app.pipeline as pipeline


USER = "chat-owner"
OTHER = "different-owner"
PROVIDER = "fake-model"
TOOL = "execute_code"
ARGS = {"code": "print(1)", "language": "python"}
SCHEMA = [{"type": "function", "function": {"name": TOOL, "parameters": {"type": "object"}}}]


@pytest.fixture(autouse=True)
def _isolate_tickets(tmp_path, monkeypatch):
    path = tmp_path / "approvals.json"
    monkeypatch.setenv("APPROVALS_DB_PATH", str(path))
    monkeypatch.setattr(approval, "_tickets", {})
    monkeypatch.setattr(approval, "_round_fused", {})
    return path


def _tool(index, name, arguments):
    return NS(id=f"c{index}", index=index,
              function=NS(name=name, arguments=json.dumps(arguments)))


def _run_chat(monkeypatch, entrypoint, calls):
    """Use the real chat loop, a deterministic SDK stub and a no-side-effect tool stub."""
    record = Mock()
    monkeypatch.setattr(usage, "record_call", record)
    executor = Mock(return_value=ToolOutcome(text="✓ 2", ok=True, artifacts=None,
                                              truncated=False, elapsed_ms=1, tool_ran=True))
    receipts = NS(prompt_tokens=3, completion_tokens=2, total_tokens=5)
    trace = []
    frames = []
    emitted_messages = []
    call = [_tool(i, name, args) for i, (name, args) in enumerate(calls)]

    if entrypoint == "stream":
        monkeypatch.setattr(streaming, "execute_tool_detailed", executor)
        rounds = iter([
            [NS(choices=[NS(delta=NS(tool_calls=call))]),
             NS(choices=[], usage=receipts)],
            [NS(choices=[NS(delta=NS(content="结束"))]),
             NS(choices=[], usage=receipts)],
        ])
        def create(**kwargs):
            emitted_messages.append(list(kwargs["messages"]))
            return iter(next(rounds))
        module = streaming
    else:
        monkeypatch.setattr(pipeline, "execute_tool_detailed", executor)
        monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: SCHEMA)
        assistant = NS(content=None, tool_calls=call, model_dump=lambda: {
            "role": "assistant", "content": None,
            "tool_calls": [{"id": tc.id, "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                           for tc in call],
        })
        rounds = iter([
            NS(choices=[NS(message=assistant)], usage=receipts),
            NS(choices=[NS(message=NS(content="结束", tool_calls=None))], usage=receipts),
        ])
        def create(**kwargs):
            emitted_messages.append(list(kwargs["messages"]))
            return next(rounds)
        module = pipeline

    monkeypatch.setattr(module, "build_client", lambda _record:
                        NS(chat=NS(completions=NS(create=create))))
    messages = [{"role": "user", "content": "测试流程"}]
    if entrypoint == "stream":
        frames = list(real_stream(None, messages, provider_id=PROVIDER, user_id=USER,
                                  tools=SCHEMA, trace_out=trace))
        assert any(f["type"] == se.FRAME_CONTENT for f in frames)
    else:
        assert pipeline.ChatPipeline(USER)._call_model_with_tool_loop(
            None, messages, provider_id=PROVIDER, trace_out=trace) == "结束"

    assert len(emitted_messages) == 2
    record.assert_called_once_with(user_id=USER, provider_id=PROVIDER, paid_by="operator",
                                   ok=True, tool_rounds=1, prompt_tokens=6,
                                   completion_tokens=4, total_tokens=10,
                                   reasoning_tokens=0, cached_tokens=0)
    results = [m["content"] for m in emitted_messages[-1] if m["role"] == "tool"]
    assert len(results) == len(calls)
    steps = [step for step in trace if step["kind"] == "tool"]
    assert [step["summary"] for step in steps] == results
    if entrypoint == "stream":
        result_frames = [f for f in frames if f["type"] == se.FRAME_TOOL_RESULT]
        assert [f["summary"] for f in result_frames] == results
        for i, frame in enumerate(frames):
            if frame["type"] == se.FRAME_APPROVAL_REQUEST:
                assert frames[i + 1]["type"] == se.FRAME_TOOL_RESULT
                assert frame["ticket_id"] in frames[i + 1]["summary"]
                assert not frames[i + 1]["ok"]
    return results, frames, trace, executor


def _pending_text(ticket_id):
    return (f"〔审批待确认〕{TOOL} 需要用户确认后才能执行。"
            f"票据 ID: {ticket_id}。请告知用户点击确认卡片。")


@pytest.mark.parametrize("entrypoint", ["pipeline", "stream"])
def test_repeated_identical_calls_create_exactly_two_owner_tickets_then_guard(
        monkeypatch, entrypoint):
    results, frames, _, executor = _run_chat(monkeypatch, entrypoint, [(TOOL, ARGS)] * 3)
    tickets = list(approval._tickets.values())
    assert len(tickets) == 2  # existing guard gates the third repeated invocation
    for i, ticket in enumerate(tickets):
        assert ticket.user_id == USER and ticket.arguments == ARGS
        assert ticket.task_ref is None and not ticket.consumed
        assert results[i] == _pending_text(ticket.ticket_id)
        assert approval.consume_ticket(ticket.ticket_id, "allow", OTHER) is None
    assert "已拦截重复调用" in results[2]
    executor.assert_not_called()
    approvals = [f for f in frames if f["type"] == se.FRAME_APPROVAL_REQUEST]
    assert [f["ticket_id"] for f in approvals] == (
        [t.ticket_id for t in tickets] if entrypoint == "stream" else [])


@pytest.mark.parametrize("entrypoint", ["pipeline", "stream"])
def test_denial_fuse_is_owner_scoped_and_ordinary_tool_still_runs_once(
        monkeypatch, entrypoint):
    previous = approval.create_approval_request(TOOL, ARGS, USER)
    assert approval.consume_ticket(previous["ticket_id"], "reject", USER) is not None
    assert approval.is_round_fused(USER, TOOL)
    assert not approval.is_round_fused(OTHER, TOOL)
    results, frames, _, executor = _run_chat(monkeypatch, entrypoint, [
        (TOOL, ARGS), ("calculator", {"expression": "1+1"}),
    ])
    assert results == [f"{TOOL} 已被用户拒绝，本轮不再重试。请基于已有信息回答用户。", "✓ 2"]
    assert len(approval._tickets) == 1
    executor.assert_called_once_with("calculator", {"expression": "1+1"}, user_id=USER)
    assert not any(f["type"] == se.FRAME_APPROVAL_REQUEST for f in frames)


@pytest.mark.parametrize("entrypoint", ["pipeline", "stream"])
def test_prior_allow_and_other_users_denial_do_not_grant_or_block_a_new_call(
        monkeypatch, entrypoint):
    old = approval.create_approval_request(TOOL, ARGS, USER)
    assert approval.consume_ticket(old["ticket_id"], "allow", USER) is not None
    assert approval.consume_ticket(old["ticket_id"], "allow", USER) is None
    approval.fuse_round(OTHER, TOOL)

    results, frames, _, executor = _run_chat(monkeypatch, entrypoint, [(TOOL, ARGS)])
    fresh = [t for t in approval._tickets.values() if not t.consumed]
    assert len(fresh) == 1 and fresh[0].ticket_id != old["ticket_id"]
    assert fresh[0].user_id == USER and fresh[0].task_ref is None
    assert results == [_pending_text(fresh[0].ticket_id)]
    assert [f["ticket_id"] for f in frames if f["type"] == se.FRAME_APPROVAL_REQUEST] == (
        [fresh[0].ticket_id] if entrypoint == "stream" else [])
    executor.assert_not_called()


def test_task_approval_does_not_consult_or_consume_ordinary_chat_fuse(monkeypatch):
    approval.fuse_round(USER, TOOL)
    monkeypatch.setattr(task_approval, "is_available", lambda _info: True)
    task = Task(goal="测试独立后台任务", user_id=USER)
    task.request_id = "test-request"
    task.attempt_id = "test-attempt"
    with pytest.raises(task_approval.ApprovalNeeded) as need:
        task_approval.check_tool(task, TOOL, ARGS)
    assert need.value.tool_name == TOOL and need.value.arguments == ARGS
    # Eligibility signals a task-specific stop; it does not mint any chat ticket.
    assert not approval._tickets
