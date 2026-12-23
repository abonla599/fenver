"""ReAct's aggregate ledger includes model receipts from both loop and summary."""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from app.agents import react_agent


def receipt(prompt, completion):
    return NS(prompt_tokens=prompt, completion_tokens=completion,
              total_tokens=prompt + completion,
              completion_tokens_details=NS(reasoning_tokens=2),
              prompt_tokens_details=NS(cached_tokens=1))


def tool_response():
    return NS(
        usage=receipt(10, 5),
        choices=[NS(message=NS(
            content=None, tool_calls=[NS(id="call-1", function=NS(
                name="probe", arguments='{"value": 1}'))]))])


def reply_response():
    return NS(usage=receipt(20, 7),
              choices=[NS(message=NS(content="summary", tool_calls=None))])


def model_result(state):
    if state == "failure":
        return RuntimeError("upstream unavailable")
    if state == "malformed":
        return NS(usage=receipt(20, 7), choices=[])
    return reply_response()


@pytest.fixture
def harness(monkeypatch):
    create = Mock()
    provider = {"id": "provider-a", "model": "model-a", "paid_by": "user"}
    resolve = Mock(return_value=provider)
    monkeypatch.setattr(react_agent.store, "resolve", resolve)
    monkeypatch.setattr(react_agent, "build_client",
                        lambda _: NS(chat=NS(completions=NS(create=create))))
    monkeypatch.setattr(react_agent, "thinking_kwargs_for", lambda *_: {})
    execute = Mock(return_value=NS(text="observed", ok=True, suspended=False))
    monkeypatch.setattr(react_agent, "execute_tool_detailed", execute)
    ledger = Mock()
    monkeypatch.setattr(react_agent.usage, "record_call", ledger)
    monkeypatch.setattr(react_agent, "get_available_tools_schema", lambda: [{
        "type": "function", "function": {"name": "probe", "description": "probe",
                                       "parameters": {"type": "object"}}}])
    return NS(create=create, resolve=resolve, execute=execute, ledger=ledger)


@pytest.mark.parametrize("trigger", ["max_turns", "timeout_before", "timeout_after"])
@pytest.mark.parametrize("state", ["success", "failure", "malformed"])
def test_forced_summary_records_one_complete_run(monkeypatch, harness, trigger, state):
    has_tool_round = trigger != "timeout_before"
    effects = [tool_response()] if has_tool_round else []
    harness.create.side_effect = effects + [model_result(state)]
    clock = {"max_turns": [0, 0], "timeout_before": [0, 121],
             "timeout_after": [0, 0, 121]}[trigger]
    monkeypatch.setattr(react_agent, "time", NS(time=Mock(side_effect=clock)))
    agent = react_agent.ReActAgent(max_turns=1 if trigger == "max_turns" else 2)
    result = agent.run("test", user_id="owner-a", provider_id="provider-a")
    if trigger == "max_turns":
        assert result == ("summary" if state == "success" else
                          "抱歉，任务执行达到最大轮次限制，未能得出完整结论。")
    else:
        assert result.startswith("任务执行超时")
        assert result.endswith("summary") == (state == "success")
    count = 1 + int(has_tool_round)
    assert harness.create.call_count == count
    assert ("tools" in harness.create.call_args.kwargs) is False
    assert ("tool_choice" in harness.create.call_args.kwargs) is False
    if has_tool_round:
        harness.execute.assert_called_once_with("probe", {"value": 1}, user_id="owner-a")
    else:
        harness.execute.assert_not_called()
    harness.resolve.assert_called_once_with("provider-a", legacy_model=None, user_id="owner-a")
    received_summary = state != "failure"
    harness.ledger.assert_called_once_with(
        user_id="owner-a", provider_id="provider-a", paid_by="user",
        tool_rounds=int(has_tool_round), ok=state == "success",
        prompt_tokens=10 * has_tool_round + 20 * received_summary,
        completion_tokens=5 * has_tool_round + 7 * received_summary,
        total_tokens=15 * has_tool_round + 27 * received_summary,
        reasoning_tokens=2 * (has_tool_round + received_summary),
        cached_tokens=has_tool_round + received_summary,
    )


@pytest.mark.parametrize("state", ["failure", "malformed"])
def test_main_model_failure_is_not_successful_usage(harness, state):
    harness.create.side_effect = [model_result(state)]
    result = react_agent.ReActAgent(max_turns=1).run(
        "test", user_id="owner-a", provider_id="provider-a")
    assert result.startswith("调用LLM出错:")
    assert harness.create.call_count == 1
    harness.execute.assert_not_called()
    received = state == "malformed"
    harness.ledger.assert_called_once_with(
        user_id="owner-a", provider_id="provider-a", paid_by="user",
        tool_rounds=0, ok=False, prompt_tokens=20 * received,
        completion_tokens=7 * received, total_tokens=27 * received,
        reasoning_tokens=2 * received, cached_tokens=int(received),
    )
