"""The legacy synchronous resume must admit the persisted provider, not current default."""
import pytest

from app import main
from app.agents import task_store as ts
from app.core import providers
from tests.test_task_center import isolated
from tests.test_task_attempt_provider_continuity import model, _change, _fake_model


@pytest.mark.parametrize("use_same_default", [True, False])
@pytest.mark.parametrize("mutation", ["update", "delete", "unchanged"])
def test_owned_legacy_resume_binds_saved_route_before_charge(
        client, model, use_same_default, mutation, monkeypatch, isolated):
    if not use_same_default:
        providers.store.set_pref("default_user", "fake-model")
    task=ts.Task("legacy", ["处理"], user_id="default_user", provider_id=model)
    ts.task_store[task.task_id]=task
    charges=[]
    def charge(_request, actor):
        charges.append(actor.user_id)
        if mutation!="unchanged":
            _change(model, mutation)
    monkeypatch.setattr(main, "throttle_paid_upstream", charge)
    wire, ledger=_fake_model(monkeypatch)
    res=client.post("/v1/agent/orchestrate", json={"goal":"legacy","task_id":task.task_id})
    assert res.status_code==200, res.text
    assert charges==["default_user"]
    detail=res.json()
    if mutation=="unchanged":
        assert detail["status"]=="completed"
        assert len(wire)==len(ledger)==2
        assert all(row==(model,"https://private-attempt.invalid/v1","private-attempt-model") for row in wire)
    else:
        assert wire==[] and ledger==[], (wire,ledger,detail)
        assert detail["status"]=="failed"
        assert "模型服务配置已变更" in detail["error"]
    assert "synthetic-attempt-secret" not in isolated.read_text("utf-8")


@pytest.mark.parametrize("status", [ts.TaskStatus.COMPLETED, ts.TaskStatus.CANCELLED, ts.TaskStatus.FAILED, ts.TaskStatus.WAITING_USER])
@pytest.mark.parametrize("provider_available", [True, False])
def test_legacy_resume_readback_does_not_resolve_saved_provider(
        client, model, status, provider_available, monkeypatch, isolated):
    providers.store.set_pref("default_user", "fake-model")
    task=ts.Task("legacy readback", ["处理"], user_id="default_user", provider_id=model)
    task.status=status
    if status==ts.TaskStatus.COMPLETED:
        task.final_answer="已完成"
    if status==ts.TaskStatus.WAITING_USER:
        task.resume_cursor={"kind":"tool_suspension","tool_name":"plan_add",
                            "arguments":{"text":"测试"}, "resume_state":{"text":"测试"},
                            "subtask_index":0,"question":"哪天？"}
        task.can_resume=True
    if not provider_available:
        providers.store.delete(model)
    ts.task_store[task.task_id]=task
    original_get=providers.store.get
    saved_lookups=[]
    def get(pid):
        if pid==model:
            saved_lookups.append(pid)
        return original_get(pid)
    monkeypatch.setattr(providers.store,"get",get)
    charges=[]
    monkeypatch.setattr(main,"throttle_paid_upstream",lambda *a: charges.append(True))
    wire, ledger=_fake_model(monkeypatch)
    res=client.post("/v1/agent/orchestrate", json={"goal":"legacy readback","task_id":task.task_id})
    assert res.status_code==200
    assert res.json()["status"]==status.value
    assert saved_lookups==charges==wire==ledger==[]
