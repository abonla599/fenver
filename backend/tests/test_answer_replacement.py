"""Synthetic replacement contract on the real file store. No provider/network."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app.core import atomic_write
from app.session.answer_replacement import TextOutcome, regenerate_answer
from app.session.regeneration import RegenerationConflict
from app.session.regeneration_claim import (
    FIELD, begin_regeneration, observe_regeneration, settle_regeneration,
)
from app.session.session_store import SessionStore


def uid():
    return str(uuid4())


def snapshot(store, args):
    return store.get(args["session_id"], "alice")


def call(store, args, produce=None):
    async def forbidden(run):
        pytest.fail("unexpected provider dispatch")
    return asyncio.run(regenerate_answer(store, **args, produce=produce or forbidden))


@pytest.fixture
def pair(tmp_path):
    store = SessionStore(str(tmp_path / "session.json"))
    sid = store.create("fake", "alice")["session_id"]
    ref = store.add_chat_user_message(sid, "alice", "question", source_provider_id="fake")
    store.publish_task_result(sid, "alice", "first", "notice")
    v1 = dict(principal_id="alice", session_id=sid, operation_id=uid(),
              context_digest="a"*64, run_id=uid())
    begin_regeneration(store, **v1, message_id=uid(), user_message_ref=ref,
                       base_revision=store.history_revision(sid, store.get(sid, "alice")))
    receipt = settle_regeneration(store, **v1, status="completed", content="old")
    return store, dict(principal_id="alice", session_id=sid, operation_id=uid(),
                       user_ref=ref, assistant_ref=receipt.answer_ref, provider_id="fake",
                       context_digest="b"*64,
                       base_revision=store.history_revision(sid, store.get(sid, "alice")))


def test_concurrent_single_dispatch_replay_and_chain(pair):
    store, args = pair
    sid = args["session_id"]
    old = snapshot(store, args)["messages"]
    calls = []
    barrier = Barrier(8)

    async def producer(run):
        calls.append(run)
        assert run.messages == (("user", "question"),)
        durable = snapshot(SessionStore(store.path), args)
        assert durable["messages"] == old
        row = durable[FIELD][args["operation_id"]]
        assert row["status"] == "dispatched"
        with pytest.raises(RegenerationConflict):
            settle_regeneration(store, principal_id="alice", session_id=sid,
                                operation_id=args["operation_id"], run_id=run.run_id,
                                context_digest=row["context_digest"], status="failed")
        with pytest.raises(RegenerationConflict):
            await regenerate_answer(store, **{**args, "operation_id": uid()}, produce=producer)
        assert store.publish_task_result(sid, "alice", "second", "task")[0] == "published"
        assert store.publish_automation_notice(sid, "alice", "plan", "event", "auto")[0] == "published"
        return TextOutcome("completed", "new")

    def worker(_):
        barrier.wait(timeout=10)
        return call(store, args, producer)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(8)))
    assert len(calls) == 1
    assert {r.run_id for r in results} == {calls[0].run_id}
    reopened = SessionStore(store.path)
    receipt = call(reopened, args)
    assert receipt.status == "completed" and receipt.answer_ref != args["assistant_ref"]
    saved = snapshot(reopened, args)
    rows = saved["messages"]
    assert rows[:2] == old[:2]
    assert [m["content"] for m in rows[2:]] == ["new", "task", "auto"]
    assert rows[2]["message_ref"] == receipt.answer_ref
    assert rows[2]["message_id"] == calls[0].message_id
    assert FIELD not in reopened.public(saved)
    with pytest.raises(RegenerationConflict):
        call(reopened, {**args, "assistant_ref": receipt.answer_ref})
    with pytest.raises(RegenerationConflict):
        observe_regeneration(reopened, principal_id="alice", session_id=sid,
                             operation_id=args["operation_id"], base_revision=args["base_revision"],
                             user_message_ref=args["user_ref"])

    async def next_answer(run):
        return TextOutcome("completed", "again")

    again = dict(args, operation_id=uid(), base_revision=reopened.history_revision(sid, saved),
                 assistant_ref=receipt.answer_ref)
    assert call(reopened, again, next_answer).status == "completed"
    assert call(reopened, args) == receipt
    assert snapshot(reopened, args)["messages"][2]["content"] == "again"


@pytest.mark.parametrize("change", [
    {"principal_id": "bob"}, {"session_id": uid()}, {"operation_id": "bad"},
    {"base_revision": "0"*64}, {"assistant_ref": uid()}, {"user_ref": uid()},
    {"provider_id": "different"}, {"assistant_ref": uid().upper()}, {"user_ref": "bad"},
])
def test_scope_and_identity(pair, change):
    store, args = pair
    before = snapshot(store, args)
    with pytest.raises(RegenerationConflict):
        call(store, dict(args, **change))
    assert snapshot(store, args) == before


@pytest.mark.parametrize("case", [
    "ordinary", "duplicate_user", "duplicate_answer", "forged", "wrong_id", "wrong_user",
    "reply_to", "attachments", "upload_ids", "trace", "tool_calls", "marker", "tool", "fake_event",
])
def test_fresh_revision_is_not_proof(pair, case):
    store, args = pair
    sid = args["session_id"]
    session = store._sessions[sid]
    rows = session["messages"]
    if case == "ordinary":
        rows.pop()
        store.add_chat_assistant_message(sid, "alice", "old", uid(), user_message_ref=args["user_ref"])
        args["assistant_ref"] = rows[-1]["message_ref"]
    elif case.startswith("duplicate"):
        rows.insert(0, rows[0 if case == "duplicate_user" else -1].copy())
    elif case == "forged":
        rows[-1]["content"] = "different"
    elif case == "wrong_id":
        rows[-1]["message_id"] = uid()
    elif case == "wrong_user":
        next(iter(session[FIELD].values()))["user_message_ref"] = uid()
    elif case == "marker":
        rows[0]["content"] = "[附件]"
    elif case == "tool":
        rows.insert(0, dict(role="tool", message_ref=uid(), content="command"))
    elif case == "fake_event":
        ref = uid()
        rows.append(dict(role="assistant", message_ref=ref, message_id=ref,
                         content="fake", task_result_id="not-receipted"))
    else:
        rows[-1][case] = []
    args["base_revision"] = store.history_revision(sid, session)
    with pytest.raises(RegenerationConflict):
        call(store, args)


@pytest.mark.parametrize("status", ["failed", "cancelled", "unknown", "exception", "cancel", "invalid"])
def test_no_partial_or_retry(pair, status):
    store, args = pair
    before = snapshot(store, args)["messages"]

    async def produce(run):
        if status == "exception":
            raise TimeoutError
        if status == "cancel":
            raise asyncio.CancelledError
        if status == "invalid":
            return TextOutcome("completed", "  ")
        return TextOutcome(status, "partial")

    if status in ("exception", "cancel"):
        with pytest.raises(TimeoutError if status == "exception" else asyncio.CancelledError):
            call(store, args, produce)
    else:
        call(store, args, produce)
    resumed = SessionStore(store.path)
    expected = {"exception": "unknown", "cancel": "cancelled", "invalid": "unknown"}.get(status, status)
    assert call(resumed, args).status == expected
    assert snapshot(resumed, args)["messages"] == before
    if expected == "unknown":
        with pytest.raises(RegenerationConflict):
            call(resumed, dict(args, operation_id=uid()))


def test_ordinary_append_wins(pair):
    store, args = pair
    before = snapshot(store, args)["messages"]

    async def produce(run):
        await asyncio.to_thread(store.add_message, args["session_id"], "alice", "user", "next")
        return TextOutcome("completed", "late")

    assert call(store, args, produce).status == "failed"
    saved = snapshot(SessionStore(store.path), args)["messages"]
    assert saved[:-1] == before and saved[-1]["content"] == "next"


@pytest.mark.parametrize("fail_at", [1, 2])
def test_real_atomic_rename_failure(pair, monkeypatch, fail_at):
    store, args = pair
    original = atomic_write.os.replace
    before = snapshot(store, args)
    writes = []
    calls = []

    def rename(src, dst):
        writes.append(dst)
        if len(writes) == fail_at:
            raise OSError("simulated rename failure")
        return original(src, dst)

    async def produce(run):
        calls.append(run)
        return TextOutcome("completed", "must not leak")

    with monkeypatch.context() as patch:
        patch.setattr(atomic_write.os, "replace", rename)
        with pytest.raises(OSError, match="simulated rename"):
            call(store, args, produce)
    assert len(calls) == fail_at - 1
    reopened = SessionStore(store.path)
    assert snapshot(store, args) == snapshot(reopened, args)
    assert snapshot(store, args)["messages"] == before["messages"]
    if fail_at == 1:
        assert snapshot(store, args) == before
    else:
        assert call(reopened, args).status == "dispatched"


def test_swallowed_cancellation_keeps_answer(pair):
    store, args = pair

    async def produce(run):
        asyncio.current_task().cancel()
        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            return TextOutcome("completed", "buffered")

    with pytest.raises(asyncio.CancelledError):
        call(store, args, produce)
    resumed = SessionStore(store.path)
    assert call(resumed, args).status == "cancelled"
    assert snapshot(resumed, args)["messages"][-1]["content"] == "old"


def test_changed_prefix_with_same_pair_rejected(pair):
    store, args = pair
    sid = args["session_id"]
    rows = snapshot(store, args)["messages"]
    assert store.replace(sid, "alice", [dict(role="user", content="question"), *rows],
                         base_revision=args["base_revision"])
    fresh = snapshot(store, args)
    assert fresh["messages"][-1]["message_ref"] == args["assistant_ref"]
    assert fresh["messages"][-3]["message_ref"] == args["user_ref"]
    with pytest.raises(RegenerationConflict):
        call(store, dict(args, base_revision=store.history_revision(sid, fresh)))


def test_replay_binding_and_v1_after_replacement(pair):
    store, args = pair
    sid = args["session_id"]

    async def produce(run):
        return TextOutcome("completed", "replacement")

    receipt = call(store, args, produce)
    for change in (dict(context_digest="f"*64), dict(provider_id="another"),
                   dict(user_ref=uid()), dict(base_revision="e"*64)):
        with pytest.raises(RegenerationConflict):
            call(store, dict(args, **change))
    ref = store.add_chat_user_message(sid, "alice", "next", source_provider_id="fake")
    v1 = dict(principal_id="alice", session_id=sid, operation_id=uid(),
              run_id=uid(), context_digest="d"*64)
    begin_regeneration(store, **v1, user_message_ref=ref, message_id=uid(),
                       base_revision=store.history_revision(sid, snapshot(store, args)))
    settle_regeneration(store, **v1, status="completed", content="next answer")
    assert call(SessionStore(store.path), args) == receipt
    assert [m["content"] for m in snapshot(store, args)["messages"]][-3:] == [
        "replacement", "next", "next answer"]


def test_same_length_concurrent_history_put_keeps_newer_snapshot(pair):
    store, args = pair
    sid = args["session_id"]
    rows = snapshot(store, args)["messages"]

    async def produce(run):
        rows[0]["content"] = "edited elsewhere"
        assert store.replace(sid, "alice", rows, base_revision=args["base_revision"])
        return TextOutcome("completed", "late")

    assert call(store, args, produce).status == "failed"
    resumed = SessionStore(store.path)
    assert call(resumed, args).status == "failed"
    assert [m["content"] for m in snapshot(resumed, args)["messages"]] == [
        "edited elsewhere", "notice", "old"]
