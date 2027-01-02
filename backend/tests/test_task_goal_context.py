"""A persisted parent goal must reach every actual background step model call."""
from copy import deepcopy
import json
import uuid

import pytest

from app.agents import task_agent, task_store as store
from app.core import task_progress
from app.core.limits import MAX_MESSAGE_CHARS


GOAL = '制作实验报告；不上传附件，不发送邮件；最终产物必须为本地草稿。'


@pytest.fixture
def task(tmp_path, monkeypatch):
    old = dict(store.task_store)
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    store.restore()
    row = store.Task(GOAL, ["整理资料", "制作报告"], user_id="owner",
                     provider_id="route")
    row.request_id, row.attempt_id = str(uuid.uuid4()), str(uuid.uuid4())
    row.set_status(store.TaskStatus.RUNNING, persist=False, phase="step")
    store.task_store[row.task_id] = row
    assert store.claim_execution(row.task_id)
    try:
        yield row
    finally:
        store.release_execution(row.task_id)
        store.task_store.clear()
        for tid, original in old.items():
            dict.__setitem__(store.task_store, tid, original)


def _agent(owner="owner", route="route"):
    return task_agent.TaskAgent("test", None, [], {}, user_id=owner, provider_id=route)


def _calls(monkeypatch):
    calls = []

    def reply(model, messages, **kwargs):
        calls.append((deepcopy(messages), kwargs))
        return "synthetic step result"

    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    return calls


def _assert_goal(call, step, text=GOAL):
    messages, kwargs = call
    assert kwargs["user_id"] == "owner" and kwargs["provider_id"] == "route"
    assert sum(m["content"].count(json.dumps(text, ensure_ascii=False)) for m in messages) == 1
    user = [m["content"] for m in messages if m["role"] == "user"]
    assert any("用户原始目标" in m and json.dumps(text, ensure_ascii=False) in m for m in user)
    assert all(text not in m["content"] for m in messages if m["role"] == "system")
    assert any("当前计划步骤" in m and step in m for m in user)
    assert any("不代表新增授权" in m for m in user)


def test_every_step_includes_exact_user_goal_even_without_linked_session(task, monkeypatch):
    calls = _calls(monkeypatch)
    assert task.steering_session_id is None
    with task_progress.track(task):
        assert _agent().run("整理资料") == "synthetic step result"
        assert _agent().run("制作报告") == "synthetic step result"
    assert len(calls) == 2
    _assert_goal(calls[0], "整理资料")
    _assert_goal(calls[1], "制作报告")


@pytest.mark.parametrize("owner,route",[("other","route"),("owner","other")])
def test_tracked_goal_cannot_cross_owner_or_provider(task, monkeypatch, owner, route):
    calls = _calls(monkeypatch)
    with task_progress.track(task), pytest.raises(task_progress.ProgressWriteError):
        _agent(owner, route).run("candidate step")
    assert calls == []


def test_original_goal_restored_from_real_disk_with_new_attempt(task, monkeypatch):
    calls = _calls(monkeypatch)
    store.release_execution(task.task_id)
    store.restore()
    recovered = store.get_task(task.task_id)
    assert recovered is not task and recovered.goal == GOAL
    assert recovered.interrupted_by_restart
    # Mirror existing explicit re-admission rather than treating restore as live.
    recovered.set_status(store.TaskStatus.RUNNING, attempt_id=str(uuid.uuid4()))
    assert store.claim_execution(recovered.task_id)
    with task_progress.track(recovered):
        assert _agent().run("恢复后的步骤") == "synthetic step result"
    _assert_goal(calls[0], "恢复后的步骤")


@pytest.mark.parametrize("goal",[None,"  ","x"*(MAX_MESSAGE_CHARS+1)], ids=["missing","blank","oversize"])
def test_invalid_persisted_goal_blocks_model_without_truncation(task, monkeypatch, goal):
    calls = _calls(monkeypatch)
    store.checkpoint(task,goal=goal)
    with task_progress.track(task), pytest.raises(task_progress.ProgressWriteError):
        _agent().run("do not execute")
    assert calls == []


def test_direct_untracked_task_agent_keeps_old_prompt(monkeypatch):
    calls = _calls(monkeypatch)
    assert _agent().run("direct task") == "synthetic step result"
    assert "用户任务: direct task" in calls[0][0][-1]["content"]
    assert "用户原始目标" not in calls[0][0][-1]["content"]


def test_released_task_cannot_use_old_goal_context(task, monkeypatch):
    calls = _calls(monkeypatch)
    store.release_execution(task.task_id)
    with task_progress.track(task), pytest.raises(task_progress.ProgressWriteError):
        _agent().run("stale step")
    assert calls == []

@pytest.mark.parametrize("field,new_value", [("goal","new goal"),("attempt_id","new attempt")])
def test_goal_or_attempt_changed_while_model_running_blocks_stale_proposal(
        task, monkeypatch, field, new_value):
    calls = []
    tools = []

    def reply(model, messages, **kwargs):
        calls.append(deepcopy(messages))
        store.checkpoint(task, **{field:new_value})
        return '<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>'

    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    monkeypatch.setattr(task_agent, "execute_tool_detailed",
                        lambda *a, **kw: tools.append(a))
    with task_progress.track(task), pytest.raises(task_progress.ProgressWriteError):
        _agent().run("planned calculation")
    assert len(calls) == 1 and tools == []
    assert task.phase == "step"


def test_goal_changes_during_tool_preflight_are_rejected_before_handoff(task, monkeypatch):
    tools = []
    monkeypatch.setattr(task_agent, "get_llm_response",
                        lambda *a, **kw: '<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>')
    def change(*args):
        store.checkpoint(task,goal="revised goal")
    monkeypatch.setattr(task_agent, "check_tool", change)
    monkeypatch.setattr(task_agent, "execute_tool_detailed",
                        lambda *a, **kw: tools.append(a))
    with task_progress.track(task), pytest.raises(task_progress.ProgressWriteError):
        _agent().run("planned calculation")
    assert tools == [] and task.phase == "step"


def test_maximum_valid_goal_is_preserved_not_truncated(task, monkeypatch):
    calls = _calls(monkeypatch)
    full="始"+"文"*(MAX_MESSAGE_CHARS-2)+"末"
    store.checkpoint(task,goal=full)
    with task_progress.track(task):
        _agent().run("one bounded step")
    assert len(calls)==1
    _assert_goal(calls[0],"one bounded step",full)
