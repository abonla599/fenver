"""Legacy TaskAgent: real SDK receipts must reach its existing per-round guard."""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from app.agents import task_agent
from app.core import llm_client, usage
from app.core.guardrails import MAX_ROUND_TOKENS
from app.tools.executor import ToolOutcome


def _response(text, total):
    receipt = (NS(prompt_tokens=total - 1, completion_tokens=1,
                  total_tokens=total,
                  completion_tokens_details=NS(reasoning_tokens=1),
                  prompt_tokens_details=NS(cached_tokens=1))
               if total is not None else None)
    return NS(usage=receipt, choices=[NS(message=NS(content=text))])


def _tool(expression):
    return ('<tool_call>{"name":"calculator","arguments":'
            '{"expression":"' + expression + '"}}</tool_call>')


def _client(create):
    return NS(chat=NS(completions=NS(create=create)))


@pytest.mark.parametrize("totals,allowed", [
    ([MAX_ROUND_TOKENS], 0),
    ([MAX_ROUND_TOKENS // 2, MAX_ROUND_TOKENS // 2], 1),
])
def test_task_agent_stops_tools_at_real_usage_cap_without_duplicate_billing(
        monkeypatch, totals, allowed):
    responses = [_response(_tool(f"{i}+1"), total) for i, total in enumerate(totals)]
    responses.append(_response("依据已有结果结束", 10))
    create = Mock(side_effect=responses)
    monkeypatch.setattr(llm_client, "build_client", lambda *a, **kw: _client(create))
    record = Mock()
    monkeypatch.setattr(usage, "record_call", record)
    progress = Mock()
    monkeypatch.setattr(llm_client.task_progress, "record_model_call", progress)
    executor = Mock(return_value=ToolOutcome(text="✓ 2", ok=True, artifacts=None,
                                            truncated=False, elapsed_ms=1, tool_ran=True))
    monkeypatch.setattr(task_agent, "execute_tool_detailed", executor)
    agent = task_agent.TaskAgent(name="test", model=None, tools_schema=[], tools={},
                                 user_id="receipt-owner", provider_id="fake-model")
    assert agent.run("完成任务") == "依据已有结果结束"
    # Tool execution, not just a string saying "budget hit", is the safety boundary.
    assert executor.call_count == allowed
    if allowed:
        executor.assert_called_once_with("calculator", {"expression": "0+1"},
                                        user_id="receipt-owner")
    assert create.call_count == record.call_count == progress.call_count == len(responses)
    assert [call.kwargs["total_tokens"] for call in record.call_args_list] == totals + [10]
    assert all(call.kwargs["user_id"] == "receipt-owner" and
               call.kwargs["provider_id"] == "fake-model" for call in record.call_args_list)
    assert all(call.kwargs["ok"] is True for call in record.call_args_list)
    assert all(call.args[0]["id"] == "fake-model" for call in progress.call_args_list)
    # The model still receives the existing RoundGuard explanation and can finish.
    feedback = create.call_args_list[-1].kwargs["messages"][-1]["content"]
    assert "本轮 token 已达上限" in feedback


def test_legacy_text_api_and_receipt_scopes_preserve_missing_usage_and_failure(
        monkeypatch):
    create = Mock(side_effect=[_response("外层", 42), _response("内层", None),
                               RuntimeError("model unavailable"), _response("其他", 5)])
    monkeypatch.setattr(llm_client, "build_client", lambda *a, **kw: _client(create))
    ledger = Mock()
    monkeypatch.setattr(usage, "record_call", ledger)
    progress = Mock()
    monkeypatch.setattr(llm_client.task_progress, "record_model_call", progress)
    messages = [{"role": "user", "content": "hello"}]
    kwargs = dict(provider_id="fake-model", user_id="receipt-owner")

    with llm_client.capture_model_receipt() as outer:
        text = llm_client.get_llm_response(None, messages, **kwargs)
        assert type(text) is str and text == "外层"
        known = outer.receipt
        assert known == llm_client.ModelCallReceipt(True, 41, 1, 42, 1, 1)
        with llm_client.capture_model_receipt() as inner:
            assert inner.receipt is None
            assert llm_client.get_llm_response(None, messages, **kwargs) == "内层"
            assert inner.receipt == llm_client.ModelCallReceipt(False, 0, 0, 0, 0, 0)
        assert outer.receipt is known
        with llm_client.capture_model_receipt() as failed:
            with pytest.raises(RuntimeError, match="model unavailable"):
                llm_client.get_llm_response(None, messages, **kwargs)
            assert failed.receipt is None
        assert outer.receipt is known
    assert llm_client.get_llm_response(None, messages, **kwargs) == "其他"
    assert outer.receipt is known
    assert ledger.call_count == progress.call_count == create.call_count == 4
    assert [call.kwargs["ok"] for call in ledger.call_args_list] == [True, True, False, True]
    assert [call.kwargs["total_tokens"] for call in ledger.call_args_list] == [42, 0, 0, 5]


def test_task_agent_unknown_usage_does_not_invent_a_budget(monkeypatch):
    create = Mock(side_effect=[_response(_tool("1+1"), None), _response("好", 10)])
    monkeypatch.setattr(llm_client, "build_client", lambda *a, **kw: _client(create))
    ledger = Mock()
    monkeypatch.setattr(usage, "record_call", ledger)
    executor = Mock(return_value=ToolOutcome(text="✓ 2", ok=True, artifacts=None,
                                            truncated=False, elapsed_ms=1, tool_ran=True))
    monkeypatch.setattr(task_agent, "execute_tool_detailed", executor)
    agent = task_agent.TaskAgent(name="test", model=None, tools_schema=[], tools={},
                                 user_id="receipt-owner", provider_id="fake-model")
    assert agent.run("完成任务") == "好"
    executor.assert_called_once_with("calculator", {"expression": "1+1"},
                                    user_id="receipt-owner")
    assert create.call_count == ledger.call_count == 2
    assert ledger.call_args_list[0].kwargs["total_tokens"] == 0
