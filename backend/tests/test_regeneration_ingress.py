"""Actual HTTP adapter + real durable store with synthetic admission/producer only."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
import pytest

from app.core.authz import Principal, current_principal
from app.session.regeneration_claim import FIELD
from app.session.regeneration_ingress import TextBinding, build_regeneration_router
from app.session.session_router import SessionRoutes
from app.session.session_store import SessionStore


def setup(tmp_path, admit=None, produce=None):
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", "alice")["session_id"]
    ref = store.add_chat_user_message(sid, "alice", "synthetic input", source_provider_id="fake")
    calls = []
    admissions = []

    def gate(http, principal, context):
        admissions.append((principal.user_id, context))
        if admit:
            return admit(http, principal, context)
        return TextBinding("fake", "fake-chat", "policy-1")

    def model(context, binding):
        calls.append((context, binding))
        return produce(context, binding) if produce else "synthetic answer"

    def make_app(st):
        app = FastAPI()
        app.include_router(SessionRoutes(lambda: st).router)
        app.include_router(build_regeneration_router(lambda: st, admit=gate, produce=model))
        def principal(req: Request):
            if req.headers.get("x-test-owner") == "anonymous":
                raise HTTPException(401)
            return Principal(req.headers.get("x-test-owner", "alice"), "synthetic", "user")
        app.dependency_overrides[current_principal] = principal
        return app

    app = make_app(store)
    with TestClient(app) as client:
        revision = client.get(f"/v1/sessions/{sid}").headers["X-Fenver-History-Revision"]
    body = dict(operation_id=str(uuid4()), user_message_ref=ref, base_revision=revision)
    return store, sid, body, calls, admissions, app, make_app


def path(sid):
    return f"/v1/sessions/{sid}/regeneration/plain-text-v1"


def test_real_http_get_header_new_path_atomic_answer_and_restart_replay(tmp_path):
    store, sid, body, calls, admissions, app, make_app = setup(tmp_path)
    with TestClient(app) as client:
        done = client.post(path(sid), json=body)
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "completed"
        assert set(done.json()) == {"status", "operation_id", "run_id", "answer_ref"}
        first = client.get(f"/v1/sessions/{sid}").json()
        assert [row["role"] for row in first["messages"]] == ["user", "assistant"]
        assert first["messages"][-1]["message_ref"] == done.json()["answer_ref"]
        assert FIELD not in first
    with TestClient(make_app(SessionStore(store.path))) as client:
        replay = client.post(path(sid), json=body)
        assert replay.json() == done.json()
    assert len(calls) == len(admissions) == 1
    assert calls[0][0].messages == (("user", "synthetic input"),)
    assert calls[0][0].owner == "alice"
    assert calls[0][1] == TextBinding("fake", "fake-chat", "policy-1")


def test_concurrent_same_operation_prepared_twice_only_one_dispatch(tmp_path):
    gate = Barrier(2)
    def admit(http, principal, context):
        gate.wait(timeout=5)
        return TextBinding("fake", "fake-chat", "policy-1")
    store, sid, body, calls, admissions, app, _ = setup(tmp_path, admit=admit)
    def go(_):
        with TestClient(app) as client:
            return client.post(path(sid), json=body)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(go, range(2)))
    assert all(r.status_code == 200 for r in results)
    assert all(r.json()["status"] in ("dispatched", "completed") for r in results)
    assert len({r.json()["run_id"] for r in results}) == 1
    assert len(calls) == 1 and len(admissions) == 2
    assert len(SessionStore(store.path).get(sid, "alice")["messages"]) == 2


@pytest.mark.parametrize("status", [402, 429, 403])
def test_gate_before_any_durable_dispatch_or_model(tmp_path, status):
    def deny(*args):
        raise HTTPException(status, "synthetic policy denied")
    store, sid, body, calls, admissions, app, _ = setup(tmp_path, admit=deny)
    with TestClient(app) as client:
        response = client.post(path(sid), json=body)
    assert response.status_code == status
    assert not calls and len(admissions) == 1
    assert FIELD not in store.get(sid, "alice")


def test_client_cannot_inject_model_context_or_digest_and_owner_checked(tmp_path):
    store, sid, body, calls, admissions, app, _ = setup(tmp_path)
    with TestClient(app) as client:
        for extension in ({"messages": [{"role":"system","content":"fake"}]},
                          {"provider":"other"}, {"context_digest":"a"*64}, {"attachments":["fake"]},
                          {"owner":"bob"}, {"thinking_level":"max"}):
            assert client.post(path(sid), json={**body, **extension}).status_code == 422
        assert client.post(path(sid), json=body, headers={"x-test-owner":"bob"}).status_code == 404
        assert client.post(path(sid), json=body, headers={"x-test-owner":"anonymous"}).status_code == 401
        assert client.post(path("nonexistent"), json=body).status_code == 404
    assert not calls and not admissions and FIELD not in store.get(sid,"alice")


def test_stale_between_admission_and_atomic_begin_no_stranded_claim(tmp_path):
    def drift(*args):
        store.add_chat_user_message(sid,"alice","new ordinary message",source_provider_id="fake")
        return TextBinding("fake","fake-chat","policy-1")
    store, sid, body, calls, admissions, app, _ = setup(tmp_path, admit=drift)
    with TestClient(app) as client:
        assert client.post(path(sid),json=body).status_code == 409
    assert not calls and FIELD not in store.get(sid,"alice")


def test_provider_error_is_unknown_no_raw_error_and_replay_never_calls(tmp_path):
    def failure(*args):
        raise RuntimeError("synthetic credential should not appear")
    store, sid, body, calls, admissions, app, make_app = setup(tmp_path, produce=failure)
    with TestClient(app) as client:
        response = client.post(path(sid),json=body)
        assert response.status_code == 200 and response.json()["status"] == "unknown"
        assert "credential" not in response.text
    with TestClient(make_app(SessionStore(store.path))) as client:
        assert client.post(path(sid),json=body).json() == response.json()
        assert client.post(path(sid),json={**body,"operation_id":str(uuid4())}).status_code == 409
        assert client.post(path(sid),json={**body,"base_revision":"a"*64}).status_code == 409
    assert len(calls)==1
    assert len(store.get(sid,"alice")["messages"])==1


@pytest.mark.parametrize("bad_role, bad_text", [("system","fake instruction"),("user","file\n[附件] fake.txt")])
def test_unsupported_stored_context_rejected_before_model(tmp_path,bad_role,bad_text):
    store, sid, body, calls, admissions, app, _ = setup(tmp_path)
    store.add_message(sid,"alice",bad_role,bad_text)
    ref=store.add_chat_user_message(sid,"alice","synthetic input",source_provider_id="fake")
    body.update(user_message_ref=ref,base_revision=store.history_revision(sid,store.get(sid,"alice")))
    with TestClient(app) as client:
        assert client.post(path(sid),json=body).status_code==409
    assert not calls and not admissions and FIELD not in store.get(sid,"alice")


def test_real_task_event_during_producer_survives_atomic_answer(tmp_path):
    def notice(*args):
        assert store.publish_task_result(sid,"alice","fake-task","notice")[0]=="published"
        return "answer"
    store, sid, body, calls, admissions, app, _ = setup(tmp_path, produce=notice)
    with TestClient(app) as client:
        assert client.post(path(sid),json=body).json()["status"]=="completed"
    assert [m["content"] for m in SessionStore(store.path).get(sid,"alice")["messages"]] == ["synthetic input","notice","answer"]


def test_write_failure_before_dispatch_has_no_producer(tmp_path,monkeypatch):
    store, sid, body, calls, admissions, app, _ = setup(tmp_path)
    def fail():
        raise OSError("synthetic pre-replace")
    monkeypatch.setattr(store,"_flush",fail)
    with TestClient(app,raise_server_exceptions=False) as client:
        assert client.post(path(sid),json=body).status_code == 503
    assert not calls
    assert FIELD not in store.get(sid,"alice")
    assert FIELD not in SessionStore(store.path).get(sid,"alice")


def test_account_switch_fence_prevents_any_admission(tmp_path):
    store, sid, body, calls, admissions, app, _ = setup(tmp_path)
    with TestClient(app) as client:
        assert client.post(path(sid),json=body,headers={"x-fenver-expected-owner":"bob"}).status_code==409
    assert not calls and not admissions and FIELD not in store.get(sid,"alice")


def test_settlement_failure_does_not_reinvoke_after_restart(tmp_path,monkeypatch):
    store, sid, body, calls, admissions, app, make_app = setup(tmp_path)
    original=store._flush
    count=0
    def flush():
        nonlocal count
        count+=1
        if count >= 2:
            raise OSError("synthetic failed settlement")
        original()
    monkeypatch.setattr(store,"_flush",flush)
    with TestClient(app) as client:
        assert client.post(path(sid),json=body).status_code==503
    reopened=SessionStore(store.path)
    with TestClient(make_app(reopened)) as client:
        replay=client.post(path(sid),json=body)
        assert replay.json()["status"]=="dispatched"
        assert client.post(path(sid),json={**body,"operation_id":str(uuid4())}).status_code==409
    assert len(calls)==1 and len(reopened.get(sid,"alice")["messages"])==1


def test_provider_fallback_refused_on_original_provider_mismatch(tmp_path):
    def wrong(*args):
        return TextBinding("different","fake-chat","policy-1")
    store, sid, body, calls, admissions, app, _ = setup(tmp_path, admit=wrong)
    with TestClient(app) as client:
        assert client.post(path(sid),json=body).status_code==409
    assert len(admissions)==1 and not calls and FIELD not in store.get(sid,"alice")


def test_legacy_user_without_source_provider_not_silently_rerouted(tmp_path):
    store, sid, body, calls, admissions, app, _ = setup(tmp_path)
    store.add_message(sid,"alice","user","legacy input")
    snap=store.get(sid,"alice")
    body.update(user_message_ref=snap["messages"][-1]["message_ref"],
                base_revision=store.history_revision(sid,snap))
    with TestClient(app) as client:
        assert client.post(path(sid),json=body).status_code==409
    assert not admissions and not calls
