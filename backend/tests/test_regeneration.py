from concurrent.futures import ThreadPoolExecutor

import pytest

from app.session.regeneration import RegenerationConflict, resolve_existing_user
from app.session.session_store import SessionStore


def request(store, sid):
    current = store.get(sid, "alice")
    return dict(principal_id="alice", session_id=sid, operation="regenerate",
                base_revision=store.history_revision(sid, current),
                user_message_ref=current["messages"][0]["message_ref"])


@pytest.fixture
def history(tmp_path):
    store = SessionStore(str(tmp_path / "history.json"))
    sid = store.create("fake", "alice")["session_id"]
    store.add_chat_user_message(sid, "alice", "你好", source_provider_id="fake")
    return store, sid


@pytest.mark.parametrize("edit", [True, False])
def test_after_put(history, edit):
    store, sid = history
    old = request(store, sid)
    store.add_chat_assistant_message(sid, "alice", "old", "m")
    store.publish_task_result(sid, "alice", "task", "answer")
    store.publish_automation_notice(sid, "alice", "plan", "event", "notice")
    text = "changed" if edit else "你好"
    assert store.replace(sid, "alice", [dict(role="user", content=text)])
    store = SessionStore(store.path)
    args = request(store, sid)
    before = store.get(sid, "alice")
    assert len(before["messages"]) == 3
    if edit:
        with pytest.raises(RegenerationConflict):
            resolve_existing_user(store, **dict(args, user_message_ref=old["user_message_ref"]))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: resolve_existing_user(store, **args), range(12)))
    assert all(r == results[0] and r.content == text for r in results)
    assert store.get(sid, "alice") == before
    ref = results[0].user_message_ref
    assert ref == args["user_message_ref"]
    assert store.add_chat_assistant_message(sid, "alice", "new", "m2", user_message_ref=ref)
    assert SessionStore(store.path).get(sid, "alice")["messages"][:-1] == before["messages"]
    with pytest.raises(RegenerationConflict):
        resolve_existing_user(store, **request(store, sid))


def test_scope_and_freshness(history):
    store, sid = history
    args = request(store, sid)
    other = store.create("fake", "alice")["session_id"]
    store.add_chat_user_message(other, "alice", "你好", source_provider_id="fake")
    for change in [dict(principal_id="bob"), dict(operation="send"),
                   dict(user_message_ref=request(store, other)["user_message_ref"]),
                   dict(user_message_ref=""), dict(user_message_ref=[]),
                   dict(base_revision="0"*64), dict(session_id=other)]:
        with pytest.raises(RegenerationConflict):
            resolve_existing_user(store, **dict(args, **change))
    store.publish_task_result(sid, "alice", "task", "answer")
    with pytest.raises(RegenerationConflict):
        resolve_existing_user(store, **args)
    second = store.add_chat_user_message(sid, "alice", "你好", source_provider_id="fake")
    args = request(store, sid)
    with pytest.raises(RegenerationConflict):
        resolve_existing_user(store, **args)
    assert resolve_existing_user(store, **dict(args, user_message_ref=second)).user_message_ref == second
    assert len(store.get(sid, "alice")["messages"]) == 3


@pytest.mark.parametrize("case", ["duplicate", "assistant", "unproved", "system"])
def test_corrupt_or_untrusted(history, case):
    store, sid = history
    rows = store._sessions[sid]["messages"]
    if case == "duplicate":
        rows.insert(0, dict(rows[0], role="assistant"))
    elif case == "assistant":
        rows[0]["role"] = "assistant"
    elif case == "system":
        rows.append(dict(role="system", content="later"))
    else:
        rows.append(dict(role="assistant", task_result_id="task", message_id="x", message_ref="x"))
    with pytest.raises(RegenerationConflict):
        resolve_existing_user(store, **request(store, sid))


def test_failed_answer_does_not_consume_user(history, monkeypatch):
    store, sid = history
    args = request(store, sid)
    receipt = resolve_existing_user(store, **args)

    def fail():
        raise OSError("synthetic")

    monkeypatch.setattr(store, "_flush", fail)
    with pytest.raises(OSError):
        store.add_chat_assistant_message(sid, "alice", "answer", "m",
                                         user_message_ref=receipt.user_message_ref)
    for current in (store, SessionStore(store.path)):
        assert resolve_existing_user(current, **args) == receipt

def test_real_revision_header_matches_regeneration_preflight(history):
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
        revision = response.headers["X-Fenver-History-Revision"]
        args = request(store,sid)
        args["base_revision"] = revision
        assert resolve_existing_user(store, **args).revision == revision

def test_authoritative_scope_for_legacy_session_key(history):
    store, sid = history
    store._sessions[sid].pop("session_id")
    args = request(store, sid)
    assert resolve_existing_user(store, **args).session_id == sid
    store._sessions[sid]["session_id"] = "mismatched"
    with pytest.raises(RegenerationConflict):
        resolve_existing_user(store, **request(store, sid))
