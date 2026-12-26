"""Real ASGI routes and isolated, synthetic session/feedback files."""
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from app import main
from app import feedback_storage as fs
from app.memory import memory_router
from app.session.session_store import SessionStore


@pytest.fixture
def scope(tmp_path, monkeypatch):
    store = SessionStore(str(tmp_path / "sessions.json"))
    path = tmp_path / "feedback.json"
    calls = []
    def adjust(ids, owner, delta):
        calls.append((ids, owner, delta))
        return {"updated": ids}
    monkeypatch.setattr(main, "sessions_store", store)
    monkeypatch.setattr(fs, "FEEDBACK_FILE", str(path))
    monkeypatch.setattr(memory_router, "memory_manager", SimpleNamespace(adjust_weights=adjust))
    monkeypatch.setattr(main, "HAS_BG_TASKS", False)
    return store, path, calls, TestClient(main.app)


def row(store, owner="default_user", message_id="model-1", role="assistant", sid=None):
    sid = sid or store.create("fixture", owner)["session_id"]
    assert store.add_message(sid, owner, role, "synthetic", message_id, ["memory-1"])
    ref = store.get(sid, owner)["messages"][-1]["message_ref"]
    return dict(session_id=sid, message_ref=ref, message_id=message_id, rating=1)


def test_exact_scoped_receipt_and_repeat(scope):
    store, path, calls, client = scope
    payload = row(store)
    # Same identifier in another owner's history is not ours and does not alias ours.
    row(store, owner="other")
    response = client.post("/v1/feedback/scoped", json=payload)
    assert response.status_code == 200, response.text
    assert all(response.json()[k] == v for k, v in payload.items())
    assert response.json()["replayed"] is False
    assert calls == [(["memory-1"], "default_user", 0.1)]
    repeated = client.post("/v1/feedback/scoped", json=payload)
    assert repeated.status_code == 200 and repeated.json()["replayed"] is True
    assert len(json.loads(path.read_text())) == 1 and len(calls) == 1
    changed = client.post("/v1/feedback/scoped", json=dict(payload, rating=-1))
    assert changed.status_code == 200 and changed.json()["replayed"] is False
    assert [r["rating"] for r in json.loads(path.read_text())] == [1, -1]
    assert calls[-1][-1] == -0.1 and len(calls) == 2


@pytest.mark.parametrize("field", ["session_id", "message_ref", "message_id"])
def test_wrong_scoped_id_has_no_effect(scope, field):
    store, path, calls, client = scope
    payload = row(store)
    assert client.post("/v1/feedback/scoped", json=dict(payload, **{field: "other"})).status_code == 404
    assert not path.exists() and not calls


def test_foreign_and_user_rows_have_no_effect(scope):
    store, path, calls, client = scope
    other = row(store, owner="other")
    user = row(store, role="user", message_id="user-1")
    for payload in (other, user):
        assert client.post("/v1/feedback/scoped", json=payload).status_code == 404
    assert not path.exists() and not calls


@pytest.mark.parametrize("same_session", [False, True])
def test_duplicate_owner_id_fails_both_routes(scope, same_session):
    store, path, calls, client = scope
    payload = row(store)
    row(store, sid=payload["session_id"] if same_session else None)
    assert client.post("/v1/feedback/scoped", json=payload).status_code == 409
    assert client.post("/v1/feedback", json={"message_id": payload["message_id"], "rating": 1}).status_code == 409
    assert not path.exists() and not calls


@pytest.mark.parametrize("rating,code", [(0,400),(True,422),(2,400)])
def test_bad_rating(scope, rating, code):
    store, path, calls, client = scope
    assert client.post("/v1/feedback/scoped", json=dict(row(store), rating=rating)).status_code == code
    assert not path.exists() and not calls


def test_failed_disk_write_never_applies_weight(scope, monkeypatch):
    store, path, calls, client = scope
    payload = row(store)
    def fail(*args):
        raise OSError("synthetic failure")
    monkeypatch.setattr(fs, "_write_all", fail)
    assert client.post("/v1/feedback/scoped", json=payload).status_code == 500
    assert not path.exists() and not calls


def test_legacy_record_does_not_fake_scoped_receipt(scope):
    store, path, calls, client = scope
    payload = row(store)
    fs.save_feedback(payload["message_id"], 1, "", "default_user")
    res = client.post("/v1/feedback/scoped", json=payload)
    assert res.status_code == 200 and res.json()["replayed"] is False
    assert len(json.loads(path.read_text())) == 2 and len(calls) == 1


def test_concurrent_repeat_records_once(scope):
    _, path, _, _ = scope
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: fs.save_scoped_feedback("m", 1, "owner", "sid", "ref"), range(20)))
    assert sum(results) == 1
    assert len(json.loads(path.read_text())) == 1


def test_canonical_server_events_cannot_rate_model(scope):
    store, path, calls, client = scope
    owner = "default_user"
    sid = store.create("fixture", owner)["session_id"]
    status_task, task_ref = store.publish_task_result(sid, owner, "fixture-task", "actual task result")
    status_auto, auto_ref = store.publish_automation_notice(sid, owner, "fixture-auto", "fixture-event", "actual notice")
    assert status_task == status_auto == "published"
    for ref in (task_ref, auto_ref):
        res = client.post("/v1/feedback/scoped", json=dict(session_id=sid, message_ref=ref, message_id=ref, rating=1))
        assert res.status_code == 404
    assert not path.exists() and not calls
