"""Durable task activity timestamps and owner-scoped, pre-pagination ordering."""
from datetime import datetime
import json

import pytest

from app.agents import task_store as ts
from app.task_service import TaskService


@pytest.fixture
def isolated_activity(tmp_path, monkeypatch):
    path = tmp_path / "tasks.json"
    monkeypatch.setenv("TASKS_DB_PATH", str(path))
    ts.restore()
    yield path
    ts.task_store.clear()


def test_activity_time_is_durable_only_and_failed_writes_do_not_advance(
        isolated_activity, monkeypatch):
    first, second, failed = (datetime(2026, 12, 1, hour) for hour in (9, 10, 11))
    now = [first]
    monkeypatch.setattr(ts, "_now", lambda: now[0])
    task = ts.Task("task", user_id="mine")
    assert task.updated_at is None
    ts.task_store[task.task_id] = task
    assert task.updated_at == first.isoformat()
    now[0] = second
    task.set_status(ts.TaskStatus.RUNNING)
    assert task.updated_at == second.isoformat()
    task.set_status(ts.TaskStatus.COMPLETED)
    before = isolated_activity.read_bytes()
    now[0] = failed
    service = TaskService(ts, None)
    row = service.list_tasks(user_id="mine", is_admin=False, mine=True, status="",
                             offset=0, limit=20, activity_sort="updated")["tasks"][0]
    assert row["updated_at"] == second.isoformat()
    assert isolated_activity.read_bytes() == before
    with monkeypatch.context() as mp:
        def fail():
            raise OSError("disk full")
        mp.setattr(ts, "_write_unlocked", fail)
        with pytest.raises(OSError):
            ts.checkpoint(task, final_answer="not persisted")
    assert task.updated_at == second.isoformat() and task.final_answer is None
    assert isolated_activity.read_bytes() == before
    ts.restore()
    assert ts.get_task(task.task_id).updated_at == second.isoformat()


def test_old_completed_history_has_no_invented_update_time(isolated_activity, monkeypatch):
    task = ts.Task("historical", user_id="mine")
    task.status = ts.TaskStatus.COMPLETED
    assert "updated_at" not in task.to_dict()
    isolated_activity.write_text(json.dumps({"tasks": {task.task_id: task.to_dict()}}))
    ts.restore()
    restored = ts.get_task(task.task_id)
    assert restored.updated_at is None and "updated_at" not in restored.to_dict()
    unknown = TaskService(ts, None).list_tasks(
        user_id="mine", is_admin=False, mine=True, status="", offset=0, limit=20,
        activity_sort="updated")
    assert unknown["tasks"][0]["updated_at"] is None
    assert unknown["tasks"][0]["created_at"] == task.created_at
    malformed = dict(task.to_dict(), updated_at="not-a-date")
    assert ts.Task.from_dict(malformed).updated_at is None


def test_activity_order_is_global_and_owner_scoped_with_legacy_default(
        isolated_activity, monkeypatch):
    def task(name, status, when, owner="mine", interrupted=False):
        item = ts.Task(name, user_id=owner)
        item.status = status
        item.interrupted_by_restart = interrupted
        # old creation order intentionally differs from real durable update order
        item.created_at = "2026-11-01T00:00:00"
        monkeypatch.setattr(ts, "_now", lambda: datetime(2026, 12, 1, when))
        ts.task_store[item.task_id] = item
        return item
    done = task("completed-latest", ts.TaskStatus.COMPLETED, 12)
    ts.checkpoint(done, final_answer="真实结果 " + "x" * 130)
    task("running-old", ts.TaskStatus.RUNNING, 9)
    task("waiting", ts.TaskStatus.WAITING_USER, 8)
    task("failed", ts.TaskStatus.FAILED, 11)
    task("interrupted", ts.TaskStatus.RUNNING, 10, interrupted=True)
    task("private", ts.TaskStatus.WAITING_USER, 16, owner="other")
    service = TaskService(ts, None)

    def page(sort=None, offset=0, status=""):
        return service.list_tasks(user_id="mine", is_admin=True, mine=True, status=status,
                                  offset=offset, limit=2, activity_sort=sort)
    def names(page):
        return [item["goal"] for item in page["tasks"]]
    assert page("status")["total"] == 5
    assert page("status")["waiting_total"] == 1
    assert page("status")["activity_sort"] == "status"
    assert names(page("status")) + names(page("status", 2)) + names(page("status", 4)) == [
        "waiting", "running-old", "completed-latest", "failed", "interrupted"]
    assert page("updated")["tasks"][0]["activity_summary"] == ("真实结果 " + "x" * 130)[:120] + "…"
    assert "activity_summary" not in page()["tasks"][0]
    admin_list = service.list_tasks(user_id="mine", is_admin=True, mine=False, status="",
                                    offset=0, limit=20, activity_sort="updated")
    assert "activity_sort" not in admin_list
    assert all("activity_summary" not in row for row in admin_list["tasks"])
    assert names(page("updated")) + names(page("updated", 2)) + names(page("updated", 4)) == [
        "completed-latest", "failed", "interrupted", "running-old", "waiting"]
    assert names(page("updated", status="running")) == ["running-old"]
    assert "activity_sort" not in page()
    assert "activity_sort" not in page("future-unknown-sort")
    assert names(page())[0] == "waiting"


def test_restore_marks_real_interruption_once_not_every_read_or_restart(
        isolated_activity, monkeypatch):
    first = datetime(2026, 12, 1, 9)
    monkeypatch.setattr(ts, "_now", lambda: first)
    task = ts.Task("running", user_id="mine")
    task.status = ts.TaskStatus.RUNNING
    ts.task_store[task.task_id] = task
    second = datetime(2026, 12, 1, 10)
    monkeypatch.setattr(ts, "_now", lambda: second)
    ts.restore()
    row = ts.get_task(task.task_id)
    assert row.interrupted_by_restart and row.updated_at == second.isoformat()
    before = isolated_activity.read_bytes()
    monkeypatch.setattr(ts, "_now", lambda: datetime(2026, 12, 1, 11))
    ts.restore()
    assert ts.get_task(task.task_id).updated_at == second.isoformat()
    assert isolated_activity.read_bytes() == before
