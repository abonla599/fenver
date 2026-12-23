"""Shared model-usage projection: preserve per-path ledger and stop semantics."""
from threading import Event
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from app.agents.react_agent import ReActAgent
from app.agents.task_agent import TaskAgent
from app.core import llm_client, streaming, usage
from app.core.model_usage import add_usage, empty_usage, set_usage
# conftest replaces this module attribute for endpoint tests; retain the real generator.
from app.core.streaming import stream_chat_events as real_stream
import app.agents.react_agent as react
import app.pipeline as pipeline


def upstream_usage(prompt=11, completion=3, total=14, reasoning=2, cached=4):
    return NS(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total,
              completion_tokens_details=NS(reasoning_tokens=reasoning),
              prompt_tokens_details=NS(cached_tokens=cached))


EXPECTED = dict(prompt_tokens=11, completion_tokens=3, total_tokens=14,
                reasoning_tokens=2, cached_tokens=4)


@pytest.fixture(autouse=True)
def _fixed_tool_schema(monkeypatch):
    # Keep model and ledger parity tests independent of real provider/tool availability.
    schema = [{"type": "function", "function": {
        "name": "calculator", "description": "calculator",
        "parameters": {"type": "object", "properties": {
            "expression": {"type": "string"},
        }},
    }}]
    monkeypatch.setattr(react, "get_available_tools_schema", lambda: schema)
    monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: schema)


def test_once_vs_accumulating_usage_and_request_isolation():
    one, many = empty_usage(), empty_usage()
    add_usage(many, upstream_usage())
    add_usage(many, upstream_usage())
    assert many == {k: v * 2 for k, v in EXPECTED.items()}
    assert one == {k: 0 for k in EXPECTED}
    set_usage(one, upstream_usage())
    set_usage(one, upstream_usage())
    assert one == EXPECTED


@pytest.mark.parametrize("update", [set_usage, add_usage])
def test_missing_usage_is_a_noop_and_missing_fields_zero_without_estimating_total(update):
    billed = empty_usage()
    update(billed, None)
    assert billed == {k: 0 for k in EXPECTED}
    update(billed, NS(prompt_tokens=17, completion_tokens=None,
                      completion_tokens_details=None,
                      prompt_tokens_details=NS(cached_tokens=None),
                      prompt_cache_hit_tokens=99))
    assert billed == dict(prompt_tokens=17, completion_tokens=0, total_tokens=0,
                          reasoning_tokens=0, cached_tokens=0)


@pytest.mark.parametrize("update", [set_usage, add_usage])
def test_projection_error_preserves_earlier_fields_for_finally_ledger(update):
    class BrokenUsage:
        prompt_tokens = 17
        completion_tokens = 5
        total_tokens = 22

        @property
        def completion_tokens_details(self):
            raise ValueError("broken optional details")

    billed = empty_usage()
    with pytest.raises(ValueError, match="broken optional details"):
        update(billed, BrokenUsage())
    assert billed == dict(prompt_tokens=17, completion_tokens=5, total_tokens=22,
                          reasoning_tokens=0, cached_tokens=0)


def _client(create):
    return NS(chat=NS(completions=NS(create=create)))


def _final_response(receipt):
    return NS(usage=receipt, choices=[NS(message=NS(content="好", tool_calls=None))])


def _model_stub(monkeypatch, module, create):
    create_spy = Mock(side_effect=create)
    monkeypatch.setattr(module, "build_client", lambda *a, **kw: _client(create_spy))
    return create_spy


def _ledger_spy(monkeypatch):
    record = Mock()
    monkeypatch.setattr(usage, "record_call", record)
    return record


@pytest.mark.parametrize("entrypoint", ["react", "task", "pipeline", "stream"])
@pytest.mark.parametrize("receipt", [upstream_usage(), None], ids=["vendor", "unknown"])
def test_entrypoints_charge_same_receipt_with_original_owner_and_provider(
        monkeypatch, entrypoint, receipt):
    record = _ledger_spy(monkeypatch)
    user = "isolated-user"
    provider_id = "fake-model"
    kwargs = {"provider_id": provider_id, "user_id": user}
    msgs = [{"role": "user", "content": "hi"}]
    expected = EXPECTED if receipt is not None else {k: 0 for k in EXPECTED}

    if entrypoint == "react":
        create = _model_stub(monkeypatch, react, lambda **kw: _final_response(receipt))
        assert ReActAgent().run("hi", **kwargs) == "好"
    elif entrypoint == "task":
        create = _model_stub(monkeypatch, llm_client, lambda **kw: _final_response(receipt))
        progress = Mock()
        monkeypatch.setattr(llm_client.task_progress, "record_model_call", progress)
        assert TaskAgent(name="test", model=None, tools_schema=[], tools={}, **kwargs).run("hi") == "好"
        progress.assert_called_once()
        assert progress.call_args.args[0]["id"] == provider_id
        assert progress.call_args.args[1] == expected
    elif entrypoint == "pipeline":
        create = _model_stub(monkeypatch, pipeline, lambda **kw: _final_response(receipt))
        assert pipeline.ChatPipeline(user_id=user)._call_model_with_tool_loop(
            None, msgs, provider_id=provider_id) == "好"
    else:
        def chunks(**kw):
            return iter([NS(choices=[NS(delta=NS(content="好"))]),
                         NS(choices=[], usage=receipt)])
        create = _model_stub(monkeypatch, streaming, chunks)
        usage_out = {}
        frames = list(real_stream(None, msgs, usage_out=usage_out, **kwargs))
        assert any(frame.get("type") == "content" for frame in frames)
        assert usage_out == expected

    create.assert_called_once()
    record.assert_called_once()
    expected_record = dict(user_id=user, provider_id=provider_id, paid_by="operator",
                           ok=True, **expected)
    if entrypoint != "task":
        expected_record["tool_rounds"] = 0
    assert record.call_args.kwargs == expected_record


def test_stream_accumulates_already_received_usage_before_cancellation(monkeypatch):
    record = _ledger_spy(monkeypatch)
    cancel = Event()

    def chunks(**kw):
        def gen():
            yield NS(choices=[], usage=upstream_usage())
            yield NS(choices=[], usage=upstream_usage())
            cancel.set()
            # Cancellation is checked before the next chunk is consumed.
            yield NS(choices=[], usage=upstream_usage(prompt=999))
        return gen()

    create = _model_stub(monkeypatch, streaming, chunks)
    usage_out = {}
    with pytest.raises(streaming.StreamCancelled):
        list(real_stream(None, [{"role": "user", "content": "hi"}],
                         user_id="owner", provider_id="fake-model",
                         cancel_event=cancel, usage_out=usage_out))
    create.assert_called_once()
    expected = {k: v * 2 for k, v in EXPECTED.items()}
    record.assert_called_once_with(user_id="owner", provider_id="fake-model",
                                   paid_by="operator", tool_rounds=0, ok=False,
                                   **expected)
    assert usage_out == expected


@pytest.mark.parametrize("entrypoint", ["react", "task", "pipeline", "stream"])
def test_two_model_rounds_around_one_tool_keep_owner_and_charge_existing_rounds(
        monkeypatch, entrypoint):
    from app.tools.executor import ToolOutcome
    import app.agents.task_agent as task_agent

    record = _ledger_spy(monkeypatch)
    user, provider_id = "tool-owner", "fake-model"
    args = {"expression": "1+1"}
    arguments = '{"expression":"1+1"}'
    tool_call = NS(id="c1", index=0,
                   function=NS(name="calculator", arguments=arguments))
    tool_message = NS(content=None, tool_calls=[tool_call],
                      model_dump=lambda: {
                          "role": "assistant", "content": None, "tool_calls": [{
                              "id": "c1", "type": "function",
                              "function": {"name": "calculator", "arguments": arguments},
                          }],
                      })
    outcome = ToolOutcome(text="✓ 2", ok=True, artifacts=None,
                          truncated=False, elapsed_ms=1, tool_ran=True)
    executor = Mock(return_value=outcome)
    kwargs = dict(provider_id=provider_id, user_id=user)
    msgs = [{"role": "user", "content": "算 1+1"}]

    if entrypoint == "task":
        monkeypatch.setattr(task_agent, "execute_tool_detailed", executor)
        # Legacy TaskAgent uses one separately billed llm_client call per step.
        first = _final_response(upstream_usage())
        first.choices[0].message.content = (
            '<tool_call>{"name":"calculator","arguments":' + arguments + '}</tool_call>')
        replies = iter([first, _final_response(upstream_usage())])
        create = _model_stub(monkeypatch, llm_client, lambda **kw: next(replies))
        assert TaskAgent(name="test", model=None, tools_schema=[], tools={}, **kwargs).run(
            "算 1+1") == "好"
    elif entrypoint == "stream":
        monkeypatch.setattr(streaming, "execute_tool_detailed", executor)
        responses = iter([
            [NS(choices=[NS(delta=NS(tool_calls=[tool_call]))]),
             NS(choices=[], usage=upstream_usage())],
            [NS(choices=[NS(delta=NS(content="好"))]),
             NS(choices=[], usage=upstream_usage())],
        ])
        create = _model_stub(monkeypatch, streaming, lambda **kw: iter(next(responses)))
        frames = list(real_stream(None, msgs, tools=[{"type": "function"}], **kwargs))
        assert any(frame.get("type") == "content" for frame in frames)
    else:
        module = react if entrypoint == "react" else pipeline
        monkeypatch.setattr(module, "execute_tool_detailed", executor)
        replies = iter([
            NS(choices=[NS(message=tool_message)], usage=upstream_usage()),
            _final_response(upstream_usage()),
        ])
        create = _model_stub(monkeypatch, module, lambda **kw: next(replies))
        if entrypoint == "react":
            assert ReActAgent().run("算 1+1", **kwargs) == "好"
        else:
            assert pipeline.ChatPipeline(user_id=user)._call_model_with_tool_loop(
                None, msgs, provider_id=provider_id) == "好"

    assert create.call_count == 2
    executor.assert_called_once_with("calculator", args, user_id=user)
    base = dict(user_id=user, provider_id=provider_id, paid_by="operator", ok=True)
    if entrypoint == "task":
        assert record.call_count == 2
        for call in record.call_args_list:
            assert call.kwargs == {**base, **EXPECTED}
    else:
        record.assert_called_once_with(
            **base, tool_rounds=1,
            **{k: v * 2 for k, v in EXPECTED.items()},
        )
