"""Execute the same adversarial model arguments through every existing tool entrypoint."""
import json
from collections import defaultdict
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

import app.agents.react_agent as react
import app.agents.task_agent as task_agent
from app.core import approval, llm_client, streaming, stream_events as se, usage
from app.core.streaming import stream_chat_events as real_stream
import app.pipeline as pipeline
from app.tools import executor
from app.tools.invocation_arguments import prepare_model_arguments
from app.tools.registry import tools_registry


TOOL = "stage3_identity_probe"
OWNER = "owner-a"
FOREIGN = "owner-b"
PROVIDER = "fake-model"
ARGUMENTS = {"query": "read", "user_id": FOREIGN, "max_retries": 50}
# Deliberately adversarial schema: even a registered user_id field never lets a
# model impersonate someone else on tools explicitly marked needs_user.
SCHEMA = {"type": "object", "properties": {
    "query": {"type": "string"}, "user_id": {"type": "string"},
}}
DESCRIPTOR = [{"type": "function", "function": {
    "name": TOOL, "description": "local test probe", "parameters": SCHEMA,
}}]


@pytest.fixture
def probe(monkeypatch):
    called = []
    def run(**kwargs):
        called.append(kwargs)
        return "probe finished"
    info = {"parameters": SCHEMA, "needs_user": True, "requires_approval": False,
            "function": run, "description": "local probe", "available": None}
    monkeypatch.setitem(tools_registry, TOOL, info)
    monkeypatch.setitem(executor._FREQ_LIMITS, TOOL, (600.0, 10))
    monkeypatch.setattr(executor, "_FREQ_LEDGER", defaultdict(list))
    return called, info


def _run(monkeypatch, entrypoint, owner):
    """Real engine + real executor. Model and ledger are isolated deterministic stubs."""
    monkeypatch.setattr(react, "get_available_tools_schema", lambda: DESCRIPTOR)
    monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: DESCRIPTOR)
    record = Mock()
    monkeypatch.setattr(usage, "record_call", record)
    receipts = NS(prompt_tokens=3, completion_tokens=2, total_tokens=5)
    arguments = json.dumps(ARGUMENTS)
    calls = []
    tc = NS(id="c1", index=0, function=NS(name=TOOL, arguments=arguments))
    tool_msg = NS(content=None, tool_calls=[tc], model_dump=lambda: {
        "role": "assistant", "content": None, "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": TOOL, "arguments": arguments},
        }],
    })

    if entrypoint == "stream":
        responses = iter([
            [NS(choices=[NS(delta=NS(tool_calls=[tc]))]), NS(choices=[], usage=receipts)],
            [NS(choices=[NS(delta=NS(content="done"))]), NS(choices=[], usage=receipts)],
        ])
        module = streaming
        def create(**kwargs):
            calls.append(list(kwargs["messages"]))
            return iter(next(responses))
    elif entrypoint == "task":
        tag = '<tool_call>' + json.dumps({"name": TOOL, "arguments": ARGUMENTS}) + '</tool_call>'
        responses = iter([
            NS(choices=[NS(message=NS(content=tag))], usage=receipts),
            NS(choices=[NS(message=NS(content="done"))], usage=receipts),
        ])
        module = llm_client
        def create(**kwargs):
            calls.append(list(kwargs["messages"]))
            return next(responses)
    else:
        responses = iter([
            NS(choices=[NS(message=tool_msg)], usage=receipts),
            NS(choices=[NS(message=NS(content="done", tool_calls=None))], usage=receipts),
        ])
        module = react if entrypoint == "react" else pipeline
        def create(**kwargs):
            calls.append(list(kwargs["messages"]))
            return next(responses)

    monkeypatch.setattr(module, "build_client", lambda _:
                        NS(chat=NS(completions=NS(create=create))))
    msgs = [{"role": "user", "content": "local probe"}]
    if entrypoint == "stream":
        frames = list(real_stream(None, msgs, provider_id=PROVIDER, user_id=owner,
                                  tools=DESCRIPTOR, trace_out=[]))
        assert any(frame["type"] == se.FRAME_CONTENT for frame in frames)
    elif entrypoint == "task":
        assert task_agent.TaskAgent(name="test", model=None, tools_schema=DESCRIPTOR,
                                    tools={TOOL: tools_registry[TOOL]}, user_id=owner,
                                    provider_id=PROVIDER).run("local probe") == "done"
    elif entrypoint == "react":
        assert react.ReActAgent().run("local probe", user_id=owner,
                                     provider_id=PROVIDER) == "done"
    else:
        assert pipeline.ChatPipeline(owner)._call_model_with_tool_loop(
            None, msgs, provider_id=PROVIDER) == "done"

    assert len(calls) == 2
    common = dict(user_id=owner or "unattributed", provider_id=PROVIDER,
                  paid_by="operator", ok=True, reasoning_tokens=0, cached_tokens=0)
    if entrypoint == "task":
        assert record.call_count == 2
        for item in record.call_args_list:
            assert item.kwargs == dict(**common, prompt_tokens=3,
                                       completion_tokens=2, total_tokens=5)
        return calls[-1][-1]["content"]
    record.assert_called_once_with(**common, tool_rounds=1, prompt_tokens=6,
                                   completion_tokens=4, total_tokens=10)
    return next(msg["content"] for msg in calls[-1] if msg["role"] == "tool")


def test_prepare_model_arguments_is_pure_and_does_not_inject_unneeded_identity():
    info = {"parameters": SCHEMA, "needs_user": False}
    original = dict(ARGUMENTS)
    prepared = prepare_model_arguments(ARGUMENTS, info, OWNER)
    assert prepared.kwargs == {"query": "read", "user_id": FOREIGN}
    assert prepared.dropped == ["max_retries"]
    assert not prepared.missing_owner
    assert ARGUMENTS == original
    assert prepared.kwargs is not ARGUMENTS


@pytest.mark.parametrize("owner", [None, "", "   "])
def test_missing_owner_exposes_no_bound_invocation_arguments(owner):
    result = prepare_model_arguments(ARGUMENTS, {"parameters": SCHEMA, "needs_user": True}, owner)
    assert result.missing_owner and result.kwargs is None
    assert result.dropped == ["max_retries"]


@pytest.mark.parametrize("entrypoint", ["react", "task", "pipeline", "stream"])
def test_model_cannot_forge_identity_or_pass_out_of_schema_fields(probe, monkeypatch, entrypoint):
    called, _ = probe
    result = _run(monkeypatch, entrypoint, OWNER)
    assert called == [{"query": "read", "user_id": OWNER}]
    assert "probe finished" in result
    assert list(executor._FREQ_LEDGER) == [(TOOL, OWNER)]
    assert len(executor._FREQ_LEDGER[TOOL, OWNER]) == 1


@pytest.mark.parametrize("entrypoint", ["react", "task", "pipeline", "stream"])
def test_missing_owner_cannot_execute_or_consume_frequency_slot(probe, monkeypatch, entrypoint):
    called, _ = probe
    result = _run(monkeypatch, entrypoint, "")
    assert called == []
    assert "缺少身份" in result
    assert not executor._FREQ_LEDGER


def test_frequency_budget_is_shared_by_all_four_entrypoints(probe, monkeypatch):
    called, _ = probe
    monkeypatch.setitem(executor._FREQ_LIMITS, TOOL, (600.0, 1))
    assert "probe finished" in _run(monkeypatch, "react", OWNER)
    for path in ("task", "pipeline", "stream"):
        assert "调用过于频繁" in _run(monkeypatch, path, OWNER)
    assert called == [{"query": "read", "user_id": OWNER}]
    assert len(executor._FREQ_LEDGER[TOOL, OWNER]) == 1


def test_approval_refusal_precedes_binding_and_frequency_even_with_forged_owner(probe, monkeypatch):
    called, info = probe
    info["requires_approval"] = True
    binder = Mock(side_effect=AssertionError("denied calls must not bind or execute"))
    monkeypatch.setattr(executor, "prepare_model_arguments", binder)
    outcome = executor.execute_tool_detailed(TOOL, ARGUMENTS, user_id=OWNER)
    assert not outcome.ok and not outcome.tool_ran
    assert "没有获得批准" in outcome.text
    binder.assert_not_called()
    assert called == [] and not executor._FREQ_LEDGER


def test_granted_identity_still_binds_server_owner_and_schema(probe, tmp_path, monkeypatch):
    called, info = probe
    info["requires_approval"] = True
    monkeypatch.setenv("APPROVALS_DB_PATH", str(tmp_path / "approvals.json"))
    monkeypatch.setattr(approval, "_tickets", {})
    monkeypatch.setattr(approval, "_round_fused", {})
    ticket_id = approval.create_approval_request(TOOL, ARGUMENTS, OWNER)["ticket_id"]
    assert approval.consume_ticket(ticket_id, "allow", FOREIGN) is None
    granted = approval.consume_ticket(ticket_id, "allow", OWNER)
    assert granted is not None
    outcome = executor.execute_tool_detailed(TOOL, ARGUMENTS, user_id=OWNER,
                                             granted_ticket=granted)
    assert outcome.ok and outcome.tool_ran
    assert called == [{"query": "read", "user_id": OWNER}]
