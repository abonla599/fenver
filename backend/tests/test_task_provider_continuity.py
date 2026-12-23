"""A bound legacy TaskAgent must never re-route existing tool context."""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from app.agents import task_agent
from app.core import llm_client, providers, usage
from app.tools.executor import ToolOutcome


@pytest.fixture
def private_provider(client):
    response=client.post("/v1/me/providers", json={
        "label":"private-audit", "base_url":"https://private.invalid/v1",
        "model":"private-model", "api_key":"synthetic-private-audit-key-123456",
    })
    assert response.status_code == 200
    pid=response.json()["provider"]["id"]
    yield pid
    providers.store.delete(pid)


@pytest.mark.parametrize("mutation", ["delete", "update", "unchanged"])
def test_task_second_model_round_keeps_admitted_route(private_provider, monkeypatch, mutation):
    calls=[]
    def factory(provider, *args, **kwargs):
        def create(**kw):
            calls.append((provider["id"], provider["base_url"], kw["model"]))
            if len(calls)==1:
                if mutation=="delete":
                    assert providers.store.delete(private_provider)
                elif mutation=="update":
                    providers.store.upsert({**provider, "base_url":"https://other.invalid/v1", "model":"other-model"})
                text='<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>'
            else:
                text="final"
            return NS(choices=[NS(message=NS(content=text))],
                      usage=NS(prompt_tokens=5, completion_tokens=2, total_tokens=7))
        return NS(chat=NS(completions=NS(create=create)))
    monkeypatch.setattr(llm_client, "build_client", factory)
    ledger=Mock()
    progress=Mock()
    executor=Mock(return_value=ToolOutcome(text="2", ok=True, artifacts=None, truncated=False, elapsed_ms=1, tool_ran=True))
    monkeypatch.setattr(usage, "record_call", ledger)
    monkeypatch.setattr(llm_client.task_progress, "record_model_call", progress)
    monkeypatch.setattr(task_agent, "execute_tool_detailed", executor)
    agent=task_agent.TaskAgent(name="test", model=None, tools_schema=[], tools={},
                               user_id="default_user", provider_id=private_provider)
    if mutation=="unchanged":
        assert agent.run("test")=="final"
        assert len(calls)==2
    else:
        with pytest.raises(providers.ProviderError, match="模型服务配置已变更"):
            agent.run("test")
        assert len(calls)==1
    assert all(row==(private_provider, "https://private.invalid/v1", "private-model") for row in calls)
    assert ledger.call_count==progress.call_count==len(calls)
    assert all(c.kwargs["provider_id"]==private_provider and c.kwargs["paid_by"]=="user" for c in ledger.call_args_list)
    executor.assert_called_once_with("calculator", {"expression":"1+1"}, user_id="default_user")


def test_deleted_task_provider_refuses_first_model_call(private_provider, monkeypatch):
    assert providers.store.delete(private_provider)
    create=Mock(return_value=NS(choices=[NS(message=NS(content="unexpected"))], usage=NS(prompt_tokens=5, completion_tokens=2, total_tokens=7)))
    ledger=Mock()
    monkeypatch.setattr(llm_client, "build_client", lambda *a, **kw: NS(chat=NS(completions=NS(create=create))))
    monkeypatch.setattr(usage, "record_call", ledger)
    agent=task_agent.TaskAgent(name="test", model=None, tools_schema=[], tools={},
                               user_id="default_user", provider_id=private_provider)
    with pytest.raises(providers.ProviderError, match="模型服务配置已变更"):
        agent.run("test")
    create.assert_not_called()
    ledger.assert_not_called()
