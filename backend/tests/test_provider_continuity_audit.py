from types import SimpleNamespace as NS
import importlib
import json
import pytest

from app import main, pipeline
from app.agents import react_agent, task_agent
from app.core import providers, llm_client, streaming, usage
from app.tools.registry import tools_registry

@pytest.fixture
def record(client):
    out = client.post('/v1/me/providers', json={
        'label': 'private audit', 'base_url': 'https://private.invalid/v1',
        'model': 'private-model-a', 'api_key': 'synthetic-audit-token-1234567890',
    })
    assert out.status_code == 200, out.text
    pid = out.json()['provider']['id']
    yield pid
    providers.store.delete(pid)

@pytest.mark.parametrize('entry', ['native', 'legacy', 'sse', 'react'])
@pytest.mark.parametrize('mutation', ['delete', 'update'])
def test_http_admission_and_send_cannot_drift(client, record, entry, mutation, monkeypatch):
    original_resolve = providers.store.resolve
    resolves = []
    wire = []
    ledger = []
    def mutate_after_admission(provider_id=None, legacy_model=None, user_id=None):
        result = original_resolve(provider_id, legacy_model, user_id)
        if provider_id == record:
            resolves.append((result['id'], result.get('owner'), user_id))
            if len(resolves) == 1:
                if mutation == 'delete':
                    assert providers.store.delete(record)
                else:
                    providers.store.upsert({**result, 'base_url':'https://replacement.invalid/v1', 'model':'replacement-model'})
        return result
    monkeypatch.setattr(providers.store, 'resolve', mutate_after_admission)
    monkeypatch.setattr(usage, 'record_call', lambda **kw: ledger.append(kw))
    def factory(provider, *args, **kwargs):
        def create(**kw):
            wire.append((provider['id'], provider['base_url'], kw['model'], provider.get('paid_by')))
            if kw.get('stream'):
                return iter([NS(choices=[NS(delta=NS(content='audit-reply', finish_reason=None))])])
            return NS(choices=[NS(message=NS(content='audit-reply', tool_calls=None))], usage=NS(total_tokens=7, prompt_tokens=5, completion_tokens=2))
        return NS(chat=NS(completions=NS(create=create)))
    for mod in (pipeline, llm_client, react_agent):
        monkeypatch.setattr(mod, 'build_client', factory)
    if entry == 'sse':
        importlib.reload(streaming)
        monkeypatch.setattr(streaming, 'build_client', factory)
    monkeypatch.setattr(main, 'USE_PIPELINE', entry != 'legacy')
    if entry == 'react':
        res = client.post('/v1/agent/run', json={'task':'owner-private-input', 'model':record, 'max_turns':1})
    else:
        res = client.post('/v1/chat/stream' if entry == 'sse' else '/v1/chat', json={'provider':record, 'messages':[{'role':'user','content':'owner-private-input'}]})
    assert len(resolves) >= 2, (resolves, res.text[:250])
    assert wire == [], (entry, mutation, resolves, wire, ledger, res.status_code, res.text[-300:])
    assert ledger == []
    assert all(row[2] == 'default_user' for row in resolves)
    if entry == 'sse':
        assert res.status_code == 200
        frames=[json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]
        assert frames[-1]["type"] == "error"
        assert "模型服务配置已变更" in json.dumps(frames, ensure_ascii=False)
    else:
        assert res.status_code == 502
        assert "模型服务配置已变更" in res.text

@pytest.mark.parametrize('entry', ['native', 'legacy', 'sse', 'react'])
def test_initial_unknown_provider_still_falls_back(client, entry, monkeypatch):
    wire = []
    def factory(provider, *args, **kwargs):
        def create(**kw):
            wire.append((provider['id'], kw['model']))
            if kw.get('stream'):
                return iter([NS(choices=[NS(delta=NS(content='audit-reply', finish_reason=None))])])
            return NS(choices=[NS(message=NS(content='audit-reply', tool_calls=None))], usage=NS(total_tokens=7, prompt_tokens=5, completion_tokens=2))
        return NS(chat=NS(completions=NS(create=create)))
    for mod in (pipeline, llm_client, react_agent):
        monkeypatch.setattr(mod, 'build_client', factory)
    if entry == 'sse':
        importlib.reload(streaming)
        monkeypatch.setattr(streaming, 'build_client', factory)
    monkeypatch.setattr(main, 'USE_PIPELINE', entry != 'legacy')
    if entry == 'react':
        res=client.post('/v1/agent/run', json={'task':'initial-fallback', 'model':'unknown-id', 'max_turns':1})
    else:
        res=client.post('/v1/chat/stream' if entry == 'sse' else '/v1/chat', json={'provider':'unknown-id','messages':[{'role':'user','content':'initial-fallback'}]})
    assert res.status_code == 200
    assert 'audit-reply' in res.text
    assert wire == [('fake-model', 'fake-chat')]
