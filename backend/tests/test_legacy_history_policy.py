"""Staged migration gate: old snapshots are acknowledgements, never writes."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.authz import Principal, current_principal
from app.core.limits import MAX_SESSION_MESSAGES
from app.session.session_router import HISTORY_POLICY_ENV, SessionRoutes
from app.session.session_store import SessionStore

OWNER = "synthetic-owner"
OTHER = "synthetic-other"
REVISION = "X-Fenver-History-Revision"
POLICY = "X-Fenver-History-Write-Policy"


def build_client(store):
    app = FastAPI()
    app.include_router(SessionRoutes(lambda: store).router)

    def principal(request: Request):
        return Principal(request.headers.get("x-test-owner", OWNER), "synthetic", "user")

    app.dependency_overrides[current_principal] = principal
    return TestClient(app)


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    monkeypatch.setenv(HISTORY_POLICY_ENV, "1")
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    ref = store.add_chat_user_message(sid, OWNER, "synthetic question", source_provider_id="fake")
    assert store.add_chat_assistant_message(
        sid, OWNER, "synthetic answer", "reply-id", memory_ids=["memory-id"], user_message_ref=ref)
    with build_client(store) as client:
        yield store, sid, client


def check_no_write(store, sid, client, payload, status, monkeypatch, **kwargs):
    prior = store.get(sid, OWNER)
    with open(store.path, "rb") as source:
        raw = source.read()

    def prohibited():
        pytest.fail("legacy confirmation or conflict must not write")

    with monkeypatch.context() as scoped:
        scoped.setattr(store, "_flush", prohibited)
        response = client.put(f"/v1/sessions/{sid}/messages", json=payload, **kwargs)
    assert response.status_code == status, response.text
    assert store.get(sid, OWNER) == prior == SessionStore(store.path).get(sid, OWNER)
    with open(store.path, "rb") as source:
        assert source.read() == raw
    return response


@pytest.mark.parametrize("value", [None, "", "1"])
def test_default_and_explicit_on_require_revision(tmp_path, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(HISTORY_POLICY_ENV, raising=False)
    else:
        monkeypatch.setenv(HISTORY_POLICY_ENV, value)
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    with build_client(store) as client:
        path = f"/v1/sessions/{sid}"
        response = client.get(path)
        assert response.headers[POLICY] == "revision-required"
        assert response.headers[REVISION]
        rows = [{"role": "user", "content": "intentional append"}]
        check_no_write(store, sid, client, {"messages": rows}, 409, monkeypatch)
        assert client.put(path + "/messages", json={"messages": rows,
            "base_revision": response.headers[REVISION]}).status_code == 200
        assert client.get(path).json()["messages"][0]["content"] == "intentional append"


@pytest.mark.parametrize("value", ["0", "true"])
def test_invalid_or_unsafe_deployment_switch_does_not_silently_disable(tmp_path, monkeypatch, value):
    monkeypatch.setenv(HISTORY_POLICY_ENV, value)
    store = SessionStore(str(tmp_path / "sessions.json"))
    with pytest.raises(ValueError, match=HISTORY_POLICY_ENV):
        SessionRoutes(lambda: store)


def test_exact_snapshot_retry_no_write_even_across_restart(legacy, monkeypatch):
    store, sid, client = legacy
    path = f"/v1/sessions/{sid}"
    initial = client.get(path)
    assert initial.headers[POLICY] == "revision-required"
    payload = {"messages": initial.json()["messages"]}
    for candidate in (payload, {**payload, "base_revision": None}):
        assert check_no_write(store, sid, client, candidate, 200, monkeypatch).json() == {
            "status": "updated", "count": 2}
    with build_client(SessionStore(store.path)) as reopened:
        assert reopened.get(path).headers[REVISION] == initial.headers[REVISION]
        assert reopened.put(path + "/messages", json=payload).status_code == 200
    assert client.get(path).headers[REVISION] == initial.headers[REVISION]


@pytest.mark.parametrize("change", ["clear", "delete", "append", "edit", "reorder",
                                    "projected", "forged_metadata"])
def test_unversioned_differing_snapshot_rejected(legacy, monkeypatch, change):
    store, sid, client = legacy
    rows = client.get(f"/v1/sessions/{sid}").json()["messages"]
    altered = {
        "clear": [],
        "delete": rows[:1],  # old regenerate and stale prefix have the same bytes
        "append": rows + [rows[0]],
        "edit": [dict(rows[0], content="synthetic edit"), rows[1]],
        "reorder": rows[::-1],
        "projected": [{k: v for k, v in row.items() if k in ("role", "content", "message_id")}
                      for row in rows],
        "forged_metadata": [rows[0], dict(rows[1], memory_ids=["forged"])],
    }[change]
    result = check_no_write(store, sid, client, {"messages": altered}, 409, monkeypatch)
    assert result.json()["detail"] == "历史未修改，请升级客户端并重新打开会话，勿重复发送。"


def test_canonical_send_task_notices_and_reactions_remain_intact(legacy, monkeypatch):
    store, sid, client = legacy
    path = f"/v1/sessions/{sid}"
    old = client.get(path).json()["messages"]
    assert store.publish_task_result(sid, OWNER, "task", "synthetic result")[0] == "published"
    assert store.publish_automation_notice(sid, OWNER, "plan", "event", "synthetic notice")[0] == "published"
    assert store.set_reaction(sid, OWNER, old[1]["message_ref"], "👍")
    ref = store.add_chat_user_message(sid, OWNER, "next question", source_provider_id="fake")
    assert store.add_chat_assistant_message(sid, OWNER, "next answer", "next-id", user_message_ref=ref)
    check_no_write(store, sid, client, {"messages": old}, 409, monkeypatch)
    current = client.get(path).json()["messages"]
    assert [r["content"] for r in current] == ["synthetic question", "synthetic answer",
                                               "synthetic result", "synthetic notice",
                                               "next question", "next answer"]
    assert current[1]["reaction"] == "👍"
    assert current[2]["task_result_id"] == "task"
    assert current[3]["automation_event_id"] == "event"
    check_no_write(store, sid, client, {"messages": current}, 200, monkeypatch)


def test_revision_writer_can_explicitly_edit_but_stale_token_is_rejected(legacy, monkeypatch):
    store, sid, client = legacy
    path = f"/v1/sessions/{sid}"
    snapshot = client.get(path)
    body = {"messages": snapshot.json()["messages"][:1], "base_revision": snapshot.headers[REVISION]}
    assert client.put(path + "/messages", json=body).status_code == 200
    assert len(client.get(path).json()["messages"]) == 1
    check_no_write(store, sid, client, body, 409, monkeypatch)


def test_owner_scope_and_limits(legacy, monkeypatch):
    store, sid, client = legacy
    path = f"/v1/sessions/{sid}"
    rows = client.get(path).json()["messages"]
    headers = {"x-test-owner": OTHER}
    denied = client.get(path, headers=headers)
    assert denied.status_code == 404
    assert POLICY not in denied.headers and REVISION not in denied.headers
    check_no_write(store, sid, client, {"messages": rows}, 404, monkeypatch, headers=headers)
    check_no_write(store, sid, client, {"messages": [{}] * (MAX_SESSION_MESSAGES + 1)},
                   422, monkeypatch)


def test_racing_canonical_append_is_never_erased(legacy):
    store, sid, client = legacy
    path = f"/v1/sessions/{sid}"
    rows = client.get(path).json()["messages"]
    barrier = Barrier(2, timeout=5)

    def old_ack():
        barrier.wait()
        return client.put(path + "/messages", json={"messages": rows}).status_code

    def new_append():
        barrier.wait()
        return store.add_chat_user_message(sid, OWNER, "new canonical", source_provider_id="fake")

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1, f2 = pool.submit(old_ack), pool.submit(new_append)
        assert f1.result(timeout=10) in (200, 409)
        assert f2.result(timeout=10)
    assert client.get(path).json()["messages"][-1]["content"] == "new canonical"
    assert len(store.get(sid, OWNER)["messages"]) == 3


@pytest.mark.parametrize("missing_messages", [True, False])
def test_valid_revision_alone_cannot_authorize_clear(legacy, missing_messages):
    store, sid, client = legacy
    snapshot = client.get(f"/v1/sessions/{sid}")
    assert snapshot.json()["messages"]
    body = {"base_revision": snapshot.headers[REVISION]}
    headers = {}
    if not missing_messages:
        body["messages"] = []
        headers["X-Fenver-Expected-Owner"] = "another-owner"
    path = f"/v1/sessions/{sid}"
    response = client.put(path + "/messages", json=body, headers=headers)
    assert response.status_code == 409
    assert client.get(path).json() == snapshot.json()
    assert SessionStore(store.path).get(sid, OWNER)["messages"] == store.get(sid, OWNER)["messages"]
