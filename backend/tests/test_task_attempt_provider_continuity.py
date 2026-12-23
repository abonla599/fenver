"""Planner, steps, and final summary must share the same attempt's route."""
import uuid
from types import SimpleNamespace as NS

import pytest

from app import main, task_center
from app.core import llm_client, providers, usage
from tests.test_task_center import isolated


@pytest.fixture
def model(client):
    res=client.post("/v1/me/providers", json={
        "label":"attempt audit", "base_url":"https://private-attempt.invalid/v1",
        "model":"private-attempt-model", "api_key":"synthetic-attempt-secret-123456",
    })
    assert res.status_code==200
    pid=res.json()["provider"]["id"]
    providers.store.set_pref("default_user", pid)
    yield pid
    providers.store.delete(pid)


def _change(pid, mutation):
    if mutation=="delete":
        assert providers.store.delete(pid)
    else:
        rec=providers.store.get(pid)
        providers.store.upsert({**rec, "base_url":"https://changed-attempt.invalid/v1", "model":"changed-model"})


def _fake_model(monkeypatch, on_call=None):
    wire=[]
    ledger=[]
    def factory(provider, *a, **kw):
        def create(**params):
            wire.append((provider["id"], provider["base_url"], params["model"]))
            if on_call:
                on_call(len(wire))
            role=params["messages"][0]["content"]
            text='["处理资料"]' if "JSON" in role else "可交付的结果"
            return NS(choices=[NS(message=NS(content=text))],
                      usage=NS(prompt_tokens=5, completion_tokens=2, total_tokens=7))
        return NS(chat=NS(completions=NS(create=create)))
    monkeypatch.setattr(llm_client,"build_client",factory)
    monkeypatch.setattr(usage,"record_call",lambda **kw: ledger.append(kw))
    return wire, ledger


@pytest.mark.parametrize("entry", ["sync","background"])
@pytest.mark.parametrize("mutation", ["delete","update"])
def test_attempt_does_not_switch_before_planning(client, model, entry, mutation, monkeypatch, isolated):
    original=providers.store.resolve
    done=[]
    def resolve(provider_id=None, legacy_model=None, user_id=None):
        found=original(provider_id, legacy_model, user_id)
        if found["id"]==model and not done:
            done.append(True)
            _change(model, mutation)
        return found
    monkeypatch.setattr(providers.store,"resolve",resolve)
    wire,ledger=_fake_model(monkeypatch)
    if entry=="sync":
        res=client.post("/v1/agent/orchestrate",json={"goal":"audit"})
        detail=res.json()
    else:
        res=client.post("/v1/tasks",json={"goal":"audit","request_id":str(uuid.uuid4()),"provider_id":model})
        assert res.status_code==202
        task_center.pool.shutdown()
        detail=client.get("/v1/tasks/"+res.json()["task_id"]).json()
    assert done
    assert wire==ledger==[], (wire,ledger,detail)
    assert detail["status"]=="failed"
    assert "模型服务配置已变更" in detail["error"]


@pytest.mark.parametrize("entry", ["sync","background"])
@pytest.mark.parametrize("mutation", ["delete","update","unchanged"])
def test_attempt_does_not_switch_at_summary(client, model, entry, mutation, monkeypatch, isolated):
    def on_call(index):
        if index==2 and mutation!="unchanged":
            _change(model, mutation)
    wire,ledger=_fake_model(monkeypatch,on_call)
    if entry=="sync":
        res=client.post("/v1/agent/orchestrate",json={"goal":"audit summary"})
        detail=res.json()
    else:
        res=client.post("/v1/tasks",json={"goal":"audit summary","request_id":str(uuid.uuid4()),"provider_id":model})
        assert res.status_code==202
        task_center.pool.shutdown()
        detail=client.get("/v1/tasks/"+res.json()["task_id"]).json()
    assert len(wire)==len(ledger)==(3 if mutation=="unchanged" else 2), (wire,ledger,detail)
    assert all(row==(model,"https://private-attempt.invalid/v1","private-attempt-model") for row in wire)
    assert all(row["provider_id"]==model and row["paid_by"]=="user" for row in ledger)
    assert detail["status"]==("completed" if mutation=="unchanged" else "failed")
    if mutation!="unchanged":
        assert "模型服务配置已变更" in detail["error"]


def test_background_resume_does_not_fallback_when_saved_model_deleted(client, model, monkeypatch, isolated):
    wire,ledger=_fake_model(monkeypatch,lambda _: (_ for _ in ()).throw(RuntimeError("temporary")))
    res=client.post("/v1/tasks",json={"goal":"audit resume","request_id":str(uuid.uuid4()),"provider_id":model})
    assert res.status_code==202
    tid=res.json()["task_id"]
    task_center.pool.shutdown()
    initial=client.get("/v1/tasks/"+tid).json()
    assert initial["status"]=="failed" and initial["checkpoint_id"]
    _change(model,"delete")
    charges=[]
    monkeypatch.setattr(main,"throttle_paid_upstream",lambda *args:charges.append(True))
    res=client.post("/v1/tasks/"+tid+"/resume",json={"checkpoint_id":initial["checkpoint_id"]})
    task_center.pool.shutdown()
    assert res.status_code==409, res.text
    assert charges==[]
    assert len(wire)==len(ledger)==1
    after=client.get("/v1/tasks/"+tid).json()
    assert after["checkpoint_id"]==initial["checkpoint_id"]
