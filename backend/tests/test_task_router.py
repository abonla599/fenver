"""任务模块拆分后的挂载、降级及写入边界。只使用 conftest 的临时数据根。"""
import inspect
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from app import main, task_router
from app.agents import task_store as storage
from app.core.authz import current_principal
from app.task_service import TaskService


def test_task_routes_are_mounted_once_with_legacy_entry_points():
    expected = {
        ("POST", "/v1/agent/run"): task_router.run_agent,
        ("POST", "/v1/agent/orchestrate"): main.orchestrate_task,
        ("POST", "/v1/tasks"): task_router.start_background_task,
        ("POST", "/v1/tasks/{task_id}/followups"): task_router.add_task_followup,
        ("POST", "/v1/tasks/{task_id}/resume"): task_router.resume_background_task,
        ("GET", "/v1/tasks/{task_id}"): task_router.get_task_status,
        ("GET", "/v1/tasks"): task_router.list_all_tasks,
        ("POST", "/v1/tasks/{task_id}/cancel"): task_router.cancel_task,
        ("DELETE", "/v1/tasks/{task_id}"): task_router.delete_task,
    }
    bound = [(method, route.path, route) for route in main.app.routes
             if route.path.startswith(("/v1/tasks", "/v1/agent/"))
             for method in route.methods]
    assert len(bound) == len(expected)
    assert {(method, path): route.endpoint for method, path, route in bound} == expected
    for method, path, route in bound:
        endpoint = expected[(method, path)]
        assert route.name == endpoint.__name__
        assert getattr(main, endpoint.__name__) is endpoint
        assert route.status_code == (202 if method == "POST" and path in (
            "/v1/tasks", "/v1/tasks/{task_id}/resume", "/v1/tasks/{task_id}/followups") else None)
        assert any(dep.call is current_principal for dep in route.dependant.dependencies)
        assert endpoint.__module__ == task_router.__name__
        assert not inspect.iscoroutinefunction(endpoint)
    for model in ("AgentRequest", "OrchestrateRequest",
                  "BackgroundTaskRequest", "ResumeTaskRequest"):
        assert getattr(main, model) is getattr(task_router, model)


@pytest.fixture
def owned_task(client, enforced, monkeypatch, tmp_path):
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    storage.restore()
    headers = enforced("模块甲")
    owner = client.get("/v1/auth/me", headers=headers).json()["user_id"]
    task = storage.Task(goal="整理文件", user_id=owner)
    storage.task_store[task.task_id] = task
    yield task, headers
    storage.task_store.clear()


def test_no_engine_still_reads_only_visible_tasks(client, owned_task, enforced, monkeypatch):
    task, headers = owned_task
    foreign = enforced("模块乙")
    runtime = replace(main.app.state.tasks, engine=None, service=TaskService(storage, None),
                      charge=lambda *_: pytest.fail("没有执行能力时不得扣费"))
    monkeypatch.setattr(main.app.state, "tasks", runtime)
    path = f"/v1/tasks/{task.task_id}"
    assert client.get(path, headers=headers).json()["goal"] == task.goal
    assert client.get(path, headers=foreign).status_code == 404
    assert client.get("/v1/tasks", headers=foreign).json() == {"total": 0, "tasks": []}
    for url, body in (("/v1/tasks", {"goal": "测试", "request_id": str(uuid.uuid4())}),
                      (path + "/resume", {}), ("/v1/agent/orchestrate", {"goal": "测试"})):
        assert client.post(url, headers=headers, json=body).status_code == 503


def test_legacy_sync_engine_does_not_depend_on_background_pool(
        client, owned_task, monkeypatch):
    task, headers = owned_task
    calls = []
    charges = []

    class Engine:
        def run(self, **kwargs):
            calls.append(kwargs)
            kwargs["charge_upstream"]()
            return {"accepted": True}

    runtime = replace(main.app.state.tasks, engine=Engine(),
                      service=TaskService(storage, None),
                      charge=lambda _, principal: charges.append(principal.user_id))
    monkeypatch.setattr(main.app.state, "tasks", runtime)
    monkeypatch.setattr(task_router, "_resolve_agent_provider",
                        lambda *_: {"id": "fake-model"})
    sync = client.post("/v1/agent/orchestrate", headers=headers,
                       json={"goal": "同步任务", "task_id": task.task_id})
    assert sync.status_code == 200
    assert sync.json() == {"accepted": True}
    assert len(calls) == 1 and calls[0]["user_id"] == task.user_id
    assert charges == [task.user_id]
    start = client.post("/v1/tasks", headers=headers, json={
        "goal": "后台不可用", "request_id": str(uuid.uuid4())})
    resume = client.post(f"/v1/tasks/{task.task_id}/resume", headers=headers, json={})
    assert start.status_code == resume.status_code == 503
    assert charges == [task.user_id]


def test_missing_storage_never_exposes_a_task(client, owned_task, monkeypatch):
    task, headers = owned_task
    runtime = replace(main.app.state.tasks, engine=None, service=TaskService(None, None))
    monkeypatch.setattr(main.app.state, "tasks", runtime)
    path = f"/v1/tasks/{task.task_id}"
    assert client.get("/v1/tasks", headers=headers).json() == {"total": 0, "tasks": []}
    assert client.get(path, headers=headers).status_code == 503
    assert client.post(path + "/cancel", headers=headers).status_code == 404
    assert client.delete(path, headers=headers).status_code == 404


def test_task_mutations_roll_back_when_storage_fails(client, owned_task, monkeypatch):
    task, headers = owned_task
    before = task.to_dict()

    def fail():
        raise OSError("failed to persist")

    monkeypatch.setattr(storage, "_write_unlocked", fail)
    path = f"/v1/tasks/{task.task_id}"
    assert client.post(path + "/cancel", headers=headers).status_code == 503
    assert storage.get_task(task.task_id).to_dict() == before
    assert client.delete(path, headers=headers).status_code == 503
    assert storage.get_task(task.task_id).to_dict() == before


def test_cancel_and_delete_cannot_resurrect_a_task(owned_task, monkeypatch):
    task, _ = owned_task
    service = main.app.state.tasks.service
    user = dict(user_id=task.user_id, is_admin=False)
    entered = threading.Event()
    release = threading.Event()
    original = storage.cancel_task

    def pause(row):
        entered.set()
        assert release.wait(5)
        return original(row)

    monkeypatch.setattr(storage, "cancel_task", pause)
    with ThreadPoolExecutor(max_workers=2) as pool:
        cancel = pool.submit(service.cancel, task.task_id, **user)
        try:
            assert entered.wait(5)
            # 属主检查后、真正落盘前仍持有该存储的锁。这段时间不能交错删除。
            acquired = storage._lock.acquire(blocking=False)
            if acquired:
                storage._lock.release()
            assert not acquired
            delete = pool.submit(service.delete, task.task_id, **user)
        finally:
            release.set()
        assert cancel.result(timeout=5)[0] == "cancelled"
        assert delete.result(timeout=5) == "deleted"
    assert service.cancel(task.task_id, **user) is None
    storage.restore()
    assert storage.get_task(task.task_id) is None


def test_agent_provider_error_hides_paths_and_credentials(client, owned_task, monkeypatch):
    """The relocated provider error handler must still redact both kinds of data."""
    _, headers = owned_task
    from app.core.pathmask import PATH_MASK
    from app.core.providers import ProviderError, REDACTED

    private_path = "/home/synthetic-owner/providers.json"
    fake_token = "sk-" + "g" * 26
    raw_error = f"provider unavailable {private_path}; Authorization: Bearer {fake_token}"

    def fail(*args, **kwargs):
        raise ProviderError(raw_error)

    monkeypatch.setattr(task_router.provider_store, "resolve", fail)
    result = client.post("/v1/agent/run", headers=headers, json={"task": "test"})
    assert result.status_code == 400
    detail = result.json()["detail"]
    assert private_path not in detail and fake_token not in detail
    assert PATH_MASK in detail and REDACTED in detail
    assert "provider unavailable" in detail
