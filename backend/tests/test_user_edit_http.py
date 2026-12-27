"""Real opt-in edit route and shared SSE engine, synthetic provider only."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app import main
from app.core import stream_runs
from app.core import auth_router as ar
from app.session.regeneration_claim import FIELD
from app.session.session_store import SessionStore, ORDINARY_REPLAY_CONTEXT
from app.session.user_edit import observe_user_edit
from tests.test_message_actions import sessions
from tests.test_v025_stream_cancel_contract import (
    GatedStream, _chunk, _usage_chunk, _usage_row, _wait_until, clean_usage, _clean_runs,
)
from tests.test_answer_replacement_http import (
    upstream, seed, frames, stop, rows, body_for, OWNER, HEADERS,
)


def path(sid):
    return f"/v1/sessions/{sid}/regeneration/plain-text-edit-sse-v1"


def req(client, sid, store, **kw):
    return dict(body_for(client, sid, store, **kw), content="edited question")


def receipt(store, sid, body, owner=OWNER):
    return observe_user_edit(SessionStore(store.path), principal_id=owner, session_id=sid,
                             operation_id=body["operation_id"], base_revision=body["base_revision"],
                             user_ref=body["user_message_ref"], assistant_ref=body["assistant_message_ref"],
                             content=body["content"])


@pytest.fixture
def registered_edit(client, monkeypatch, tmp_path):
    from app.agents import task_store
    assert client.post(path("unregistered")+"/stream", json={}).status_code == 404
    before = list(main.app.router.routes)
    main.app.include_router(main.user_edit_stream_router())
    main.app.include_router(main.answer_replacement_stream_router())
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr(task_store, "task_store", task_store._TaskStore())
    monkeypatch.setattr(task_store, "edit_dependency_restore_uncertain", False)
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path/"tasks.json"))
    monkeypatch.setenv("SCHEDULED_ACTIONS_DB_PATH", str(tmp_path/"plans.json"))
    ar._CHATS.clear()
    try:
        yield
    finally:
        main.app.router.routes[:] = before
        ar._CHATS.clear()


@pytest.fixture
def alternate_default(monkeypatch):
    """Emulate other tests or a user selecting a different valid provider."""
    store = main.provider_store
    original = store.get("fake-model")
    assert original is not None
    other = {**original, "id": "synthetic-alt-edit-model", "model": "alt-edit-chat",
             "is_default": False}
    monkeypatch.setattr(store, "_items", [*store._items, other])
    monkeypatch.setattr(store, "_prefs", {**store._prefs, OWNER: other["id"]})
    assert store.default_for(OWNER)["id"] == other["id"]
    return other["id"]


def test_edit_declares_proven_pair_and_replaces_both_atomically_no_rebill(client, registered_edit, sessions, upstream, clean_usage, alternate_default):
    sid, calls, builds = seed(client, sessions, upstream, [_chunk("new answer"), stop(), _usage_chunk()])
    before = rows(sessions,sid)
    body = req(client,sid,sessions)
    eligibility = client.get(path(sid)+"/eligibility",headers=HEADERS,params={"base_revision":body["base_revision"]})
    assert eligibility.status_code==200 and eligibility.headers["Cache-Control"]=="no-store"
    assert eligibility.json()=={"version":"plain-text-edit-sse-v1","eligible":True,
        **{k:body[k] for k in ("base_revision","user_message_ref","assistant_message_ref")}}
    assert FIELD not in sessions.get(sid,OWNER) and len(calls.calls)==1
    terminal = frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]
    assert terminal["status"]=="completed"
    saved = receipt(sessions,sid,body)
    new = rows(sessions,sid)
    assert [r["content"] for r in new] == ["edited question","new answer"]
    assert new[0]["message_ref"]==saved.user_ref!=before[0]["message_ref"]
    assert new[1]["message_ref"]==saved.answer_ref!=before[1]["message_ref"]
    assert new[1]["message_id"]!=before[1]["message_id"] and ORDINARY_REPLAY_CONTEXT in new[1]
    assert len(calls.calls)==2 and calls.calls[-1]["messages"]==[{"role":"user","content":"edited question"}]
    assert builds==[{},{"max_retries":0}] and _usage_row(OWNER)["calls"]==2
    assert _usage_row(OWNER, alternate_default) is None
    assert frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]["run_id"]==saved.run_id
    assert frames(client.post(path(sid)+"/stream",headers={**HEADERS,"Last-Event-ID":f"{saved.run_id}:1"},json=body))[-1]["status"]=="completed"
    assert client.post(path(sid)+"/stream",headers=HEADERS,json={**body,"content":"different"}).status_code==409
    v2=f"/v1/sessions/{sid}/regeneration/plain-text-sse-v2/stream"
    assert client.post(v2,headers=HEADERS,json={k:v for k,v in body.items() if k!="content"}).status_code==409
    assert client.post(path(sid)+"/stream/cancel",headers=HEADERS,json=body).json()["status"]=="warning"
    stream_runs.clear_all_for_tests()
    assert client.post(path(sid)+"/stream",headers=HEADERS,json=body).status_code==410
    assert len(calls.calls)==2 and receipt(sessions,sid,body).status=="completed"


@pytest.mark.parametrize("failure",["stale","wrong-owner","unchanged","whitespace","event","task","schedule","pipeline","proof","ambiguous-task-store"])
def test_ineligible_edit_never_calls_model(client, registered_edit, sessions, upstream, clean_usage, monkeypatch, failure):
    from app.agents import task_store
    from app.core import scheduled_actions
    sid,calls,_=seed(client,sessions,upstream)
    body=req(client,sid,sessions)
    headers=HEADERS
    if failure=="stale":
        sessions.add_chat_user_message(sid,OWNER,"newer",source_provider_id="fake-model")
    elif failure=="wrong-owner":
        headers={"X-Fenver-Expected-Owner":"different"}
    elif failure=="unchanged":
        body["content"]="question"
    elif failure=="whitespace":
        body["content"]=" edited question "
    elif failure=="event":
        sessions.publish_task_result(sid,OWNER,str(uuid4()),"task result")
        body["base_revision"]=client.get(f"/v1/sessions/{sid}",headers=HEADERS).headers["X-Fenver-History-Revision"]
    elif failure=="task":
        task=task_store.Task("synthetic",user_id=OWNER,provider_id="fake-model")
        task.steering_session_id=sid
        task_store.task_store[task.task_id]=task
    elif failure=="schedule":
        service=scheduled_actions.service()
        from datetime import timedelta
        service.propose(OWNER,sid,str(uuid4()),{"kind":"reminder","title":"synthetic","text":"reminder",
            "due_at":(service.clock()+timedelta(days=1)).isoformat(),"timezone":"UTC"})
    elif failure=="pipeline":
        monkeypatch.setattr(main,"USE_PIPELINE",True)
    elif failure=="proof":
        with sessions._lock:
            sessions._sessions[sid]["messages"][-1].pop(ORDINARY_REPLAY_CONTEXT)
        body=req(client,sid,sessions)
    else:
        monkeypatch.setattr(task_store,"edit_dependency_restore_uncertain",True)
    before=rows(sessions,sid)
    assert client.post(path(sid)+"/stream",headers=headers,json=body).status_code==409
    assert rows(sessions,sid)==before and len(calls.calls)==1 and FIELD not in sessions.get(sid,OWNER)
    if failure not in ("unchanged","whitespace","wrong-owner","stale"):
        response=client.get(path(sid)+"/eligibility",headers=HEADERS,params={"base_revision":body["base_revision"]})
        assert response.status_code==200 and response.json()=={"version":"plain-text-edit-sse-v1","eligible":False,"base_revision":body["base_revision"]}


@pytest.mark.parametrize("failure",["cancel","unknown","disk","concurrent"])
def test_two_row_failure_or_cancel_preserves_existing_history(client, registered_edit, sessions, upstream, clean_usage, monkeypatch,failure):
    held=GatedStream([_chunk("partial"),stop(),_usage_chunk()],free=1,gate_seconds=0.5)
    output = held if failure in ("cancel","concurrent") else [_chunk("new"), *([stop()] if failure=="disk" else []),_usage_chunk()]
    sid,calls,_=seed(client,sessions,upstream,output)
    body=req(client,sid,sessions);before=rows(sessions,sid)
    if failure=="disk":
        flush=sessions._flush;writes=[]
        def fail_second():
            writes.append(1)
            if len(writes)==2:
                raise OSError("synthetic settlement fault")
            return flush()
        monkeypatch.setattr(sessions,"_flush",fail_second)
    if failure in ("cancel","concurrent"):
        with ThreadPoolExecutor(1) as pool:
            pending=pool.submit(client.post,path(sid)+"/stream",headers=HEADERS,json=body)
            assert _wait_until(lambda:held._pulled==1)
            assert rows(sessions,sid)==before
            if failure=="cancel":
                assert client.post(path(sid)+"/stream/cancel",headers=HEADERS,json=body).json()["status"]=="cancelled"
            else:
                sessions.add_chat_user_message(sid,OWNER,"newer",source_provider_id="fake-model")
                with held._cv:
                    held._free=3
                    held._cv.notify_all()
            terminal=frames(pending.result(timeout=8))[-1]
    else:
        terminal=frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]
    saved=receipt(sessions,sid,body)
    assert saved.status=={"cancel":"cancelled","unknown":"unknown","disk":"dispatched","concurrent":"failed"}[failure]
    assert saved.answer_ref is None and saved.user_ref is None
    assert terminal.get("status")=="cancelled" if failure=="cancel" else terminal["type"]=="error"
    expected=rows(sessions,sid)
    assert expected[:2]==before and (len(expected)==3 if failure=="concurrent" else len(expected)==2)
    assert rows(SessionStore(sessions.path),sid)==expected
    assert len(calls.calls)==2


def test_simultaneous_identical_edit_claim_dispatches_once(client, registered_edit,sessions,upstream,clean_usage,monkeypatch,alternate_default):
    sid,calls,_=seed(client,sessions,upstream,[_chunk("new"),stop(),_usage_chunk()])
    body=req(client,sid,sessions);gate=Barrier(2)
    original=main._prepare_chat
    def prepare(*a,**kw):
        prepared=original(*a,**kw);gate.wait(timeout=5);return prepared
    monkeypatch.setattr(main,"_prepare_chat",prepare)
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda _:frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body)),range(2)))
    assert {r[-1]["run_id"] for r in results}=={receipt(sessions,sid,body).run_id}
    assert len(calls.calls)==2 and _usage_row(OWNER)["calls"]==2
    assert _usage_row(OWNER, alternate_default) is None


@pytest.mark.parametrize("dependency",["task","plan","result"])
def test_new_dependency_during_actual_edit_refuses_both_row_replacement(client,registered_edit,sessions,upstream,clean_usage,dependency):
    from app.agents import task_store
    from app.core import scheduled_actions
    from datetime import timedelta
    held=GatedStream([_chunk("partial"),stop(),_usage_chunk()],free=1,gate_seconds=0.5)
    sid,calls,_=seed(client,sessions,upstream,held)
    body=req(client,sid,sessions); before=rows(sessions,sid)
    with ThreadPoolExecutor(1) as pool:
        pending=pool.submit(client.post,path(sid)+"/stream",headers=HEADERS,json=body)
        assert _wait_until(lambda:held._pulled==1)
        assert rows(sessions,sid)==before
        if dependency=="task":
            task=task_store.Task("synthetic",user_id=OWNER,provider_id="fake-model")
            task.steering_session_id=sid
            task_store.task_store[task.task_id]=task
        elif dependency=="plan":
            service=scheduled_actions.service()
            service.propose(OWNER,sid,str(uuid4()),{"kind":"reminder","title":"synthetic","text":"reminder",
                "due_at":(service.clock()+timedelta(days=1)).isoformat(),"timezone":"UTC"},
                assistant_message_id=before[1]["message_id"])
        else:
            sessions.publish_task_result(sid,OWNER,str(uuid4()),"new event")
        with held._cv:
            held._free=3
            held._cv.notify_all()
        terminal=frames(pending.result(timeout=8))[-1]
    assert terminal["type"]=="error" and receipt(sessions,sid,body).status=="failed"
    new=rows(sessions,sid)
    assert new[:2]==before and (len(new)==3 if dependency=="result" else len(new)==2)
    assert len(calls.calls)==2


def test_cross_account_read_write_is_non_enumerating_and_conflict_is_read_only(client,registered_edit,sessions,upstream,clean_usage,enforced):
    ah,bh=enforced("安全编辑甲"),enforced("安全编辑乙")
    uid_a=client.get("/v1/auth/me",headers=ah).json()["user_id"]
    uid_b=client.get("/v1/auth/me",headers=bh).json()["user_id"]
    a={**ah,"X-Fenver-Expected-Owner":uid_a}; b={**bh,"X-Fenver-Expected-Owner":uid_b}
    sid,calls,_=seed(client,sessions,upstream,owner=uid_a,headers=a)
    body=req(client,sid,sessions,owner=uid_a,headers=a)
    assert client.get(path(sid)+"/eligibility",headers=b,params={"base_revision":body["base_revision"]}).status_code==404
    assert client.post(path(sid)+"/stream",headers=b,json=body).status_code==404
    assert client.get(path(sid)+"/eligibility",headers=a,params={"base_revision":"1"*64}).status_code==409
    assert client.post(path(sid)+"/stream",headers=a,json={**body,"messages":[]}).status_code==422
    assert FIELD not in sessions.get(sid,uid_a) and len(calls.calls)==1


def test_new_user_pair_can_be_regenerated_by_existing_v2(client,registered_edit,sessions,upstream,clean_usage):
    sid,calls,_=seed(client,sessions,upstream,[_chunk("edited answer"),stop(),_usage_chunk()],
                       [_chunk("regenerated"),stop(),_usage_chunk()])
    body=req(client,sid,sessions)
    assert frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]["status"]=="completed"
    new=rows(sessions,sid)
    v2=f"/v1/sessions/{sid}/regeneration/plain-text-sse-v2/stream"
    assert frames(client.post(v2,headers=HEADERS,json=body_for(client,sid,sessions)))[-1]["status"]=="completed"
    assert rows(sessions,sid)[0]==new[0] and rows(sessions,sid)[1]["content"]=="regenerated"
    assert len(calls.calls)==3


def test_edit_refuses_mismatched_durable_task_link_inventory(client,registered_edit,sessions,upstream,clean_usage):
    from app.agents import task_store
    import json
    from pathlib import Path
    sid,calls,_=seed(client,sessions,upstream)
    body=req(client,sid,sessions)
    task=task_store.Task("synthetic",user_id=OWNER,provider_id="fake-model")
    task_store.task_store[task.task_id]=task
    path_db=Path(task_store._default_path())
    persisted=json.loads(path_db.read_text(encoding="utf-8"))
    persisted["tasks"][task.task_id]["steering_session_id"]=sid
    path_db.write_text(json.dumps(persisted),encoding="utf-8")
    assert client.post(path(sid)+"/stream",headers=HEADERS,json=body).status_code==409
    assert len(calls.calls)==1 and FIELD not in sessions.get(sid,OWNER)
