"""Actual protected versioned SSE endpoint, with real main and fake upstream."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app import main
from app.core import auth_router as ar, stream_runs
from app.session.regeneration_claim import FIELD, observe_regeneration
from app.session.session_store import SessionStore
from .test_v025_stream_cancel_contract import (
    GatedStream, _chunk, _frames, _usage_chunk, _usage_row, _wait_until,
    clean_usage, real_stream, _clean_runs,
)


def path(sid):
    return f"/v1/sessions/{sid}/regeneration/plain-text-v1/stream"


@pytest.fixture
def registered(client):
    # The real main app is default-off. Only this isolated fixture opts in.
    assert client.post(path("unregistered"),json={}).status_code==404
    before=list(main.app.router.routes)
    main.app.include_router(main.regeneration_stream_router())
    ar._CHATS.clear()
    try:
        yield
    finally:
        main.app.router.routes[:]=before
        ar._CHATS.clear()


def setup(client, owner="default_user", headers=None):
    headers={**(headers or {}),"X-Fenver-Expected-Owner":owner}
    sid=client.post("/v1/sessions",headers=headers).json()["session_id"]
    ref=main.sessions_store.add_chat_user_message(sid,owner,"question",source_provider_id="fake-model")
    rev=client.get(f"/v1/sessions/{sid}",headers=headers).headers["X-Fenver-History-Revision"]
    return sid,dict(operation_id=str(uuid4()),user_message_ref=ref,base_revision=rev),headers


def frames(response):
    assert response.status_code==200, response.text
    return [p for _,p in _frames(response.text)]


def receipt(sid, body, owner="default_user"):
    return observe_regeneration(SessionStore(main.sessions_store.path),principal_id=owner,
        session_id=sid,operation_id=body["operation_id"],base_revision=body["base_revision"],
        user_message_ref=body["user_message_ref"])


def test_real_endpoint_replay_scope_and_restart_no_second_model(client,registered,real_stream,clean_usage):
    sid,body,headers=setup(client)
    upstream=real_stream([[_chunk("answer"),_usage_chunk()]])
    result=frames(client.post(path(sid),json=body,headers=headers))
    rid=result[0]["run_id"]
    assert result[0]["user_message_ref"]==body["user_message_ref"]
    assert result[-1]["status"]=="completed"
    saved=receipt(sid,body)
    assert saved.status=="completed" and saved.answer_ref
    assert [m["role"] for m in main.sessions_store.get(sid,"default_user")["messages"]]==["user","assistant"]
    assert frames(client.post(path(sid),json=body,headers=headers))[-1]["run_id"]==rid
    assert frames(client.post(path(sid),json=body,headers={**headers,"Last-Event-ID":f"{rid}:1"}))[-1]["type"]=="done"
    # Old ordinary endpoint cannot resume or cancel registered regeneration.
    assert client.post("/v1/chat/stream",json={"messages":[]},headers={"Last-Event-ID":f"{rid}:1"}).status_code==410
    assert client.post(f"/v1/chat/stream/{rid}/cancel").status_code==404
    assert client.post(path(sid),json={**body,"base_revision":"0"*64},headers=headers).status_code==409
    assert client.post(path(sid),json=body,headers={**headers,"Last-Event-ID":"wrong:1"}).status_code==410
    stream_runs.clear_all_for_tests()
    assert client.post(path(sid),json=body,headers=headers).status_code==410
    assert receipt(sid,body).answer_ref==saved.answer_ref
    assert len(upstream.calls)==1 and _usage_row("default_user")["calls"]==1


def test_concurrent_same_op_uses_single_receipt_and_upstream(client,registered,real_stream,clean_usage,monkeypatch):
    sid,body,headers=setup(client)
    upstream=real_stream([[_chunk("answer"),_usage_chunk()]])
    both=Barrier(2)
    original=main._prepare_chat
    def prepare(*a,**kw):
        value=original(*a,**kw)
        both.wait(timeout=5)
        return value
    monkeypatch.setattr(main,"_prepare_chat",prepare)
    def go(_):
        return frames(client.post(path(sid),json=body,headers=headers))
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(go,range(2)))
    assert {result[-1]["run_id"] for result in results}=={receipt(sid,body).run_id}
    assert len(upstream.calls)==1 and _usage_row("default_user")["calls"]==1


def test_real_auth_requires_owner_and_does_not_leak_cross_scope(client,registered,enforced,real_stream,clean_usage):
    ah=enforced("重生成甲")
    bh=enforced("重生成乙")
    ua=client.get("/v1/auth/me",headers=ah).json()["user_id"]
    ub=client.get("/v1/auth/me",headers=bh).json()["user_id"]
    sid,body,headers=setup(client,ua,ah)
    upstream=real_stream([])
    assert client.post(path(sid),json=body).status_code==401
    assert client.post(path(sid),json=body,headers={**bh,"X-Fenver-Expected-Owner":ub}).status_code==404
    assert client.post(path(sid),json=body,headers=ah).status_code==409
    assert client.post(path(sid),json=body,headers={**ah,"X-Fenver-Expected-Owner":ub}).status_code==409
    assert client.post(path(sid),json={**body,"provider":"other"},headers=headers).status_code==422
    assert client.post(path(sid),json=body,headers={**headers,"Last-Event-ID":"unknown:0"}).status_code==410
    assert not upstream.calls and FIELD not in main.sessions_store.get(sid,ua)


@pytest.mark.parametrize("guard",["quota","rate","provider","changed","history"])
def test_fail_closed_before_durable_dispatch(client,registered,real_stream,clean_usage,monkeypatch,guard):
    sid,body,headers=setup(client)
    upstream=real_stream([])
    expected=409
    if guard=="quota":
        monkeypatch.setattr(main.credits,"shadow_limit_exceeded",lambda _:True)
        expected=402
    elif guard=="rate":
        for _ in range(ar.MAX_CHAT_CALLS_PER_WINDOW):
            ar.note_chat("127.0.0.1","default_user")
        expected=429
    elif guard=="provider":
        original=main.provider_store.get
        monkeypatch.setattr(main.provider_store,"get",lambda pid:None if pid=="fake-model" else original(pid))
    elif guard=="changed":
        original=main.launch_reserved_regeneration
        get=main.provider_store.get
        def launch(*a,**kw):
            def changed(pid):
                r=get(pid)
                return {**r,"model":"changed-model"} if r else r
            monkeypatch.setattr(main.provider_store,"get",changed)
            return original(*a,**kw)
        monkeypatch.setattr(main,"launch_reserved_regeneration",launch)
    else:
        main.sessions_store.add_chat_user_message(sid,"default_user","new",source_provider_id="fake-model")
    response=client.post(path(sid),json=body,headers=headers)
    assert response.status_code==expected, response.text
    assert not upstream.calls and FIELD not in main.sessions_store.get(sid,"default_user")


def test_dedicated_cancel_real_partial_and_replay(client,registered,real_stream,clean_usage):
    sid,body,headers=setup(client)
    stream=GatedStream([_chunk("part"),_usage_chunk()])
    upstream=real_stream([stream])
    with ThreadPoolExecutor(1) as pool:
        request=pool.submit(client.post,path(sid),json=body,headers=headers)
        assert _wait_until(lambda: stream._pulled==2)
        result=client.post(path(sid)+"/cancel",json=body,headers=headers)
        assert result.status_code==200 and result.json()["status"]=="cancelled"
        response=request.result(timeout=6)
    done=frames(response)[-1]
    assert done["type"]=="done" and done["status"]=="cancelled"
    assert receipt(sid,body).status=="cancelled"
    assert main.sessions_store.get(sid,"default_user")["messages"][-1]["content"]=="part"
    assert len(upstream.calls)==1 and _usage_row("default_user")["calls"]==1
