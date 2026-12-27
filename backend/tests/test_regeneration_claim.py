"""Atomic reservation contract on the real JSON store; no stream/model invoked."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app.session.regeneration import RegenerationConflict, resolve_existing_user
from app.session.regeneration_claim import FIELD, claim_regeneration
from app.session.session_store import SessionStore


def args_for(store, sid, *, owner="alice", ref=None, operation_id=None):
    session = store.get(sid, owner)
    return dict(principal_id=owner, session_id=sid, operation="regenerate",
                operation_id=operation_id or str(uuid4()), context_digest="a"*64,
                base_revision=store.history_revision(sid, session),
                user_message_ref=ref or session["messages"][0]["message_ref"])


@pytest.fixture
def history(tmp_path):
    store = SessionStore(str(tmp_path / "history.json"))
    sid = store.create("fake", "alice")["session_id"]
    store.add_chat_user_message(sid, "alice", "same", source_provider_id="fake")
    return store, sid


def test_only_one_identical_concurrent_request_acquires(history):
    store, sid = history
    args = args_for(store, sid)
    preflight = {k: v for k, v in args.items() if k not in ("operation_id", "context_digest")}
    # Negative control: read-only preflight really admits all readers.
    assert all(resolve_existing_user(store, **preflight) for _ in range(8))
    barrier = Barrier(8)
    def claim(_):
        barrier.wait(timeout=5)
        return claim_regeneration(store, **args)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(claim, range(8)))
    assert sum(r.acquired for r in results) == 1
    assert all(r.status == "reserved" and r.operation_id == args["operation_id"] for r in results)
    record = SessionStore(store.path).get(sid, "alice")
    assert len(record["messages"]) == 1
    assert len(record[FIELD]) == 1
    assert FIELD not in store.public(record)
    assert "same" not in str(record[FIELD])


def test_distinct_concurrent_operations_one_winner(history):
    store, sid = history
    barrier = Barrier(8)
    requests = [args_for(store, sid) for _ in range(8)]
    def claim(args):
        barrier.wait(timeout=5)
        try:
            return claim_regeneration(store, **args)
        except RegenerationConflict:
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(claim, requests))
    assert sum(r is not None and r.acquired for r in results) == 1
    assert len(SessionStore(store.path).get(sid, "alice")[FIELD]) == 1


def test_lost_ack_restart_stale_replay_observation_without_write(history, monkeypatch):
    store, sid = history
    args = args_for(store, sid)
    assert claim_regeneration(store, **args).acquired
    assert store.publish_task_result(sid, "alice", "task", "result")[0] == "published"
    assert store.publish_automation_notice(sid, "alice", "auto", "event", "notice")[0] == "published"
    restarted = SessionStore(store.path)
    def fail():
        raise AssertionError("duplicate claim must not write")
    monkeypatch.setattr(restarted, "_flush", fail)
    assert not claim_regeneration(restarted, **args).acquired
    current = restarted.get(sid, "alice")
    assert [r["content"] for r in current["messages"]] == ["same", "result", "notice"]
    with pytest.raises(RegenerationConflict):
        claim_regeneration(restarted, **args_for(restarted, sid))


def test_scope_stale_invalid_and_payload_mismatch(history):
    store, sid = history
    args = args_for(store, sid)
    for change in [dict(principal_id="bob"), dict(session_id=str(uuid4())),
                   dict(operation="send"), dict(operation_id="not-a-uuid"),
                   dict(base_revision="0"*64), dict(user_message_ref=str(uuid4()))]:
        with pytest.raises(RegenerationConflict):
            claim_regeneration(store, **dict(args, **change))
    assert FIELD not in store.get(sid, "alice")
    assert claim_regeneration(store, **args).acquired
    for change in [dict(base_revision="0"*64), dict(user_message_ref=str(uuid4()))]:
        with pytest.raises(RegenerationConflict):
            claim_regeneration(store, **dict(args, **change))
    assert not claim_regeneration(store, **args).acquired


def test_flush_failure_rolls_back_and_no_later_write_resurrects_claim(history, monkeypatch):
    store, sid = history
    args = args_for(store, sid)
    original = store._flush
    def fail():
        raise OSError("synthetic pre-replace failure")
    monkeypatch.setattr(store, "_flush", fail)
    with pytest.raises(OSError):
        claim_regeneration(store, **args)
    assert FIELD not in store.get(sid, "alice")
    assert FIELD not in SessionStore(store.path).get(sid, "alice")
    monkeypatch.setattr(store, "_flush", original)
    assert store.publish_task_result(sid, "alice", "task", "other")[0] == "published"
    assert FIELD not in SessionStore(store.path).get(sid, "alice")
    with pytest.raises(RegenerationConflict):
        claim_regeneration(store, **args)
    assert claim_regeneration(store, **args_for(store, sid)).acquired


@pytest.mark.parametrize("bad", [None, [], {"bad": {}}, {"bad": {"status":"reserved"}}])
def test_corrupt_reservation_never_silently_reset(history, bad):
    store, sid = history
    store._sessions[sid][FIELD] = bad
    with pytest.raises(RegenerationConflict):
        claim_regeneration(store, **args_for(store,sid))
    assert store.get(sid,"alice")[FIELD] == bad


def test_same_text_normal_sends_and_other_owner_session_remain_independent(history):
    store, sid = history
    assert claim_regeneration(store, **args_for(store,sid)).acquired
    ref = store.add_chat_user_message(sid,"alice","same",source_provider_id="fake")
    record = store.get(sid,"alice")
    assert [r["content"] for r in record["messages"]] == ["same","same"]
    assert record["messages"][0]["message_ref"] != ref
    with pytest.raises(RegenerationConflict):
        claim_regeneration(store, **args_for(store,sid,ref=ref))
    other_sid = store.create("fake", "bob")["session_id"]
    store.add_chat_user_message(other_sid, "bob", "same", source_provider_id="fake")
    assert claim_regeneration(store, **args_for(store,other_sid,owner="bob")).acquired
    assert store.get(other_sid,"alice") is None

def test_real_authority_header_and_owner_scoped_public_projection(history):
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.authz import CurrentPrincipal
    from app.session.session_router import SessionRoutes
    store, sid = history
    app = FastAPI()
    app.include_router(SessionRoutes(lambda: store).router)
    app.dependency_overrides[CurrentPrincipal.dependency] = lambda: SimpleNamespace(user_id="alice")
    with TestClient(app) as client:
        response = client.get(f"/v1/sessions/{sid}")
        assert response.status_code == 200
        args = args_for(store,sid,ref=response.json()["messages"][0]["message_ref"])
        args["base_revision"] = response.headers["X-Fenver-History-Revision"]
        assert claim_regeneration(store, **args).acquired
        current = client.get(f"/v1/sessions/{sid}")
        assert current.json() == response.json()
        assert current.headers["X-Fenver-History-Revision"] == args["base_revision"]
        assert FIELD not in current.json()
