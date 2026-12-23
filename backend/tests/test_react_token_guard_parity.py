"""Receipt-driven tool token cap must behave the same on native chat, SSE and ReAct."""
import json
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

import app.agents.react_agent as react
import app.pipeline as pipeline
from app.core import streaming, stream_events as se, usage
from app.core.guardrails import MAX_ROUND_TOKENS
from app.core.streaming import stream_chat_events as real_stream
from app.tools.registry import tools_registry


OWNER = "guard-owner"
PROVIDER = "fake-model"
NAME = "stage42_token_guard_probe"
SCHEMA = {"type": "object", "properties": {"index": {"type": "integer"}}}
TOOLS = [{"type": "function", "function": {
    "name": NAME, "description": "isolated harmless test", "parameters": SCHEMA,
}}]


def _receipt(total):
    return NS(prompt_tokens=total - 1, completion_tokens=1, total_tokens=total)


def _tool_call(i):
    return NS(id=f"c{i}", index=0, function=NS(name=NAME,
              arguments=json.dumps({"index": i})))


def _native_tool_round(i, total):
    call = _tool_call(i)
    msg = NS(content=None, tool_calls=[call], model_dump=lambda: {
        "role": "assistant", "content": None, "tool_calls": [{
            "id": call.id, "type": "function",
            "function": {"name": NAME, "arguments": call.function.arguments},
        }],
    })
    return NS(usage=_receipt(total), choices=[NS(message=msg)])


def _stream_tool_round(i, total):
    return [NS(choices=[NS(delta=NS(tool_calls=[_tool_call(i)]))]),
            NS(choices=[], usage=_receipt(total))]


@pytest.mark.parametrize("entrypoint", ["pipeline", "stream", "react"])
@pytest.mark.parametrize("totals,executed", [
    ([MAX_ROUND_TOKENS - 1], [0]),
    ([MAX_ROUND_TOKENS], []),
    ([MAX_ROUND_TOKENS // 2, MAX_ROUND_TOKENS - MAX_ROUND_TOKENS // 2], [0]),
], ids=["below-cap", "exact-cap", "cumulative-cap"])
def test_upstream_tokens_stop_only_new_tool_calls_without_erasing_usage(
        monkeypatch, entrypoint, totals, executed):
    called = []

    def harmless_tool(index):
        called.append(index)
        return f"observed {index}"

    monkeypatch.setitem(tools_registry, NAME, {
        "function": harmless_tool, "description": "local probe", "parameters": SCHEMA,
        "needs_user": False, "requires_approval": False, "available": None,
    })
    monkeypatch.setattr(react, "get_available_tools_schema", lambda: TOOLS)
    monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: TOOLS)
    record = Mock()
    monkeypatch.setattr(usage, "record_call", record)
    calls = []
    final_usage = 7
    if entrypoint == "stream":
        rounds = [_stream_tool_round(i, amount) for i, amount in enumerate(totals)]
        rounds.append([NS(choices=[NS(delta=NS(content="final"))]),
                       NS(choices=[], usage=_receipt(final_usage))])
        module = streaming
    else:
        rounds = [_native_tool_round(i, amount) for i, amount in enumerate(totals)]
        rounds.append(NS(usage=_receipt(final_usage),
                         choices=[NS(message=NS(content="final", tool_calls=None))]))
        module = react if entrypoint == "react" else pipeline
    remaining = iter(rounds)

    def create(**kwargs):
        calls.append(list(kwargs["messages"]))
        response = next(remaining)
        return iter(response) if entrypoint == "stream" else response

    monkeypatch.setattr(module, "build_client", lambda _:
                        NS(chat=NS(completions=NS(create=create))))
    msgs = [{"role": "user", "content": "guard test"}]
    if entrypoint == "stream":
        frames = list(real_stream(None, msgs, provider_id=PROVIDER, user_id=OWNER,
                                  tools=TOOLS, trace_out=[]))
        assert any(f["type"] == se.FRAME_CONTENT for f in frames)
    elif entrypoint == "react":
        assert react.ReActAgent().run("guard test", provider_id=PROVIDER, user_id=OWNER) == "final"
    else:
        assert pipeline.ChatPipeline(OWNER)._call_model_with_tool_loop(
            None, msgs, provider_id=PROVIDER) == "final"

    assert len(calls) == len(totals) + 1
    total = sum(totals) + final_usage
    record.assert_called_once_with(
        user_id=OWNER, provider_id=PROVIDER, paid_by="operator",
        ok=True, tool_rounds=len(totals),
        prompt_tokens=total - len(calls), completion_tokens=len(calls),
        total_tokens=total, reasoning_tokens=0, cached_tokens=0,
    )
    # The actual function body, not a synthetic guard status, is the assertion.
    assert called == executed
    results = [msg["content"] for msg in calls[-1] if msg["role"] == "tool"]
    for i, result in enumerate(results):
        if i in executed:
            assert f"observed {i}" in result
        else:
            assert "本轮 token 已达上限" in result
