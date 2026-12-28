"""Owner-scoped history CAS: two clients must not silently clobber a newer snapshot."""
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.authz import Principal, current_principal
from app.session.session_router import SessionRoutes
from app.session.session_store import SessionStore

HEADER = "X-Fenver-History-Revision"
OWNER = "synthetic-owner"
OTHER = "synthetic-other"


def _clients(tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    app = FastAPI()
    app.include_router(SessionRoutes(lambda: store).router)

    def principal(req: Request):
        return Principal(req.headers.get("x-test-owner", OWNER), "synthetic", "user")

    app.dependency_overrides[current_principal] = principal
    return store, TestClient(app), TestClient(app)


def _msg(text):
    return {"role": "user", "content": text}


def test_two_same_owner_clients_reject_stale_revision_without_losing_new_history(tmp_path):
    store, a, b = _clients(tmp_path)
    try:
        sid = store.create("", OWNER)["session_id"]
        assert store.add_message(sid, OWNER, "user", "synthetic initial")
        path = f"/v1/sessions/{sid}"
        sa, sb = a.get(path), b.get(path)
        # On the vulnerable baseline the optional revision is ignored.
        version = sa.headers.get(HEADER, "0" * 64)
        assert sa.json() == sb.json()
        first = a.put(path + "/messages", json={"messages": sa.json()["messages"] + [_msg("synthetic A")],
                                                 "base_revision": version})
        assert first.status_code == 200
        second = b.put(path + "/messages", json={"messages": sb.json()["messages"] + [_msg("synthetic B")],
                                                  "base_revision": version})
        later = a.get(path)
        assert second.status_code == 409, (
            f"stale snapshot overwrote or bypassed revision: {second.status_code}, "
            f"stored={[m['content'] for m in later.json()['messages']]}")
        assert [m["content"] for m in later.json()["messages"]] == ["synthetic initial", "synthetic A"]
        assert later.headers[HEADER] != version
        # Explicit refresh/rebase remains available; no destructive automatic merge.
        third = b.put(path + "/messages", json={"messages": later.json()["messages"] + [_msg("synthetic B")],
                                                 "base_revision": later.headers[HEADER]})
        assert third.status_code == 200
        assert [m["content"] for m in a.get(path).json()["messages"]] == [
            "synthetic initial", "synthetic A", "synthetic B"]
    finally:
        a.close()
        b.close()


def test_revision_is_owner_scoped_and_legacy_put_cannot_mutate(tmp_path):
    store, a, b = _clients(tmp_path)
    try:
        sid = store.create("", OWNER)["session_id"]
        other_sid = store.create("", OTHER)["session_id"]
        path = f"/v1/sessions/{sid}"
        assert a.put(path + "/messages", json={"messages": [_msg("synthetic legacy")]}).status_code == 409
        assert a.put(path + "/messages", json={"messages": [_msg("synthetic legacy")],
            "base_revision": a.get(path).headers[HEADER]}).json() == {
            "status": "updated", "count": 1}
        own = a.get(path)
        assert sorted(own.json()) == ["created_at", "messages", "model", "session_id", "title"]
        token = own.headers[HEADER]
        assert len(token) == 64
        forbidden = b.get(path, headers={"x-test-owner": OTHER})
        assert forbidden.status_code == 404 and HEADER not in forbidden.headers
        assert b.put(path + "/messages", headers={"x-test-owner": OTHER},
                     json={"messages": [], "base_revision": token}).status_code == 404
        assert b.get(f"/v1/sessions/{other_sid}", headers={"x-test-owner": OTHER}).headers[HEADER] != token
        assert a.put(path + "/messages", json={"messages": [], "base_revision": "bad"}).status_code == 422
        assert a.get(path).json()["messages"][0]["content"] == "synthetic legacy"
    finally:
        a.close()
        b.close()


def test_revision_rejects_server_append_and_stale_replay_after_restart(tmp_path):
    store, a, b = _clients(tmp_path)
    try:
        sid = store.create("", OWNER)["session_id"]
        path = f"/v1/sessions/{sid}"
        old = a.get(path)
        version = old.headers[HEADER]
        assert store.add_message(sid, OWNER, "assistant", "synthetic server result")
        assert a.put(path + "/messages", json={"messages": [_msg("synthetic stale")],
                                               "base_revision": version}).status_code == 409
        fresh = b.get(path)
        fresh_version = fresh.headers[HEADER]
        reopened = SessionStore(store.path)
        assert reopened.history_revision(sid, reopened.get(sid, OWNER)) == fresh_version
        body = {"messages": fresh.json()["messages"] + [_msg("synthetic new")],
                "base_revision": fresh_version}
        assert b.put(path + "/messages", json=body).status_code == 200
        # A lost response retried against the old revision cannot mutate again.
        assert b.put(path + "/messages", json=body).status_code == 409
        got = a.get(path).json()["messages"]
        assert [m["content"] for m in got] == ["synthetic server result", "synthetic new"]
    finally:
        a.close()
        b.close()


def test_guard_is_atomic_and_failed_flush_preserves_revision(tmp_path, monkeypatch):
    store, a, b = _clients(tmp_path)
    try:
        sid = store.create("", OWNER)["session_id"]
        path = f"/v1/sessions/{sid}"
        before = a.get(path)
        version = before.headers[HEADER]
        import pytest

        def failing_flush():
            raise OSError("synthetic disk failure")
        with monkeypatch.context() as m:
            m.setattr(store, "_flush", failing_flush)
            with pytest.raises(OSError):
                store.replace(sid, OWNER, [_msg("should roll back")], base_revision=version)
        assert b.get(path).headers[HEADER] == version
        assert b.get(path).json()["messages"] == []
        assert a.put(path + "/messages", json={"messages": [_msg("retry")],
                                               "base_revision": version}).status_code == 200
        assert b.get(path).headers[HEADER] != version
    finally:
        a.close()
        b.close()


def test_concurrent_writers_with_one_revision_have_exactly_one_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    store, a, b = _clients(tmp_path)
    try:
        sid = store.create("", OWNER)["session_id"]
        path = f"/v1/sessions/{sid}"
        version = a.get(path).headers[HEADER]
        barrier = Barrier(2, timeout=5)

        def write(client, text):
            barrier.wait()
            return client.put(path + "/messages", json={"messages": [_msg(text)],
                                                         "base_revision": version}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            fa = pool.submit(write, a, "synthetic concurrent A")
            fb = pool.submit(write, b, "synthetic concurrent B")
            statuses = [fa.result(timeout=10), fb.result(timeout=10)]
        assert sorted(statuses) == [200, 409]
        assert len(a.get(path).json()["messages"]) == 1
    finally:
        a.close()
        b.close()


def test_server_authored_reaction_changes_revision_without_mutating_stale_history(tmp_path):
    store, a, b = _clients(tmp_path)
    try:
        sid = store.create("", OWNER)["session_id"]
        assert store.add_message(sid, OWNER, "assistant", "synthetic reaction target")
        path = f"/v1/sessions/{sid}"
        before = a.get(path)
        message_ref = before.json()["messages"][0]["message_ref"]
        result = b.put(path + f"/messages/{message_ref}/reaction", json={"emoji": "👍"})
        assert result.status_code == 200
        assert a.put(path + "/messages", json={"messages": [],
                                               "base_revision": before.headers[HEADER]}).status_code == 409
        current = b.get(path)
        assert len(current.json()["messages"]) == 1
        assert current.json()["messages"][0]["reaction"] == "👍"
        assert current.headers[HEADER] != before.headers[HEADER]
    finally:
        a.close()
        b.close()



def test_authoritative_session_key_binds_revision_even_for_identical_legacy_records(tmp_path):
    import json
    file = tmp_path / "legacy.json"
    # Historical rows may lack the redundant session_id field. An empty
    # snapshot for one owner/session must never authorize another session.
    file.write_text(json.dumps({
        "s1": {"owner": OWNER, "messages": []},
        "s2": {"owner": OWNER, "messages": []},
    }), encoding="utf-8")
    store = SessionStore(str(file))
    snapshot1 = store.get("s1", OWNER)
    snapshot2 = store.get("s2", OWNER)
    assert snapshot1 == snapshot2
    version1 = store.history_revision("s1", snapshot1)
    version2 = store.history_revision("s2", snapshot2)
    assert version1 != version2
    import pytest
    from app.session.session_store import SessionMessageConflict
    with pytest.raises(SessionMessageConflict):
        store.replace("s2", OWNER, [_msg("synthetic mismatched")], base_revision=version1)
    assert store.get("s2", OWNER)["messages"] == []
