"""Durable outbox and conversation append: offline, crash and stale history races."""
from concurrent.futures import ThreadPoolExecutor
import json
import uuid

import pytest

from app.agents import task_store as store, task_result_publication as publication
from app.task_center import TaskPool
from app.session.session_store import SessionStore, SessionMessageConflict


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    old = dict(store.task_store)
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    store.restore()
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    sid = sessions.create("model", "owner")["session_id"]

    def complete(*, session=sid, user="owner", status=store.TaskStatus.COMPLETED, final="verified final",
                 task_id=None):
        task = store.Task("goal", user_id=user, provider_id="model")
        if task_id is not None:
            task.task_id = task_id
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


def test_restart_reconciliation_rotates_past_failed_results(outbox, monkeypatch):
    sessions, sid, complete, path = outbox
    other_sid = sessions.create("model", "other")["session_id"]
    blocked = [complete(task_id=str(uuid.UUID(int=i + 1))).task_id for i in range(50)]
    healthy = complete(task_id=str(uuid.UUID(int=51)), session=other_sid, user="other")
    # Restart from the durable outbox, before any result publication.
    store.restore()
    reopened = SessionStore(str(path / "sessions.json"))
    pool = TaskPool()
    pool.configure_result_reconciliation(lambda: reopened)
    actual_flush = reopened._flush
    attempts = []

    def failing_selected_flush():
        # Inject a repeatable, result-specific failure at the actual SessionStore
        # atomic write boundary. Its rollback + task outbox must remain intact.
        receipts = reopened._sessions[sid].get("task_result_receipts") or {}
        if receipts:
            attempts.append(next(iter(receipts)))
            raise OSError("synthetic selected result write failure")
        attempts.append(healthy.task_id)
        actual_flush()

    try:
        with monkeypatch.context() as fault:
            fault.setattr(reopened, "_flush", failing_selected_flush)
            pool.reconcile_results()
            assert attempts == blocked  # a single cycle remains bounded to 50
            assert reopened.get(sid, "owner")["messages"] == []
            assert reopened.get(other_sid, "other")["messages"] == []
            assert len(publication.pending_ids(limit=51)) == 51

            pool.reconcile_results()
            assert len(attempts) == 100
            assert healthy.task_id in attempts[50:]
            messages = reopened.get(other_sid, "other")["messages"]
            assert len(messages) == 1
            assert messages[0]["content"] == healthy.final_answer
            assert messages[0]["task_result_id"] == healthy.task_id
            assert store.get_task(healthy.task_id).result_publication == "published"
            assert reopened.get(sid, "owner")["messages"] == []

        # Once the fault recovers, all previously blocked rows can publish.
        pool.reconcile_results()
        assert not publication.pending_ids()
        store.restore()
        persisted = SessionStore(str(path / "sessions.json"))
        results = persisted.get(sid, "owner")["messages"]
        assert len(results) == 50
        assert {row["task_result_id"] for row in results} == set(blocked)
        pool.configure_result_reconciliation(lambda: persisted)
        pool.reconcile_results()
        assert SessionStore(str(path / "sessions.json")).get(other_sid, "other")["messages"] == messages
        assert len(SessionStore(str(path / "sessions.json")).get(sid, "owner")["messages"]) == 50
        assert all(store.get_task(tid).result_publication == "published" for tid in blocked)
    finally:
        pool.shutdown()


def test_pending_batch_can_wrap_when_cursor_is_no_longer_pending(outbox):
    _, _, complete, _ = outbox
    ids = [str(uuid.UUID(int=i)) for i in (1, 2, 3, 4)]
    # Insertion order is not relied on by the cursor.
    for tid in reversed(ids):
        complete(task_id=tid)
    assert publication.pending_ids(limit=2, after=None) == ids[:2]
    assert store.delete_task(ids[1])
    assert publication.pending_ids(limit=2, after=ids[1]) == ids[2:]
    assert publication.pending_ids(limit=2, after=ids[3]) == [ids[0], ids[2]]
    assert publication.pending_ids(limit=10, after=ids[3]) == [ids[0], *ids[2:]]
    # New arrivals on either side of a completed batch's cursor must be
    # considered, along with older entries, without requiring a cursor row.
    before = str(uuid.UUID(int=0))
    after = str(uuid.UUID(int=5))
    complete(task_id=after)
    complete(task_id=before)
    assert publication.pending_ids(limit=2, after=ids[3]) == [after, before]
    assert publication.pending_ids(limit=2, after=before) == [ids[0], ids[2]]
    assert publication.pending_ids(limit=10, after=ids[3]) == [after, before, ids[0], *ids[2:]]
    assert publication.pending_ids(limit=0, after=ids[3]) == []


def test_new_process_retry_cursor_advances_even_when_first_batch_never_published(outbox, monkeypatch):
    """FEI-17 follow-up: durable scheduling position survives an interrupted scan.

    Actual TaskStore and SessionStore remain authoritative. No task is marked
    done by the scheduling cursor and no real model is invoked.
    """
    sessions, sid, complete, path = outbox
    blocked = [complete(task_id=str(uuid.UUID(int=i+1))).task_id for i in range(50)]
    target = sessions.create("model", "other")["session_id"]
    healthy = complete(task_id=str(uuid.UUID(int=51)), session=target, user="other")
    store.restore()
    first = TaskPool()
    first.configure_result_reconciliation(lambda: sessions)

    class InterruptedScan(RuntimeError):
        pass

    with monkeypatch.context() as fault:
        fault.setattr(first, "_publish_result",
                      lambda *_: (_ for _ in ()).throw(InterruptedScan("synthetic process loss")))
        try:
            with pytest.raises(InterruptedScan):
                first.reconcile_results()
        finally:
            first.shutdown()
    assert len(publication.pending_ids(limit=51)) == 51
    assert sessions.get(sid, "owner")["messages"] == []
    store.restore()
    reopened = SessionStore(str(path / "sessions.json"))
    second = TaskPool()
    second.configure_result_reconciliation(lambda: reopened)
    actual_flush = reopened._flush
    def failing_selected_flush():
        if reopened._sessions[sid].get("task_result_receipts"):
            raise OSError("synthetic selected result write failure")
        actual_flush()
    try:
        with monkeypatch.context() as fault:
            fault.setattr(reopened, "_flush", failing_selected_flush)
            second.reconcile_results()
        receipt = reopened.get(target,"other")["messages"]
        assert len(receipt) == 1 and receipt[0]["task_result_id"] == healthy.task_id
        assert reopened.get(sid,"owner")["messages"] == []
        assert len(publication.pending_ids(limit=51)) == 50
        second.reconcile_results()
        assert not publication.pending_ids()
        assert {m["task_result_id"] for m in reopened.get(sid,"owner")["messages"]} == set(blocked)
        assert reopened.get(target,"other")["messages"] == receipt
    finally:
        second.shutdown()
