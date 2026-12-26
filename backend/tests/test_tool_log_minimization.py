"""Synthetic sentinels exercise real tool loops; user-visible data is not a log."""
from contextlib import nullcontext
import json
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from app import pipeline
from app.agents import react_agent, task_agent, orchestrator
from app.core import streaming, stream_events as se
from app.tools import executor, registry

# These are deliberately ordinary, unregistered strings, not API-key patterns.
# The output-wide provider-word redactor cannot make these tests green.
TASK = "SYNTHETIC_PRIVATE_TASK_Z7"
ARGS = "SYNTHETIC_PRIVATE_ARGUMENT_Z7"
KEY = "SYNTHETIC_PRIVATE_KEY_NAME_Z7"
RESULT = "SYNTHETIC_PRIVATE_RESULT_Z7"
ERROR = "SYNTHETIC_PRIVATE_EXCEPTION_Z7"
TOOL = "SYNTHETIC_PRIVATE_TOOL_NAME_Z7"
AGENT = "SYNTHETIC_PRIVATE_AGENT_NAME_Z7"
OWNER = "SYNTHETIC_PRIVATE_OWNER_Z7"
CONTEXT = "SYNTHETIC_PRIVATE_CONTEXT_Z7"
CALL = "SYNTHETIC_PRIVATE_CALL_ID_Z7"
MARKERS = (TASK, ARGS, KEY, RESULT, ERROR, TOOL, AGENT, OWNER, CONTEXT, CALL)
PAYLOAD = {"value": ARGS + "\nnot a log line", KEY: {"secret": ARGS}}
PROVIDER = {"id": "fixture-provider", "model": "fixture-model", "paid_by": "operator"}
SCHEMA = [{"type": "function", "function": {"name": TOOL,
           "description": "synthetic tool", "parameters": {"type": "object"}}}]
REAL_STREAM = streaming.stream_chat_events


def _assert_private(capsys):
    out = capsys.readouterr()
    captured = out.out + out.err
    for marker in MARKERS:
        assert marker not in captured, f"plain marker leaked to diagnostic sink: {marker}"
    assert "not a log line" not in captured
    return captured


def _native_tool(arguments=PAYLOAD):
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    tc = NS(id=CALL, function=NS(name=TOOL, arguments=raw))
    msg = NS(content=None, tool_calls=[tc], model_dump=lambda: {
        "role": "assistant", "content": None,
        "tool_calls": [{"id": tc.id, "type": "function",
                        "function": {"name": TOOL, "arguments": raw}}],
    })
    return NS(choices=[NS(message=msg)], usage=None)


def _final():
    return NS(choices=[NS(message=NS(content="final answer", tool_calls=None))], usage=None)


def _stream_tool(arguments=PAYLOAD):
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    tc = NS(id=CALL, index=0, function=NS(name=TOOL, arguments=raw))
    return iter([NS(choices=[NS(delta=NS(tool_calls=[tc]))])])


def _stream_final():
    return iter([NS(choices=[NS(delta=NS(content="final answer"))])])


def _setup(monkeypatch, module, responses):
    seen = []
    it = iter(responses)

    def create(**kwargs):
        seen.append([dict(msg) for msg in kwargs["messages"]])
        response = next(it)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(module, "resolve_call_provider", lambda *_a, **_k: PROVIDER)
    monkeypatch.setattr(module, "require_current_route", lambda *_a, **_k: None)
    monkeypatch.setattr(module, "thinking_kwargs_for", lambda *_a, **_k: {})
    monkeypatch.setattr(module, "build_client", lambda *_:
                        NS(chat=NS(completions=NS(create=create))))
    monkeypatch.setattr(module.usage, "record_call", Mock())
    return seen


def _outcome(*, ok=True, suspended=False, text=RESULT):
    return executor.ToolOutcome(text=text, ok=ok, artifacts=None,
                                truncated=False, elapsed_ms=3,
                                suspended=suspended, tool_ran=True)


@pytest.mark.parametrize("rich", [False, True])
def test_pipeline_keeps_tool_result_and_trace_without_logging_payload(monkeypatch, capsys, rich):
    seen = _setup(monkeypatch, pipeline, [_native_tool(), _final()])
    monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: SCHEMA)
    monkeypatch.setattr(pipeline.approval, "prepare_chat_approval", lambda *_: None)
    execute = Mock(return_value=_outcome())
    monkeypatch.setattr(pipeline, "execute_tool_detailed", execute)
    runner = pipeline.ChatPipeline(OWNER)
    capsys.readouterr()
    trace = [] if rich else None
    reply = runner._call_model_with_tool_loop(None, [{"role": "user", "content": TASK}],
                                              provider_id="fixture-provider", trace_out=trace)
    assert reply == "final answer"
    execute.assert_called_once_with(TOOL, PAYLOAD, user_id=OWNER)
    assert any(m.get("role") == "tool" and m.get("content") == RESULT for m in seen[-1])
    if rich:
        assert trace and RESULT in json.dumps(trace, ensure_ascii=False)
    capture = _assert_private(capsys)
    assert "[Pipeline]" in capture and "tool_dispatch" in capture and "succeeded" in capture


@pytest.mark.parametrize("arguments", [PAYLOAD, ARGS + " invalid json"])
def test_stream_frames_and_model_feedback_remain_scoped_not_stdout(monkeypatch, capsys, arguments):
    seen = _setup(monkeypatch, streaming, [_stream_tool(arguments), _stream_final()])
    monkeypatch.setattr(streaming.approval, "prepare_chat_approval", lambda *_: None)
    execute = Mock(return_value=_outcome())
    # _run_tool_detailed keeps its real malformed-JSON rejection behavior.
    monkeypatch.setattr(streaming, "execute_tool_detailed", execute)
    capsys.readouterr()
    trace = []
    frames = list(REAL_STREAM(None, [{"role": "user", "content": TASK}],
                   provider_id="fixture-provider", user_id=OWNER, tools=SCHEMA, trace_out=trace))
    assert any(f.get("type") == se.FRAME_CONTENT and "final answer" in f.get("text", "") for f in frames)
    assert any(f.get("type") == se.FRAME_TOOL_CALL for f in frames)
    assert ARGS in json.dumps(frames, ensure_ascii=False)
    assert any(m.get("role") == "tool" for m in seen[-1])
    if isinstance(arguments, dict):
        execute.assert_called_once_with(TOOL, PAYLOAD, user_id=OWNER)
        assert RESULT in json.dumps(frames, ensure_ascii=False)
    else:
        execute.assert_not_called()
    capture = _assert_private(capsys)
    assert "[Stream]" in capture and "tool_" in capture


@pytest.mark.parametrize("verbose", [True, False])
def test_task_agent_keeps_exact_model_input_and_result(monkeypatch, capsys, verbose):
    task_call = "<tool_call>" + json.dumps({"name": TOOL, "arguments": PAYLOAD}) + "</tool_call>"
    responses = iter([task_call, "final answer"])
    seen = []
    monkeypatch.setattr(task_agent, "bind_provider", lambda *_: nullcontext())
    monkeypatch.setattr(task_agent, "get_llm_response",
        lambda _model, messages, **_kw: (seen.append([dict(m) for m in messages]), next(responses))[1])
    execute = Mock(return_value=_outcome())
    monkeypatch.setattr(task_agent, "execute_tool_detailed", execute)
    agent = task_agent.TaskAgent(name=AGENT, model=None, tools_schema=[], tools={},
                                 user_id=OWNER, provider_id="fixture-provider")
    agent.verbose = verbose
    capsys.readouterr()
    assert agent.run(TASK) == "final answer"
    execute.assert_called_once_with(TOOL, PAYLOAD, user_id=OWNER)
    assert TASK in json.dumps(seen[0], ensure_ascii=False)
    assert RESULT in json.dumps(seen[-1], ensure_ascii=False)
    capture = _assert_private(capsys)
    if verbose:
        assert "[TaskAgent]" in capture and "tool_dispatch" in capture and "succeeded" in capture
    else:
        assert "[TaskAgent]" not in capture


@pytest.mark.parametrize("mode", ["success", "tool_exception", "llm_exception", "guard"])
def test_react_verbose_does_not_log_task_arguments_result_or_errors(monkeypatch, capsys, mode):
    responses = ([RuntimeError(ERROR)] if mode == "llm_exception" else
                 [_native_tool(), _final()])
    seen = _setup(monkeypatch, react_agent, responses)
    monkeypatch.setattr(react_agent, "get_available_tools_schema", lambda: SCHEMA)
    execute = Mock(side_effect=RuntimeError(ERROR) if mode == "tool_exception" else None,
                   return_value=_outcome())
    monkeypatch.setattr(react_agent, "execute_tool_detailed", execute)
    if mode == "guard":
        monkeypatch.setattr(react_agent.RoundGuard, "check", lambda *_: ERROR)
    capsys.readouterr()
    reply = react_agent.ReActAgent(verbose=True).run(
        TASK, context=[{"role": "user", "content": CONTEXT}],
        provider_id="fixture-provider", user_id=OWNER)
    if mode == "llm_exception":
        assert ERROR in reply
        execute.assert_not_called()
    else:
        assert reply == "final answer"
        if mode == "guard":
            execute.assert_not_called()
        else:
            execute.assert_called_once_with(TOOL, PAYLOAD, user_id=OWNER)
        expected = RESULT if mode == "success" else ERROR
        assert expected in json.dumps(seen[-1], ensure_ascii=False)
    capture = _assert_private(capsys)
    assert "[ReActAgent]" in capture and "started" in capture
    if mode == "llm_exception":
        assert "model_error" in capture
    elif mode == "tool_exception":
        assert "tool_error" in capture
    elif mode == "guard":
        assert "tool_blocked" in capture


def test_executor_minimizes_excess_parameter_names_and_clipped_output(monkeypatch, capsys):
    seen = []

    def call(value, user_id=None):
        seen.append((value, user_id))
        return RESULT * 1000

    monkeypatch.setitem(registry.tools_registry, TOOL, {
        "function": call, "description": "fixture", "parameters": {"type": "object",
            "properties": {"value": {"type": "string"}}},
        "needs_user": True, "requires_approval": False, "available": None,
    })
    capsys.readouterr()
    result = executor.execute_tool_detailed(TOOL, {**PAYLOAD, "user_id": "spoofed"}, user_id=OWNER)
    assert seen == [(PAYLOAD["value"], OWNER)]
    assert result.ok and result.truncated and RESULT in result.text
    assert len(result.text) <= executor.TOOL_OUTPUT_BUDGET
    capture = _assert_private(capsys)
    assert "[Tools]" in capture and "arguments_dropped" in capture and "output_truncated" in capture


def test_orchestrator_planning_error_response_unchanged_but_log_omits_exception(monkeypatch, capsys):
    runner = orchestrator.Orchestrator()
    monkeypatch.setattr(orchestrator, "bind_provider", lambda *_a, **_k: nullcontext())
    monkeypatch.setattr(runner.planner, "plan", Mock(side_effect=RuntimeError(ERROR)))
    capsys.readouterr()
    answer = runner.run(TASK, user_id=OWNER, provider_id="fixture-provider")
    assert answer["status"] == "failed" and answer["goal"] == TASK
    assert ERROR in answer["error"]
    capture = _assert_private(capsys)
    assert "[Orchestrator]" in capture and "planning_error" in capture


@pytest.mark.parametrize("entrypoint", ["pipeline", "stream"])
@pytest.mark.parametrize("gate", ["guard", "approval"])
def test_guard_and_approval_still_preclude_dispatch_and_keep_owner_visible_reason(
        monkeypatch, capsys, entrypoint, gate):
    module = pipeline if entrypoint == "pipeline" else streaming
    responses = ([_native_tool(), _final()] if entrypoint == "pipeline" else
                 [_stream_tool(), _stream_final()])
    seen = _setup(monkeypatch, module, responses)
    monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: SCHEMA)
    execute = Mock(return_value=_outcome())
    monkeypatch.setattr(module, "execute_tool_detailed", execute)
    approval = Mock(return_value=NS(message=ERROR, request=None) if gate == "approval" else None)
    monkeypatch.setattr(module.approval, "prepare_chat_approval", approval)
    if gate == "guard":
        monkeypatch.setattr(module.RoundGuard, "check", lambda *_: ERROR)
    capsys.readouterr()
    trace = []
    messages = [{"role": "user", "content": TASK}]
    if entrypoint == "pipeline":
        assert pipeline.ChatPipeline(OWNER)._call_model_with_tool_loop(
            None, messages, provider_id="fixture-provider", trace_out=trace) == "final answer"
    else:
        frames = list(REAL_STREAM(None, messages, provider_id="fixture-provider",
                                   user_id=OWNER, tools=SCHEMA, trace_out=trace))
        assert ERROR in json.dumps(frames, ensure_ascii=False)
    execute.assert_not_called()
    if gate == "guard":
        approval.assert_not_called()
    else:
        approval.assert_called_once_with(TOOL, PAYLOAD, OWNER)
    assert ERROR in json.dumps(seen[-1], ensure_ascii=False)
    assert ERROR in json.dumps(trace, ensure_ascii=False)
    captured = _assert_private(capsys)
    assert ("tool_blocked" if gate == "guard" else "approval_blocked") in captured
    assert "tool_dispatch" not in captured


@pytest.mark.parametrize("mode", ["guard", "executor_exception", "suspended"])
def test_task_verbose_guards_and_suspension_preserve_existing_control_flow(monkeypatch, capsys, mode):
    task_call = "<tool_call>" + json.dumps({"name": TOOL, "arguments": PAYLOAD}) + "</tool_call>"
    responses = iter([task_call, "final answer"])
    seen = []
    monkeypatch.setattr(task_agent, "bind_provider", lambda *_: nullcontext())
    monkeypatch.setattr(task_agent, "get_llm_response",
        lambda _model, messages, **_kw: (seen.append([dict(m) for m in messages]), next(responses))[1])
    suspension = {"prompt": ERROR, "state": {"owner_only": RESULT}, "can_resume": True}
    execute = Mock(side_effect=RuntimeError(ERROR) if mode == "executor_exception" else None,
         return_value=_outcome(ok=False, suspended=mode == "suspended")._replace(suspension=suspension))
    monkeypatch.setattr(task_agent, "execute_tool_detailed", execute)
    if mode == "guard":
        monkeypatch.setattr(task_agent.RoundGuard, "check", lambda *_: ERROR)
    agent = task_agent.TaskAgent(name=AGENT, model=None, tools_schema=[], tools={},
                                user_id=OWNER, provider_id="fixture-provider")
    agent.verbose = True
    capsys.readouterr()
    if mode == "suspended":
        with pytest.raises(task_agent.TaskNeedsUser) as raised:
            agent.run(TASK)
        assert raised.value.question == ERROR and raised.value.suspension == suspension
        assert raised.value.can_resume
        assert len(seen) == 1
    else:
        assert agent.run(TASK) == "final answer"
        assert ERROR in json.dumps(seen[-1], ensure_ascii=False)
    if mode == "guard":
        execute.assert_not_called()
    else:
        execute.assert_called_once_with(TOOL, PAYLOAD, user_id=OWNER)
    captured = _assert_private(capsys)
    expected = {"guard": "tool_blocked", "executor_exception": "tool_error",
                "suspended": "outcome=suspended"}
    assert expected[mode] in captured


def test_orchestrator_task_failure_retains_result_and_owner(monkeypatch, capsys):
    runner = orchestrator.Orchestrator()
    monkeypatch.setattr(orchestrator, "bind_provider", lambda *_a, **_k: nullcontext())
    monkeypatch.setattr(runner.planner, "plan", Mock(return_value=[TASK]))
    execute = Mock(side_effect=RuntimeError(ERROR))
    monkeypatch.setattr(runner.executor, "execute_task", execute)
    capsys.readouterr()
    response = runner.run(TASK, user_id=OWNER, provider_id="fixture-provider")
    assert response["status"] == "failed" and ERROR in response["error"]
    execute.assert_called_once_with(TASK, user_id=OWNER, provider_id="fixture-provider")
    task = orchestrator.task_store[response["task_id"]]
    assert task.user_id == OWNER and ERROR in task.error
    captured = _assert_private(capsys)
    assert "[Orchestrator]" in captured and "task_error" in captured


def test_executor_config_log_never_exposes_dynamic_tool_or_exception(monkeypatch, capsys):
    monkeypatch.setattr(executor, "suspend_config_gaps", Mock(side_effect=RuntimeError(ERROR)))
    assert executor.suspend_ready_for_model(TOOL) is True
    captured = _assert_private(capsys)
    assert "suspension_config_error" in captured
    monkeypatch.setattr(executor, "suspend_config_gaps",
                        Mock(return_value=[executor.GAP_NO_FREQ_TIER]))
    monkeypatch.setattr(executor, "_gap_reports", set())
    assert executor.suspend_ready_for_model(TOOL) is False
    assert executor.suspend_ready_for_model(TOOL) is False
    captured = _assert_private(capsys)
    assert captured.count("suspension_config_missing") == 1


def test_fixed_diagnostic_schema_and_unsafe_stdout_do_not_stringify_untrusted_values(monkeypatch, capsys):
    from app.core.flow_diagnostics import flow_log

    class UnprintableError(Exception):
        def __str__(self):
            raise AssertionError("must not stringify exception")

    class Unprintable:
        def __str__(self):
            raise AssertionError("must not stringify arbitrary object")

    custom = type(ERROR, (UnprintableError,), {})
    # Unknown events/channels cannot become a free-form logging channel.
    flow_log("pipeline", ARGS)
    flow_log(TASK, "tool_dispatch")
    flow_log("pipeline", "tool_dispatch", tool=TOOL, outcome=RESULT,
             round_no=OWNER, duration=Unprintable(), error=custom())
    flow_log("react", "tool_dispatch", tool=Unprintable(), count=10**20)
    flow_log("executor", "output_truncated", tool="calculator", limit=4000)
    captured = _assert_private(capsys)
    assert captured.splitlines() == [
        "[Pipeline] event=tool_dispatch tool=other error_kind=other",
        "[ReActAgent] event=tool_dispatch tool=other",
        "[Tools] event=output_truncated tool=calculator limit=4000",
    ]
    # Diagnose an outage without making the real tool loop pay twice/abort.
    seen = _setup(monkeypatch, pipeline, [_native_tool(), _final()])
    monkeypatch.setattr(pipeline, "get_available_tools_schema", lambda: SCHEMA)
    monkeypatch.setattr(pipeline.approval, "prepare_chat_approval", lambda *_: None)
    execute = Mock(return_value=_outcome())
    monkeypatch.setattr(pipeline, "execute_tool_detailed", execute)

    def closed(*_a, **_kw):
        raise BrokenPipeError(ERROR)

    with monkeypatch.context() as mp:
        mp.setattr("builtins.print", closed)
        assert pipeline.ChatPipeline(OWNER)._call_model_with_tool_loop(
            None, [{"role": "user", "content": TASK}], provider_id="fixture-provider") == "final answer"
    execute.assert_called_once_with(TOOL, PAYLOAD, user_id=OWNER)
    assert any(m.get("role") == "tool" and m.get("content") == RESULT for m in seen[-1])


def test_two_owner_calls_never_emit_owner_keys_and_preserve_context(monkeypatch, capsys):
    other = "SYNTHETIC_PRIVATE_SECOND_OWNER_Z7"
    seen = []

    def tool(user_id=None):
        seen.append(user_id)
        return f"{RESULT}: {user_id}"

    monkeypatch.setitem(registry.tools_registry, TOOL, {
        "function": tool, "description": "fixture", "parameters": {"type": "object", "properties": {}},
        "needs_user": True, "requires_approval": False, "available": None,
    })
    capsys.readouterr()
    first = executor.execute_tool_detailed(TOOL, {"user_id": other, KEY: ARGS}, user_id=OWNER)
    second = executor.execute_tool_detailed(TOOL, {"user_id": OWNER, KEY: ARGS}, user_id=other)
    assert first.ok and second.ok and seen == [OWNER, other]
    assert OWNER in first.text and other not in first.text
    assert other in second.text and OWNER not in second.text
    captured = _assert_private(capsys)
    assert other not in captured
    assert captured.count("arguments_dropped") == 2
