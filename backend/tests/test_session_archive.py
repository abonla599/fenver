"""Reversible session archive metadata; preserve all existing history contracts."""
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.authz import Principal, current_principal
from app.session.session_router import SessionRoutes
from app.session.session_store import SessionStore


@pytest.fixture
def store(tmp_path):
    return SessionStore(str(tmp_path / "sessions.json"))


def create(store, owner, text="历史资料"):
    sid = store.create("", owner)["session_id"]
    store.add_message(sid, owner, "user", "项目")
    store.add_message(sid, owner, "assistant", text)
    return sid


def test_archive_restore_preserves_history_and_legacy_catalog(store):
    sid = create(store, "a", "正文检索仍可用")
    before = store.get(sid, "a")
    legacy = store.list_summaries("a")
    revision = store.history_revision(sid, before)
    assert store.archived_session_ids("a") == []
    assert store.set_archived(sid, "a", True)
    assert store.archived_session_ids("a") == [sid]
    assert store.list_summaries("a") == legacy
    assert store.search_summaries("a", "正文检索")["sessions"] == legacy
    archived = store.get(sid, "a")
    assert archived["messages"] == before["messages"]
    assert store.history_revision(sid, archived) == revision
    assert store.public(archived) == store.public(before)
    reopened = SessionStore(store.path)
    assert reopened.archived_session_ids("a") == [sid]
    assert reopened.set_archived(sid, "a", False)
    assert reopened.get(sid, "a") == before
    assert SessionStore(store.path).archived_session_ids("a") == []


def test_idempotency_and_no_other_owner_mutation(store, monkeypatch):
    sid = create(store, "a")
    other = create(store, "b")
    assert store.set_archived(sid, "a", True)
    before = Path(store.path).read_bytes()
    monkeypatch.setattr(store, "_flush", lambda: pytest.fail("no-op must not write"))
    assert store.set_archived(sid, "a", True)
    assert store.set_archived(other, "b", False)
    assert not store.set_archived(sid, "b", False)
    assert not store.set_archived("missing", "a", True)
    assert store.archived_session_ids("b") == []
    assert Path(store.path).read_bytes() == before


@pytest.mark.parametrize("initial,new", [(False, True), (True, False)])
def test_archive_failed_persistence_rolls_back(store, monkeypatch, initial, new):
    sid = create(store, "a")
    assert store.set_archived(sid, "a", initial)
    before = store.get(sid, "a")
    original = Path(store.path).read_bytes()
    def failed():
        raise OSError("synthetic disk failure")
    monkeypatch.setattr(store, "_flush", failed)
    with pytest.raises(OSError):
        store.set_archived(sid, "a", new)
    assert store.get(sid, "a") == before
    assert Path(store.path).read_bytes() == original


def test_legacy_missing_flag_and_deleted_archive(store):
    sid = create(store, "a")
    assert "archived" not in json.loads(Path(store.path).read_text())[sid]
    assert store.set_archived(sid, "a", True)
    store.add_message(sid, "a", "assistant", "后来送达的任务")
    assert store.archived_session_ids("a") == [sid]
    assert store.get(sid, "a")["messages"][-1]["content"] == "后来送达的任务"
    assert store.delete(sid, "a")
    assert store.archived_session_ids("a") == []


def test_isolated_http_contract(store):
    sid = create(store, "a")
    app = FastAPI()
    app.include_router(SessionRoutes(lambda: store).router)
    app.dependency_overrides[current_principal] = lambda: Principal("a", "synthetic", "user")
    headers = {"X-Fenver-Expected-Owner": "a"}
    route = "/v1/session-archive"
    with TestClient(app) as c:
        res = c.get(route, headers=headers)
        assert res.json() == {"archived_session_ids": []}
        assert res.headers["Cache-Control"] == "private, no-store"
        body = {"session_id": sid, "archived": True}
        assert c.put(route, headers=headers, json=body).json() == body
        assert c.get(route, headers=headers).json() == {"archived_session_ids": [sid]}
        assert c.put(route, headers=headers, json={**body, "archived": False}).json() == {**body, "archived": False}
        assert c.get(route, headers=headers).json() == {"archived_session_ids": []}
        for invalid in ("true", 1, None):
            assert c.put(route, headers=headers, json={**body, "archived": invalid}).status_code == 422
        assert c.put(route, headers=headers, json={**body, "owner": "a"}).status_code == 422
        assert c.put(route, json=body).status_code == 409


def test_mounted_archive_account_isolation(client, enforced, monkeypatch, store):
    from app import main
    monkeypatch.setattr(main, "sessions_store", store)
    alice, bob = enforced("归档甲"), enforced("归档乙")
    aid = client.get("/v1/auth/me", headers=alice).json()["user_id"]
    bid = client.get("/v1/auth/me", headers=bob).json()["user_id"]
    sid = create(store, aid)
    other = create(store, bid)
    a = {**alice, "X-Fenver-Expected-Owner": aid}
    b = {**bob, "X-Fenver-Expected-Owner": bid}
    route = "/v1/session-archive"
    assert client.put(route, headers=a, json={"session_id":sid,"archived":True}).status_code == 200
    assert client.put(route, headers=b, json={"session_id":other,"archived":True}).status_code == 200
    assert client.get(route, headers=a).json() == {"archived_session_ids": [sid]}
    assert client.get(route, headers=b).json() == {"archived_session_ids": [other]}
    assert client.put(route, headers=b, json={"session_id":sid,"archived":False}).status_code == 404
    assert client.get(route, headers={**bob, "X-Fenver-Expected-Owner": aid}).status_code == 409
    assert client.get(route, headers=a).json() == {"archived_session_ids": [sid]}
    assert client.get("/v1/sessions", headers=a).json()["sessions"][0]["session_id"] == sid
    assert client.get(f"/v1/sessions/{sid}", headers=a).status_code == 200
