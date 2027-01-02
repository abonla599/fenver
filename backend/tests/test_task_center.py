"""第二阶段：真实 ASGI 路由、工作线程与磁盘，用确定性的模型替身。"""
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main, task_center
from app.agents import task_store as ts
from app.core import llm_client, task_progress
from tests.test_v0350_acceptance_c1_c2_resume_endpoint import _install_fake_llm


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    path = tmp_path / "tasks.json"
    monkeypatch.setenv("TASKS_DB_PATH", str(path))
    ts.restore()
    pool = task_center.TaskPool()
    monkeypatch.setattr(task_center, "pool", pool)
    yield path
    pool.shutdown()
    assert not pool._active and not ts._EXECUTING
    ts.task_store.clear()


@pytest.fixture
def owner(enforced):
    return enforced("后台任务甲")


@pytest.fixture
def charges(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "throttle_paid_upstream", lambda _, p: calls.append(p.user_id))
    return calls


def create(client, headers, **kwargs):
    response = client.post("/v1/tasks", headers=headers, json={
        "goal": "形成简报", "request_id": str(uuid.uuid4()), **kwargs})
    assert response.status_code == 202, response.text
    return response.json()["task_id"]


def read(client, headers, tid):
    response = client.get(f"/v1/tasks/{tid}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_returns_before_planning_duplicate_safe_even_if_response_lost(
        client, owner, monkeypatch, isolated, charges):
    entered, unblock = threading.Event(), threading.Event()

    def slow_plan(*args, **kwargs):
        entered.set()
        assert unblock.wait(10)
        return ["第一步", "第二步"]

    monkeypatch.setattr(main.orchestrator.planner, "plan", slow_plan)
    monkeypatch.setattr(main.orchestrator.executor, "execute_task", lambda step, **kw: step + "结果")
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", lambda **kw: "简报已完成")
    key = str(uuid.uuid4())
    try:
        tid = create(client, owner, request_id=key)
        assert entered.wait(5)
        assert json.loads(isolated.read_text("utf-8"))["tasks"][tid]["phase"] == "plan"
        assert read(client, owner, tid)["status"] == "running"
        assert create(client, owner, request_id=key) == tid
        assert client.post("/v1/tasks", headers=owner, json={
            "goal": "不同目标", "request_id": key}).status_code == 409
        assert client.delete(f"/v1/tasks/{tid}", headers=owner).status_code == 409
    finally:
        unblock.set()
        task_center.pool.shutdown()
    ts.restore()
    detail = read(client, owner, tid)
    assert detail["final_answer"] == "简报已完成"
    assert detail["step_results"] == detail["results"] == ["第一步结果", "第二步结果"]
    assert create(client, owner, request_id=key) == tid
    assert len(charges) == 1


def test_restart_uses_last_saved_step_and_only_one_device_can_resume(
        client, owner, enforced, monkeypatch, isolated, charges):
    calls, saved = [], []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **k: ["资料", "分析"])

    def execute(step, **kw):
        calls.append(step)
        if calls == ["资料", "分析"]:
            saved.append(isolated.read_bytes())  # 此刻第二步尚未交回结果，等价于进程中断。
            raise RuntimeError("无法生成分析")
        return step + "结果"

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", execute)
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", lambda **kw: "完成")
    tid = create(client, owner)
    task_center.pool.shutdown()
    assert read(client, owner, tid)["status"] == "failed"
    isolated.write_bytes(saved[0])
    ts.restore()
    paused = read(client, owner, tid)
    assert paused["interrupted_by_restart"] and paused["checkpoint_id"]
    assert paused["current_subtask"] == 1 and paused["step_results"] == ["资料结果"]
    url = f"/v1/tasks/{tid}/resume"
    data = {"checkpoint_id": paused["checkpoint_id"]}
    for viewer in (enforced("看不到别人的任务"), {"Authorization": "Bearer boot-token"}):
        unseen = client.post(url, headers=viewer, json=data)
        missing = client.post("/v1/tasks/missing/resume", headers=viewer, json=data)
        assert unseen.status_code == missing.status_code == 404 and unseen.content == missing.content
    assert client.post(url, headers=owner, json={"checkpoint_id": "old"}).status_code == 409
    assert client.post("/v1/agent/orchestrate", json={"goal": "旧客户端", "task_id": tid},
                       headers=owner).json()["accepted"] is False
    with ThreadPoolExecutor(max_workers=2) as devices:
        codes = list(devices.map(lambda _: client.post(url, headers=owner, json=data).status_code,
                                 range(2)))
    task_center.pool.shutdown()
    assert sorted(codes) == [202, 409]
    assert calls == ["资料", "分析", "分析"] and len(charges) == 2
    complete = read(client, owner, tid)
    assert complete["status"] == "completed" and not complete["interrupted_by_restart"]
    assert not complete["error"] and not complete["checkpoint_id"]


@pytest.mark.parametrize("when", ["plan", "summary"])
def test_retry_is_scoped_to_failed_phase(client, owner, monkeypatch, when):
    calls = []

    def call(phase, result):
        calls.append(phase)
        if phase == when and calls.count(phase) == 1:
            raise RuntimeError("上游暂时不可用")
        return result

    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **k: call("plan", ["草拟"]))
    monkeypatch.setattr(main.orchestrator.executor, "execute_task", lambda *a, **k: call("step", "内容"))
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", lambda **kw: call("summary", "完成"))
    tid = create(client, owner)
    task_center.pool.shutdown()
    ts.restore()
    failed = read(client, owner, tid)
    assert failed["status"] == "failed" and failed["phase"] == when
    assert failed["error"] and failed["checkpoint_id"]
    assert client.post(f"/v1/tasks/{tid}/resume", headers=owner,
                       json={"checkpoint_id": failed["checkpoint_id"]}).status_code == 202
    task_center.pool.shutdown()
    assert read(client, owner, tid)["final_answer"] == "完成"
    assert calls.count("step") == 1 and calls.count(when) == 2


def test_waiting_survives_restart_and_stale_answer_cannot_be_applied(
        client, owner, monkeypatch, isolated_schedule, charges, isolated):
    calls = []
    _install_fake_llm(monkeypatch, calls)
    tid = create(client, owner)
    task_center.pool.shutdown()
    ts.restore()
    detail = read(client, owner, tid)
    assert detail["status"] == "waiting_user" and detail["can_resume"]
    assert "哪一天" in detail["resume_cursor"]["question"]
    url = f"/v1/tasks/{tid}/resume"
    data = {"expected_waiting_since": detail["waiting_since"], "user_answer": "下周六"}
    assert client.post(url, headers=owner, json=dict(data, expected_waiting_since="old")).status_code == 409
    assert client.post(url, headers=owner, json=data).status_code == 202
    task_center.pool.shutdown()
    assert client.post(url, headers=owner, json=data).status_code == 409
    assert read(client, owner, tid)["status"] == "completed"
    assert calls == ["plan", "task", "task", "summary"] and len(charges) == 2
    assert "下周六" not in isolated.read_text("utf-8")


def test_uncertain_tool_cannot_be_replayed(client, owner, monkeypatch, isolated):
    seen = []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **k: ["执行一步"])

    def tool(*a, **kw):
        task_progress.before_tool()
        seen.append(json.loads(isolated.read_text("utf-8"))["tasks"])
        raise RuntimeError("工具未确认")

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", tool)
    tid = create(client, owner)
    task_center.pool.shutdown()
    assert seen[0][tid]["phase"] == "tool"
    assert not read(client, owner, tid)["checkpoint_id"]
    isolated.write_text(json.dumps({"tasks": seen[0]}), "utf-8")
    ts.restore()
    detail = read(client, owner, tid)
    assert detail["interrupted_by_restart"] and not detail["checkpoint_id"]
    assert client.post(f"/v1/tasks/{tid}/resume", headers=owner, json={
        "checkpoint_id": seen[0][tid]["attempt_id"]}).status_code == 409
    assert len(seen) == 1


def test_bounded_per_user_and_stop_at_step_boundary(client, owner, monkeypatch, charges):
    entered, unblock = threading.Event(), threading.Event()
    monkeypatch.setattr(task_center.pool, "per_user", 1)
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["第一步", "不能执行"])
    calls = []

    def slow_step(step, **kw):
        calls.append(step)
        entered.set()
        assert unblock.wait(10)
        return "结果"

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", slow_step)
    try:
        tid = create(client, owner)
        assert entered.wait(5)
        res = client.post("/v1/tasks", headers=owner,
                          json={"goal": "超限", "request_id": str(uuid.uuid4())})
        assert res.status_code == 429 and len(charges) == 1 and len(ts.task_store) == 1
        res = client.post(f"/v1/tasks/{tid}/cancel", headers=owner)
        assert res.json()["status"] == "stopping"
        assert read(client, owner, tid)["stop_requested"]
    finally:
        unblock.set()
        task_center.pool.shutdown()
    assert calls == ["第一步"]
    assert read(client, owner, tid)["status"] == "cancelled"


def test_no_phantom_task_when_quota_rejects_or_disk_fails(client, owner, monkeypatch):
    def reject(*args):
        raise HTTPException(429, "超限")

    request = {"goal": "任务", "request_id": str(uuid.uuid4())}
    assert client.post("/v1/tasks", headers=owner, json=dict(
        request, expected_user_id="changed-account")).status_code == 409
    with monkeypatch.context() as patch:
        patch.setattr(main, "throttle_paid_upstream", reject)
        assert client.post("/v1/tasks", headers=owner, json=request).status_code == 429
    assert not ts.task_store and not ts._EXECUTING
    with monkeypatch.context() as patch:
        patch.setattr(ts, "_write_unlocked", lambda: (_ for _ in ()).throw(OSError("disk full")))
        response = client.post("/v1/tasks", headers=owner, json=request)
        assert response.status_code == 503 and "disk full" not in response.text
    assert not ts.task_store and not ts._EXECUTING


def test_owner_filter_and_usage_do_not_mix_in_concurrent_jobs(
        client, owner, enforced, monkeypatch):
    other = enforced("后台任务乙")
    key = str(uuid.uuid4())
    first_goal, second_goal = "技术甲独立目标", "乙独立目标"
    observed = {first_goal: [], second_goal: []}
    observed_lock = threading.Lock()

    def create_response(**kw):
        tracked = task_progress.current_task()
        assert tracked is not None and tracked.goal in observed
        prompt = str(kw["messages"])
        # All three requests (plan, actual step, summary) must include the
        # correct durable goal; no neighboring owner's goal can reach them.
        assert tracked.goal in prompt
        other_goal = second_goal if tracked.goal == first_goal else first_goal
        assert other_goal not in prompt
        count = 10 if "技术" in prompt else 5
        with observed_lock:
            observed[tracked.goal].append((tracked.user_id, count))
        response = SimpleNamespace(usage=SimpleNamespace(total_tokens=count, prompt_tokens=count-1,
                                                        completion_tokens=1),
                                   choices=[SimpleNamespace(message=SimpleNamespace(content="形成简报"))])
        return response

    monkeypatch.setattr(llm_client, "build_client", lambda _: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create_response))))
    first = create(client, owner, request_id=key, goal=first_goal)
    second = create(client, other, request_id=key, goal=second_goal)
    assert first != second
    task_center.pool.shutdown()
    for headers, tid, goal, per_call in ((owner, first, first_goal, 10),
                                         (other, second, second_goal, 5)):
        info = read(client, headers, tid)
        assert observed[goal] == [(info["user_id"], per_call)] * 3
        total = per_call * 3
        assert info["task_usage"] == {"calls": 3, "total_tokens": total,
                                     "credits": None, "unknown_usage": 0}
        page = client.get("/v1/tasks?mine=true&status=completed&limit=1", headers=headers).json()
        assert page["total"] == 1 and page["tasks"][0]["task_id"] == tid
    admin = {"Authorization": "Bearer boot-token"}
    assert client.get("/v1/tasks?mine=true", headers=admin).json() == {"total": 0, "tasks": []}
    assert not read(client, admin, first)["step_results"]
    assert client.get("/v1/tasks?limit=0", headers=owner).status_code == 422


@pytest.fixture
def confirmation(monkeypatch, tmp_path):
    """用现有的审批工具跑通派发，仅用函数替身记录参数，不启动沙箱。"""
    from app.core import approval
    from app.tools.registry import tools_registry
    path = tmp_path / "approvals.json"
    monkeypatch.setenv("APPROVALS_DB_PATH", str(path))
    monkeypatch.setattr(approval, "_tickets", {})
    monkeypatch.setattr(approval, "_round_fused", {})
    calls = []
    info = tools_registry["execute_code"]
    monkeypatch.setitem(info, "function", lambda code: calls.append(code) or "42")
    monkeypatch.setitem(info, "available", lambda: True)
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["计算"])
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", lambda **kw: "计算完成")

    def propose(model, messages, **kwargs):
        if any(str(m["content"]).startswith("工具执行结果") for m in messages):
            return "答案是 42"
        return '<tool_call>{"name":"execute_code","arguments":{"code":"print(42)"}}</tool_call>'

    monkeypatch.setattr("app.agents.task_agent.get_llm_response", propose)
    return calls, path


def test_approval_is_owner_only_and_cannot_be_replaced_by_an_answer_or_chat_ticket(
        client, owner, enforced, isolated, confirmation, charges):
    from app.core import approval
    calls, approval_path = confirmation
    tid = create(client, owner)
    task_center.pool.shutdown()
    parked = read(client, owner, tid)
    assert parked["approval"]["pending"] and "print(42)" in parked["approval"]["plan_summary"]
    assert not calls
    ticket = next(iter(approval._tickets.values()))
    raw_id = ticket.ticket_id
    assert raw_id and raw_id not in approval_path.read_text("utf-8") + isolated.read_text("utf-8")
    assert raw_id not in json.dumps(parked)
    assert "arguments" not in parked["resume_cursor"]
    assert approval.consume_ticket(raw_id, "allow", parked["user_id"]) is None
    # 两份落盘都恢复，再从同一任务的确认入口接，不依赖明文 id。
    ts.restore()
    assert approval.restore() == 1
    url = f"/v1/tasks/{tid}/resume"
    body = {"expected_waiting_since": parked["waiting_since"], "approval_decision": "allow"}
    for other in (enforced("不能代为授权"), {"Authorization": "Bearer boot-token"}):
        assert client.post(url, headers=other, json=body).status_code == 404
    assert client.post(url, headers=owner, json=dict(body, expected_waiting_since="old")).status_code == 409
    assert client.post(url, headers=owner, json=dict(body, user_answer="混用")).status_code == 422
    assert client.post(url, headers=owner, json={"user_answer": "允许",
                       "expected_waiting_since": parked["waiting_since"]}).status_code == 409
    assert not calls and len(charges) == 1
    with ThreadPoolExecutor(max_workers=2) as devices:
        codes = list(devices.map(lambda _: client.post(url, headers=owner, json=body).status_code,
                                 range(2)))
    task_center.pool.shutdown()
    assert sorted(codes) == [202, 409]
    assert calls == ["print(42)"] and len(charges) == 2
    assert read(client, owner, tid)["status"] == "completed"
    assert approval.restore() == 1
    receipt = next(iter(approval._tickets.values()))
    assert receipt.executed and receipt.consumed and receipt.decision == "allow"


@pytest.mark.parametrize("how", ["reject", "expired", "stop", "wrong_link"])
def test_closed_approval_never_executes_or_charges(client, owner, confirmation, charges, how):
    from app.core import approval
    calls, _ = confirmation
    tid = create(client, owner)
    task_center.pool.shutdown()
    parked = read(client, owner, tid)
    url = f"/v1/tasks/{tid}/resume"
    body = {"expected_waiting_since": parked["waiting_since"], "approval_decision": "allow"}
    ticket = next(iter(approval._tickets.values()))
    if how == "reject":
        assert client.post(url, headers=owner, json=dict(body, approval_decision="reject")).json()[
            "status"] == "cancelled"
        assert ticket.consumed and ticket.decision == "reject"
    elif how == "stop":
        assert client.post(f"/v1/tasks/{tid}/cancel", headers=owner).status_code == 200
    else:
        if how == "expired":
            ticket.expires_at = 0
        else:
            ticket.task_ref = "other"
        assert not read(client, owner, tid)["approval"]["pending"]
    assert client.post(url, headers=owner, json=body).status_code == 409
    assert not calls and not ticket.executed and len(charges) == 1



@pytest.mark.parametrize("failure", ["task_disk", "approval_disk"])
def test_background_rejection_persists_terminal_state_before_burning_ticket(
        client, owner, monkeypatch, confirmation, charges, failure):
    from app.core import approval
    calls, _ = confirmation
    tid = create(client, owner)
    task_center.pool.shutdown()
    parked = read(client, owner, tid)
    url = f"/v1/tasks/{tid}/resume"
    body = {"expected_waiting_since": parked["waiting_since"], "approval_decision": "reject"}

    def fail():
        raise OSError("disk full")

    if failure == "task_disk":
        with monkeypatch.context() as scoped:
            scoped.setattr(ts, "_write_unlocked", fail)
            assert client.post(url, headers=owner, json=body).status_code == 503
        ts.restore()
        approval.restore()
        unchanged = read(client, owner, tid)
        assert unchanged["status"] == "waiting_user"
        assert unchanged["approval"]["pending"]
        assert unchanged["waiting_since"] == parked["waiting_since"]
        assert client.post(url, headers=owner, json=body).status_code == 202
    else:
        with monkeypatch.context() as scoped:
            scoped.setattr(approval, "_flush_locked", fail)
            response = client.post(url, headers=owner, json=body)
            assert response.status_code == 202
            assert response.json()["status"] == "cancelled"
        approval.restore()   # old pending ticket may remain, but task has been closed
    ts.restore()
    assert read(client, owner, tid)["status"] == "cancelled"
    assert client.post(url, headers=owner, json=dict(body, approval_decision="allow")).status_code == 409
    assert not calls and len(charges) == 1


def test_background_rejection_does_not_fuse_independent_task(
        client, owner, confirmation, charges):
    from app.core import approval
    calls, _ = confirmation
    first = create(client, owner)
    task_center.pool.shutdown()
    parked = read(client, owner, first)
    reject = {"expected_waiting_since": parked["waiting_since"], "approval_decision": "reject"}
    assert client.post(f"/v1/tasks/{first}/resume", headers=owner, json=reject).status_code == 202
    assert not approval.is_round_fused(parked["user_id"], "execute_code")
    # Conversely, a chat round fuse must not suppress an independent task approval.
    approval.fuse_round(parked["user_id"], "execute_code")
    second = create(client, owner)
    task_center.pool.shutdown()
    pending = read(client, owner, second)
    assert pending["status"] == "waiting_user"
    assert pending["approval"]["pending"]
    assert not calls and len(charges) == 2


def test_no_tool_and_no_ghost_success_on_failed_checkpoints(client, owner, monkeypatch):
    calls = []
    actual_write = ts._write_unlocked

    def disk_error():
        if any(t.phase == "tool" for t in ts.task_store.values()):
            raise OSError("disk full")
        actual_write()

    _install_fake_llm(monkeypatch, calls)
    monkeypatch.setattr(ts, "_write_unlocked", disk_error)
    monkeypatch.setattr("app.agents.task_agent.execute_tool_detailed",
                        lambda *args, **kwargs: calls.append("unexpected tool"))
    tid = create(client, owner)
    task_center.pool.shutdown()
    ts.restore()
    detail = read(client, owner, tid)
    assert detail["status"] == "failed" and detail["phase"] == "step"
    assert detail["checkpoint_id"] and "阻止" in detail["error"]
    assert calls == ["plan", "task"]


def test_failed_write_and_worker_submission_keep_the_original_question(
        client, owner, monkeypatch, isolated, charges):
    calls = []
    _install_fake_llm(monkeypatch, calls)
    tid = create(client, owner)
    task_center.pool.shutdown()
    parked = read(client, owner, tid)
    url = f"/v1/tasks/{tid}"
    body = {"expected_waiting_since": parked["waiting_since"], "user_answer": "下周六"}
    original = isolated.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(ts, "_write_unlocked", lambda: (_ for _ in ()).throw(OSError("disk full")))
        assert client.post(url + "/resume", headers=owner, json=body).status_code == 503
        assert client.post(url + "/cancel", headers=owner).status_code == 503
        assert client.delete(url, headers=owner).status_code == 503
    task_center.pool.shutdown()
    with monkeypatch.context() as patch:
        def unavailable(*a, **kw):
            raise RuntimeError("cannot start new thread")
        patch.setattr(ThreadPoolExecutor, "submit", unavailable)
        assert client.post(url + "/resume", headers=owner, json=body).status_code == 503
    assert isolated.read_bytes() == original
    restored = read(client, owner, tid)
    assert restored["status"] == "waiting_user" and not restored["cancelled"]
    assert restored["waiting_since"] == parked["waiting_since"] and calls == ["plan", "task"]


def test_limit_offset_and_status_use_the_same_owner_snapshot(client, owner, enforced):
    user = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    for i in range(23):
        task = ts.Task(f"任务 {i}", user_id=user)
        task.created_at = f"2026-11-11T00:00:{i:02d}"
        task.set_status(ts.TaskStatus.RUNNING)
        if i < 2:
            task.wait_for_user("哪个日期？")
        if i == 2:
            task.interrupted_by_restart = True
        ts.task_store[task.task_id] = task
    foreign = ts.Task("他人的任务", user_id="other")
    ts.task_store[foreign.task_id] = foreign

    def page(query):
        return client.get("/v1/tasks?mine=true&limit=20&" + query, headers=owner).json()

    first, last = page("offset=0"), page("offset=20")
    assert first["waiting_total"] == last["waiting_total"] == 2
    assert first["total"] == last["total"] == 23
    assert [t["goal"] for t in first["tasks"][:3]] == ["任务 1", "任务 0", "任务 22"]
    assert len({r["task_id"] for r in first["tasks"] + last["tasks"]}) == 23
    assert page("status=running")["total"] == 20 and page("status=interrupted")["total"] == 1
    assert client.post("/v1/tasks", json={"goal": "匿名", "request_id": str(uuid.uuid4())}).status_code == 401
    assert client.post(f"/v1/tasks/{task.task_id}/resume", json={}).status_code == 401


def test_new_default_applies_to_new_tasks_not_saved_checkpoints(client, owner, monkeypatch, charges):
    """Switch defaults by adding a provider; resume must keep its original ID.

    Provider IDs are stable references, not model-version snapshots. Editing an in-use
    provider record in place still needs a separate policy/compatibility check.
    """
    from fastapi import HTTPException

    default = {'id': 'provider-a'}
    available = {'provider-a', 'provider-b'}
    calls = []
    fail_once = {'yes': True}

    def resolve(_principal, requested=None):
        selected = requested or default['id']
        if selected not in available:
            raise HTTPException(400, '原模型不可用')
        return {'id': selected}

    def plan(_goal, **kw):
        calls.append(('plan', kw['provider_id']))
        return ['处理']

    def step(_step, **kw):
        calls.append(('step', kw['provider_id']))
        if fail_once['yes']:
            fail_once['yes'] = False
            raise RuntimeError('临时计算失败')
        return '结果'

    def summarize(**kw):
        calls.append(('summary', kw['provider_id']))
        return '完成'

    monkeypatch.setattr("app.task_router._resolve_agent_provider", resolve)
    monkeypatch.setattr(main.orchestrator.planner, 'plan', plan)
    monkeypatch.setattr(main.orchestrator.executor, 'execute_task', step)
    monkeypatch.setattr('app.agents.orchestrator.get_llm_response', summarize)
    first = create(client, owner)
    task_center.pool.shutdown()
    ts.restore()
    failed = read(client, owner, first)
    assert failed['checkpoint_id'] and failed['status'] == 'failed'
    default['id'] = 'provider-b'
    available.remove('provider-a')
    before = list(calls)
    resume = f'/v1/tasks/{first}/resume'
    body = {'checkpoint_id': failed['checkpoint_id']}
    assert client.post(resume, headers=owner, json=body).status_code == 400
    assert calls == before and len(charges) == 1
    assert read(client, owner, first)['checkpoint_id'] == failed['checkpoint_id']
    available.add('provider-a')
    assert client.post(resume, headers=owner, json=body).status_code == 202
    task_center.pool.shutdown()
    assert read(client, owner, first)['status'] == 'completed'
    second = create(client, owner)
    task_center.pool.shutdown()
    assert read(client, owner, second)['status'] == 'completed'
    assert calls == [('plan', 'provider-a'), ('step', 'provider-a'),
                     ('step', 'provider-a'), ('summary', 'provider-a'),
                     ('plan', 'provider-b'), ('step', 'provider-b'), ('summary', 'provider-b')]
    assert len(charges) == 3


@pytest.mark.parametrize("empty", [None, "", " \n\t"])
def test_empty_summary_is_not_completion_and_retries_only_summary(
        client, owner, monkeypatch, isolated, empty):
    calls = []
    reply = {"content": empty}
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["第一步"])

    def step(*a, **kw):
        calls.append("tool-side-effect")
        task_progress.before_tool()
        return "已保存的步骤结果"

    def summary(**kw):
        calls.append("summary")
        return reply["content"]

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", step)
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", summary)
    tid = create(client, owner)
    task_center.pool.shutdown()
    detail = read(client, owner, tid)
    assert detail["status"] == "failed"
    assert not detail["final_answer"]
    assert detail["phase"] == "summary" and detail["checkpoint_id"]
    assert detail["current_subtask"] == 1 and detail["step_results"] == ["已保存的步骤结果"]
    durable = json.loads(isolated.read_text("utf-8"))["tasks"][tid]
    assert durable["status"] == "failed" and durable["phase"] == "summary"
    assert durable["current_subtask"] == 1 and not durable["final_answer"]
    assert ts.restore() == 1
    checkpoint = read(client, owner, tid)["checkpoint_id"]
    reply["content"] = "汇总已经完成"
    assert client.post(f"/v1/tasks/{tid}/resume", headers=owner, json={
        "checkpoint_id": checkpoint}).status_code == 202
    task_center.pool.shutdown()
    assert calls == ["tool-side-effect", "summary", "summary"]
    assert read(client, owner, tid)["status"] == "completed"
    assert read(client, owner, tid)["final_answer"] == "汇总已经完成"


@pytest.mark.parametrize("tool_ran", [False, True])
def test_empty_step_cannot_advance_and_recovery_respects_tool_boundary(
        client, owner, monkeypatch, isolated, tool_ran):
    calls = []
    reply = {"content": " \n\t"}
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["第一步", "第二步"])

    def step(name, **kw):
        calls.append(name)
        if tool_ran:
            task_progress.before_tool()
        return reply["content"]

    def summary(**kw):
        calls.append("summary")
        return "已完成"

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", step)
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", summary)
    tid = create(client, owner)
    task_center.pool.shutdown()
    detail = read(client, owner, tid)
    assert detail["status"] == "failed"
    assert detail["current_subtask"] == 0 and detail["step_results"] == []
    assert calls == ["第一步"]
    durable = json.loads(isolated.read_text("utf-8"))["tasks"][tid]
    assert durable["status"] == "failed" and durable["current_subtask"] == 0
    assert durable["phase"] == ("tool" if tool_ran else "step") and durable["results"] == []
    assert ts.restore() == 1
    detail = read(client, owner, tid)
    if tool_ran:
        assert detail["phase"] == "tool" and not detail["checkpoint_id"]
        attempt = json.loads(isolated.read_text("utf-8"))["tasks"][tid]["attempt_id"]
        assert client.post(f"/v1/tasks/{tid}/resume", headers=owner, json={
            "checkpoint_id": attempt}).status_code == 409
        assert calls == ["第一步"]
    else:
        assert detail["phase"] == "step" and detail["checkpoint_id"]
        reply["content"] = "有效结果"
        assert client.post(f"/v1/tasks/{tid}/resume", headers=owner, json={
            "checkpoint_id": detail["checkpoint_id"]}).status_code == 202
        task_center.pool.shutdown()
        assert read(client, owner, tid)["status"] == "completed"
        assert calls == ["第一步", "第一步", "第二步", "summary"]


def test_real_task_agent_whitespace_response_stops_before_summary(client, owner, monkeypatch):
    calls = []

    def reply(*a, **kw):
        calls.append("step-response")
        return "  \n"

    def summarize(**kw):
        calls.append("summary")
        return "不应汇总空步骤"

    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["第一步"])
    monkeypatch.setattr("app.agents.task_agent.get_llm_response", reply)
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", summarize)
    tid = create(client, owner)
    task_center.pool.shutdown()
    detail = read(client, owner, tid)
    assert detail["status"] == "failed" and detail["current_subtask"] == 0
    assert detail["phase"] == "step" and detail["checkpoint_id"]
    assert calls == ["step-response"]


@pytest.mark.parametrize("write_failure", ["step_checkpoint", "completed_status"])
def test_write_failure_after_tool_keeps_safe_durable_recovery_boundary(
        client, owner, monkeypatch, isolated, write_failure):
    """A committed tool boundary must not be replayed after later writes fail."""
    calls = []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["有副作用的一步"])

    def step(*args, **kwargs):
        task_progress.before_tool()
        calls.append("tool")
        return "工具返回结果"

    def summary(**kwargs):
        calls.append("summary")
        return "汇总成功"

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", step)
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", summary)
    actual_write = ts._write_unlocked

    def faulty_write():
        for task in ts.task_store.values():
            if write_failure == "step_checkpoint" and task.phase == "summary":
                raise OSError("completed-step checkpoint disk failure")
            if write_failure == "completed_status" and task.status is ts.TaskStatus.COMPLETED:
                raise OSError("final status disk failure")
        actual_write()

    with monkeypatch.context() as disk:
        disk.setattr(ts, "_write_unlocked", faulty_write)
        tid = create(client, owner)
        task_center.pool.shutdown()
    durable = json.loads(isolated.read_text("utf-8"))["tasks"][tid]
    assert durable["status"] == "failed" and not durable["final_answer"]
    assert ts.restore() == 1
    detail = read(client, owner, tid)
    assert detail["status"] == "failed"
    if write_failure == "step_checkpoint":
        assert durable["phase"] == detail["phase"] == "tool"
        assert detail["current_subtask"] == 0 and not detail["checkpoint_id"]
        assert client.post(f"/v1/tasks/{tid}/resume", headers=owner, json={
            "checkpoint_id": durable["attempt_id"]}).status_code == 409
        assert calls == ["tool"]
    else:
        assert durable["phase"] == detail["phase"] == "summary"
        assert detail["current_subtask"] == 1 and detail["checkpoint_id"]
        assert client.post(f"/v1/tasks/{tid}/resume", headers=owner, json={
            "checkpoint_id": detail["checkpoint_id"]}).status_code == 202
        task_center.pool.shutdown()
        assert read(client, owner, tid)["status"] == "completed"
        assert calls == ["tool", "summary", "summary"]


def test_running_background_task_does_not_occupy_ordinary_chat_lane(
        client, owner, enforced, monkeypatch):
    """A real 202 worker may be held at a deterministic barrier while a user
    sends an ordinary message in a separate session. This is not a claim that
    two foreground SSE streams can share the native client's reconciliation slot.
    """
    entered, unblock = threading.Event(), threading.Event()

    def held_plan(*args, **kwargs):
        entered.set()
        assert unblock.wait(20)
        return ["整理资料"]

    monkeypatch.setattr(main.orchestrator.planner, "plan", held_plan)
    monkeypatch.setattr(main.orchestrator.executor, "execute_task",
                        lambda step, **kw: step + "已完成")
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response",
                        lambda **kw: "独立任务结果")
    other = enforced("后台任务乙")
    try:
        tid = create(client, owner)
        assert entered.wait(5), "the actual background worker never entered"
        assert read(client, owner, tid)["status"] == "running"
        assert client.get(f"/v1/tasks/{tid}", headers=other).status_code == 404
        created = client.post("/v1/sessions?model=fake-model", headers=owner)
        assert created.status_code == 200, created.text
        sid = created.json()["session_id"]
        payload = {"session_id": sid, "messages": [{"role": "user", "content": "普通聊天"}]}
        # No sleep to fake overlap: POST must return before the task's barrier
        # opens. The fixture's fake model owns no actual network or user data.
        chat = client.post("/v1/chat", headers=owner, json=payload)
        assert chat.status_code == 200, chat.text
        assert chat.json()["reply"] == "（测试回复）"
        assert not unblock.is_set()
        assert read(client, owner, tid)["status"] == "running"
        assert client.post(f"/v1/tasks/{tid}/cancel", headers=other).status_code == 404
        assert read(client, owner, tid)["status"] == "running"
        history = client.get(f"/v1/sessions/{sid}", headers=owner)
        assert history.status_code == 200
        assert any(m["content"] == "普通聊天" for m in history.json()["messages"])
        assert not any(m["content"] == "独立任务结果" for m in history.json()["messages"])
    finally:
        unblock.set()
        task_center.pool.shutdown()

    task = read(client, owner, tid)
    assert task["final_answer"] == "独立任务结果"
    assert client.get(f"/v1/tasks/{tid}", headers=other).status_code == 404
    history = client.get(f"/v1/sessions/{sid}", headers=owner).json()["messages"]
    assert not any(m["content"] == "独立任务结果" for m in history)


def test_background_step_and_repeated_chat_sessions_overlap_with_scoped_cancel(
        client, owner, enforced, monkeypatch):
    """A running real worker is held across repeated real HTTP chat requests.

    Each synthetic session has its own sequential messages, while three
    sessions run in separate client threads. No device/ROM timing asserted.
    """
    entered, release_step = threading.Event(), threading.Event()
    seen_steps = []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["第一步", "禁止第二步"])

    def blocked_step(step, **kwargs):
        seen_steps.append(step)
        entered.set()
        assert release_step.wait(20), "task barrier timed out"
        return "独立任务结果"

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", blocked_step)
    other = enforced("并发任务乙")
    sessions = []
    try:
        tid = create(client, owner)
        assert entered.wait(5), "actual task worker never entered step"
        for headers in (owner, owner, other):
            response = client.post("/v1/sessions?model=fake-model", headers=headers)
            assert response.status_code == 200, response.text
            sessions.append((headers, response.json()["session_id"]))
        start = threading.Barrier(len(sessions))

        def chat_session(index):
            headers, sid = sessions[index]
            start.wait(timeout=5)
            for turn in range(3):
                message = f"fixture-{index}-turn-{turn}"
                response = client.post("/v1/chat", headers=headers, json={
                    "session_id": sid, "messages": [{"role": "user", "content": message}]})
                assert response.status_code == 200, response.text
                assert response.json()["reply"] == "（测试回复）"
            return sid

        with ThreadPoolExecutor(max_workers=len(sessions)) as workers:
            futures = [workers.submit(chat_session, i) for i in range(len(sessions))]
            assert {f.result(timeout=15) for f in futures} == {s for _, s in sessions}
        assert not release_step.is_set()
        assert seen_steps == ["第一步"]
        assert read(client, owner, tid)["status"] == "running"
        assert client.get(f"/v1/tasks/{tid}", headers=other).status_code == 404
        assert client.post(f"/v1/tasks/{tid}/cancel", headers=other).status_code == 404
        assert read(client, owner, tid)["status"] == "running"
        for index, (headers, sid) in enumerate(sessions):
            response = client.get(f"/v1/sessions/{sid}", headers=headers)
            assert response.status_code == 200
            messages = response.json()["messages"]
            assert [m["content"] for m in messages if m["role"] == "user"] == [
                f"fixture-{index}-turn-{turn}" for turn in range(3)]
            assert all(m["content"] != "独立任务结果" for m in messages)
            wrong_headers = other if headers == owner else owner
            assert client.get(f"/v1/sessions/{sid}", headers=wrong_headers).status_code == 404

        stop = client.post(f"/v1/tasks/{tid}/cancel", headers=owner)
        assert stop.status_code == 200
        assert stop.json()["status"] == "stopping"
        # Owner cancellation doesn't cancel an ordinary chat in their own session.
        response = client.post("/v1/chat", headers=owner, json={
            "session_id": sessions[0][1], "messages": [
                {"role": "user", "content": "fixture-after-stop"}]})
        assert response.status_code == 200, response.text
        assert response.json()["reply"] == "（测试回复）"
        assert read(client, owner, tid)["stop_requested"]
    finally:
        release_step.set()
        task_center.pool.shutdown()

    assert seen_steps == ["第一步"]
    assert read(client, owner, tid)["status"] == "cancelled"
    after = client.get(f"/v1/sessions/{sessions[0][1]}", headers=owner).json()["messages"]
    assert [m["content"] for m in after if m["role"] == "user"][-1] == "fixture-after-stop"


def test_activity_sort_is_opt_in_on_real_owner_route(client, owner, monkeypatch):
    from datetime import datetime
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    def add(goal, status, hour, user=uid, interrupted=False):
        task = ts.Task(goal, user_id=user)
        task.created_at = "2026-11-01T00:00:00"
        task.status = status
        task.interrupted_by_restart = interrupted
        monkeypatch.setattr(ts, "_now", lambda: datetime(2026, 12, 1, hour))
        ts.task_store[task.task_id] = task
        return task
    add("完成", ts.TaskStatus.COMPLETED, 12)
    add("执行", ts.TaskStatus.RUNNING, 9)
    add("中断", ts.TaskStatus.RUNNING, 11, interrupted=True)
    add("等待", ts.TaskStatus.WAITING_USER, 8)
    add("别人的", ts.TaskStatus.RUNNING, 16, user="other")
    def page(sort, offset=0):
        response = client.get("/v1/tasks", headers=owner, params={
            "mine": "true", "limit": 2, "activity_sort": sort, "offset": offset})
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 4 and body["waiting_total"] == 1
        assert body["activity_sort"] == sort
        assert all(task["user_id"] == uid for task in body["tasks"])
        return [task["goal"] for task in body["tasks"]]
    assert page("status") + page("status", 2) == ["等待", "执行", "完成", "中断"]
    assert page("updated") + page("updated", 2) == ["完成", "中断", "执行", "等待"]
    legacy = client.get("/v1/tasks?mine=true&limit=20", headers=owner).json()
    assert "activity_sort" not in legacy and legacy["tasks"][0]["goal"] == "等待"
