"""Actual durable stop decisions at model/tool hand-off boundaries."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import uuid

import pytest

from app.agents import task_store as store, task_followups
from app.core import task_progress


@pytest.fixture
def running_task(tmp_path, monkeypatch):
    old = dict(store.task_store)
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    store.restore()
    task = store.Task("test", user_id="owner", provider_id="route")
    task.request_id, task.attempt_id = str(uuid.uuid4()), str(uuid.uuid4())
    task.steering_session_id = str(uuid.uuid4())
    task.set_status(store.TaskStatus.RUNNING, persist=False, phase="step")
    store.task_store[task.task_id] = task
    assert store.claim_execution(task.task_id)
    try:
        yield task
    finally:
        store.release_execution(task.task_id)
        store.task_store.clear()
        for tid, original in old.items():
            dict.__setitem__(store.task_store, tid, original)


@pytest.mark.parametrize("phase", ["plan", "step", "tool"])
def test_stop_wins_before_new_handoff(running_task, phase):
    task = running_task
    store.checkpoint(task, phase=phase)
    assert store.cancel_task(task) == "stopping"
    assert not task_followups.accepts_input(task)
    with task_progress.track(task):
        for action in (task_progress.before_model, task_progress.before_tool):
            with pytest.raises(task_progress.TaskStopRequested):
                action()
    assert task.phase == phase
    task.mark_cancelled()
    store.release_execution(task.task_id)
    store.restore()
    assert store.get_task(task.task_id).status is store.TaskStatus.CANCELLED


def test_stop_does_not_interrupt_existing_tool_but_prevents_next_call(running_task):
    task = running_task
    entered, release = Event(), Event()
    calls = []

    def worker():
        with task_progress.track(task):
            task_progress.before_tool()
            calls.append("first tool started")
            entered.set()
            assert release.wait(5)
            calls.append("first tool returned")
            with pytest.raises(task_progress.TaskStopRequested):
                task_progress.before_model()
            with pytest.raises(task_progress.TaskStopRequested):
                task_progress.before_tool()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        assert entered.wait(5)
        try:
            assert task.phase == "tool"
            assert store.cancel_task(task) == "stopping"
            assert not future.done()
        finally:
            release.set()
        future.result(5)
    assert calls == ["first tool started", "first tool returned"]


def test_old_synchronous_contract_and_protected_phases_unchanged(running_task):
    task = running_task
    for phase in ("answer", "summary"):
        store.checkpoint(task, phase=phase)
        assert store.cancel_task(task) == "executing"
        assert not task.stop_requested
        with task_progress.track(task):
            task_progress.before_model()
    # The task-progress helper is a no-op outside a tracked worker.
    task_progress.before_model()
    task_progress.before_tool()
