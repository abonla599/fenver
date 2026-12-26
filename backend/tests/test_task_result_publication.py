"""Durable outbox and conversation append: offline, crash and stale history races."""
from concurrent.futures import ThreadPoolExecutor
import json
import uuid

import pytest

from app.agents import task_store as store, task_result_publication as publication
from app.session.session_store import SessionStore, SessionMessageConflict


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    old = dict(store.task_store)
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    store.restore()
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    sid = sessions.create("model", "owner")["session_id"]

    def complete(*, session=sid, user="owner", status=store.TaskStatus.COMPLETED, final="verified final"):
        task = store.Task("goal", user_id=user, provider_id="model")
        task.request_id, task.attempt_id = str(uuid.uuid4()), str(uuid.uuid4())
        task.steering_session_id = session
        task.set_status(store.TaskStatus.RUNNING, persist=False, phase="summary")
        task.set_status(status, persist=False,
                        **({"final_answer": final} if status is store.TaskStatus.COMPLETED else {}))
        store.task_store[task.task_id] = task
        return task
    try:
        yield sessions, sid, complete, tmp_path
    finally:
        store.task_store.clear()
        for tid, task in old.items():
            dict.__setitem__(store.task_store, tid, task)


def test_concurrent_delivery_appends_one_actual_assistant_bubble(outbox):
    sessions, sid, complete, path = outbox
    task = complete()
    assert publication.detail(task) == {"status": "pending", "message_ref": None}
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda _: publication.publish(task.task_id, sessions), range(12)))
    assert outcomes.count("published") == 1
    assert outcomes.count(None) == 11
    actual = sessions.get(sid, "owner")
    assert len(actual["messages"]) == 1
    bubble = actual["messages"][0]
    assert bubble["content"] == task.final_answer and bubble["role"] == "assistant"
    assert bubble["task_result_id"] == task.task_id
    assert bubble["message_id"] == bubble["message_ref"] == task.result_message_ref
    assert actual["task_result_receipts"] == {task.task_id: bubble["message_ref"]}
    assert "task_result_receipts" not in sessions.public(actual)
    assert sessions.get(sid, "someone") is None
    assert publication.detail(task) == {"status": "published", "message_ref": bubble["message_ref"]}
    assert task.status is store.TaskStatus.COMPLETED
    store.restore()
    restored = store.get_task(task.task_id)
    assert restored.result_publication == "published"
    assert publication.publish(task.task_id, SessionStore(str(path / "sessions.json"))) is None
    assert len(SessionStore(str(path / "sessions.json")).get(sid, "owner")["messages"]) == 1


def test_crash_between_session_commit_and_task_receipt_never_duplicates(outbox, monkeypatch):
    sessions, sid, complete, path = outbox
    task = complete()
    with monkeypatch.context() as fault:
        fault.setattr(store, "_write_unlocked",
                      lambda: (_ for _ in ()).throw(OSError("task disk")))
        with pytest.raises(OSError):
            publication.publish(task.task_id, sessions)
    assert task.result_publication is None
    first = sessions.get(sid, "owner")["messages"]
    assert len(first) == 1
    # Simulate process restart: session receipt is durable, outbox remains
    # completed and pending. The next reconciliation must not append a second.
    store.restore()
    reopened = SessionStore(str(path / "sessions.json"))
    assert publication.pending_ids() == [task.task_id]
    assert publication.publish(task.task_id, reopened) == "published"
    assert reopened.get(sid, "owner")["messages"] == first
    assert publication.publish(task.task_id, reopened) is None


def test_failed_session_write_rolls_back_both_bubble_and_receipt(outbox, monkeypatch):
    sessions, sid, complete, _ = outbox
    task = complete()
    with monkeypatch.context() as fault:
        fault.setattr(sessions, "_flush", lambda: (_ for _ in ()).throw(OSError("session disk")))
        with pytest.raises(OSError):
            publication.publish(task.task_id, sessions)
    record = sessions.get(sid, "owner")
    assert record["messages"] == [] and "task_result_receipts" not in record
    assert task.result_publication is None and task.status is store.TaskStatus.COMPLETED
    assert publication.publish(task.task_id, sessions) == "published"
    assert len(sessions.get(sid, "owner")["messages"]) == 1


def test_deleted_or_wrong_owner_session_never_recreated_and_no_failed_bubble(outbox):
    sessions, sid, complete, _ = outbox
    wrong = complete(user="other")
    assert publication.publish(wrong.task_id, sessions) == "session_missing"
    assert sessions.get(sid, "owner")["messages"] == []
    failed = complete(status=store.TaskStatus.FAILED)
    cancelled = complete(status=store.TaskStatus.CANCELLED)
    for task in (failed, cancelled):
        assert publication.publish(task.task_id, sessions) is None
        assert publication.detail(task)["status"] == "not_ready"
    assert sessions.get(sid, "owner")["messages"] == []
    done = complete()
    assert sessions.delete(sid, "owner")
    assert publication.publish(done.task_id, sessions) == "session_missing"
    assert publication.publish(done.task_id, sessions) is None
    assert sessions.get(sid, "owner") is None


def test_stale_history_put_cannot_erase_or_relabel_async_result(outbox):
    sessions, sid, complete, _ = outbox
    sessions.add_chat_user_message(sid, "owner", "first", source_provider_id="route")
    stale = sessions.get(sid, "owner")["messages"]
    task = complete()
    publication.publish(task.task_id, sessions)
    sessions.add_message(sid, "owner", "user", "later")
    actual = sessions.get(sid, "owner")["messages"]
    assert sessions.replace(sid, "owner", [stale[0], actual[-1]])
    kept = sessions.get(sid, "owner")["messages"]
    assert kept == actual  # server bubble reinserted before its later anchor
    changed = [dict(m, content="fake") if m.get("task_result_id") else m for m in kept]
    with pytest.raises(SessionMessageConflict):
        sessions.replace(sid, "owner", changed)
    assert sessions.get(sid, "owner")["messages"] == actual
    assert publication.publish(task.task_id, sessions) is None


def test_forged_existing_message_id_is_not_publication_proof(outbox):
    sessions, sid, complete, _ = outbox
    task = complete()
    ref = sessions.task_result_ref(sid, "owner", task.task_id)
    assert sessions.replace(sid, "owner", [
        {"role": "assistant", "content": "forged", "message_id": ref,
         "task_result_id": task.task_id}])
    assert publication.publish(task.task_id, sessions) == "conflict"
    messages = sessions.get(sid, "owner")["messages"]
    assert len(messages) == 1 and messages[0]["content"] == "forged"
    assert "task_result_id" not in messages[0]
    assert publication.detail(task)["message_ref"] is None
