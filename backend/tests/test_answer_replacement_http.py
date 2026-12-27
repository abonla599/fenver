"""Actual opt-in main/SSE engine, synthetic provider; no model network."""
import importlib
import types
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app import main
from app.core import auth_router as ar, stream_runs
from app.session.answer_replacement import observe_answer_replacement
from app.session.regeneration_claim import FIELD
from app.session.session_store import ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT, SessionStore
from tests.test_message_actions import sessions
from tests.test_v025_stream_cancel_contract import (
    FakeClient, GatedStream, _chunk, _frames, _tool_call_chunk, _usage_chunk, _usage_row,
    _wait_until, clean_usage, _clean_runs,
)

OWNER = "default_user"
HEADERS = {"X-Fenver-Expected-Owner": OWNER}


def path(sid):
    return f"/v1/sessions/{sid}/regeneration/plain-text-sse-v2/stream"


def stop(reason="stop"):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(delta=None, finish_reason=reason)], usage=None)


def frames(response):
    assert response.status_code == 200, response.text
    return [payload for _, payload in _frames(response.text)]


def rows(store, sid, owner=OWNER):
    return store.get(sid, owner)["messages"]


def body_for(client, sid, store, owner=OWNER, headers=HEADERS):
    actual = rows(store, sid, owner)
    return dict(operation_id=str(uuid4()), user_message_ref=actual[-2]["message_ref"],
                assistant_message_ref=actual[-1]["message_ref"],
                base_revision=client.get(f"/v1/sessions/{sid}", headers=headers).headers["X-Fenver-History-Revision"])


def receipt(store, sid, body, owner=OWNER):
    return observe_answer_replacement(SessionStore(store.path), principal_id=owner, session_id=sid,
        operation_id=body["operation_id"], base_revision=body["base_revision"],
        user_ref=body["user_message_ref"], assistant_ref=body["assistant_message_ref"])


@pytest.fixture
def registered(client, monkeypatch):
    assert client.post(path("unregistered"), json={}).status_code == 404
    before = list(main.app.router.routes)
    main.app.include_router(main.answer_replacement_stream_router())
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    ar._CHATS.clear()
    try:
        yield
    finally:
        main.app.router.routes[:] = before
        ar._CHATS.clear()


@pytest.fixture
def upstream(monkeypatch):
    import app.core.streaming as streaming
    # This module is collected before existing quote/cancellation tests that
    # import this exception class. Restore its identity around the real-engine
    # reload so their deterministic cancellation substitutes stay valid.
    original_cancel = streaming.StreamCancelled
    importlib.reload(streaming)
    streaming.StreamCancelled = original_cancel
    holder = {}
    builds = []
    def build(provider, **kwargs):
        builds.append(kwargs)
        return holder["client"]
    monkeypatch.setattr(streaming, "build_client", build)
    def install(rounds):
        holder["client"] = FakeClient(rounds)
        return holder["client"].chat.completions, builds
    yield install
    importlib.reload(streaming)
    streaming.StreamCancelled = original_cancel


def seed(client, store, upstream, *more, owner=OWNER, headers=HEADERS, messages=None):
    calls, builds = upstream([[_chunk("original"), stop(), _usage_chunk()], *more])
    sid = client.post("/v1/sessions", headers=headers).json()["session_id"]
    result = frames(client.post("/v1/chat/stream", headers=headers,
        json={"session_id": sid, "provider": "fake-model",
              "messages": messages or [{"role": "user", "content": "question"}]}))
    assert result[-1]["status"] == "completed"
    assert len(calls.calls) == 1
    assert rows(store, sid, owner)[-2]["source_provider_id"] == "fake-model"
    return sid, calls, builds


def test_actual_proven_replay_atomic_new_ids_chain_and_no_double_billing(client, registered, sessions, upstream, clean_usage):
    sid, calls, builds = seed(client, sessions, upstream,
        [_chunk("replacement"), stop(), _usage_chunk()], [_chunk("again"), stop(), _usage_chunk()])
    before = rows(sessions, sid)
    assert ORDINARY_ANSWER_BINDING in before[-1] and ORDINARY_REPLAY_CONTEXT in before[-1]
    body = body_for(client, sid, sessions)
    assert all(ORDINARY_REPLAY_CONTEXT not in row and ORDINARY_ANSWER_BINDING not in row
               for row in client.get(f"/v1/sessions/{sid}").json()["messages"])
    result = frames(client.post(path(sid), headers=HEADERS, json=body))
    saved = receipt(sessions, sid, body)
    assert result[-1]["status"] == "completed" and saved.status == "completed"
    new = rows(sessions, sid)
    assert new[0] == before[0] and len(new) == 2 and new[-1]["content"] == "replacement"
    assert new[-1]["message_ref"] == saved.answer_ref != before[-1]["message_ref"]
    assert new[-1]["message_id"] != before[-1]["message_id"]
    assert ORDINARY_REPLAY_CONTEXT in new[-1]
    assert calls.calls[0]["messages"] == calls.calls[1]["messages"]
    assert builds == [{}, {"max_retries": 0}]
    assert frames(client.post(path(sid), headers=HEADERS, json=body))[-1]["run_id"] == saved.run_id
    assert frames(client.post(path(sid), headers={**HEADERS, "Last-Event-ID": f"{saved.run_id}:1"}, json=body))[-1]["status"] == "completed"
    assert client.post("/v1/chat/stream", headers={"Last-Event-ID": f"{saved.run_id}:1"}, json={"messages": []}).status_code == 410
    assert client.post(f"/v1/chat/stream/{saved.run_id}/cancel").status_code == 404
    assert client.post(path(sid)+"/cancel",headers=HEADERS,json=body).json()["status"] == "warning"
    assert len(calls.calls) == 2 and _usage_row(OWNER)["calls"] == 2
    again = body_for(client, sid, sessions)
    assert frames(client.post(path(sid),headers=HEADERS,json=again))[-1]["status"] == "completed"
    assert rows(sessions,sid)[-1]["content"] == "again"
    assert len(calls.calls) == 3 and _usage_row(OWNER)["calls"] == 3
    stream_runs.clear_all_for_tests()
    assert client.post(path(sid),headers=HEADERS,json=again).status_code == 410
    assert receipt(sessions,sid,again).status == "completed"
    assert len(calls.calls) == 3


@pytest.mark.parametrize("case", ["fabricated-context", "system-context", "association-only", "changed-provider", "stale", "edited-prefix", "restart-secret"])
def test_unproved_or_changed_context_is_refused_without_dispatch(client, registered, sessions, upstream, clean_usage, monkeypatch, case):
    prompt = ([{"role":"assistant","content":"unpersisted fabricated history"},{"role":"user","content":"question"}]
              if case == "fabricated-context" else [{"role":"system","content":"client system"},{"role":"user","content":"question"}]
              if case == "system-context" else None)
    if case == "association-only":
        sid = client.post("/v1/sessions").json()["session_id"]
        ref = sessions.add_chat_user_message(sid, OWNER, "question", source_provider_id="fake-model")
        sessions.add_chat_assistant_message(sid, OWNER, "original", str(uuid4()),user_message_ref=ref,ordinary_status="completed")
        calls, builds = upstream([])
    else:
        sid, calls, builds = seed(client, sessions, upstream, messages=prompt)
    body = body_for(client, sid, sessions)
    if case == "changed-provider":
        original = main.provider_store.get
        monkeypatch.setattr(main.provider_store,"get",lambda pid: {**original(pid),"model":"changed"} if original(pid) else None)
    elif case in ("stale", "edited-prefix"):
        current = client.get(f"/v1/sessions/{sid}").json()["messages"]
        current.insert(0, {"role":"user","content":"different prior"})
        assert sessions.replace(sid, OWNER,current,base_revision=body["base_revision"])
        if case == "edited-prefix":
            body = body_for(client,sid,sessions)
    elif case == "restart-secret":
        monkeypatch.setattr("app.session.ordinary_replay._SECRET",b"new-process-key")
    before = rows(sessions,sid)
    assert client.post(path(sid), headers=HEADERS, json=body).status_code == 409
    assert rows(sessions,sid) == before and FIELD not in sessions.get(sid,OWNER)
    assert len(calls.calls) == (0 if case == "association-only" else 1)


def test_scope_different_owner_and_client_hints_never_dispatch(client, registered, sessions, upstream, clean_usage, enforced):
    ah,bh = enforced("再生成普通甲"),enforced("再生成普通乙")
    uid_a = client.get("/v1/auth/me",headers=ah).json()["user_id"]
    uid_b = client.get("/v1/auth/me",headers=bh).json()["user_id"]
    headers={**ah,"X-Fenver-Expected-Owner":uid_a}
    sid,calls,_ = seed(client,sessions,upstream,owner=uid_a,headers=headers)
    body = body_for(client,sid,sessions,uid_a,headers)
    assert client.post(path(sid),headers={**bh,"X-Fenver-Expected-Owner":uid_b},json=body).status_code == 404
    assert client.post(path(sid),headers=ah,json=body).status_code == 409
    assert client.post(path(sid),headers=headers,json={**body,"messages":[{"role":"user","content":"forged"}]}).status_code == 422
    assert client.post(path(sid),headers={**headers,"Last-Event-ID":"unknown:0"},json=body).status_code == 410
    assert len(calls.calls)==1 and FIELD not in sessions.get(sid,uid_a)


@pytest.mark.parametrize("failure", ["unsolicited-tool", "missing-stop", "length", "reasoning"])
def test_unconfirmed_or_non_plain_output_does_not_replace_or_execute_tools(client, registered, sessions, upstream, clean_usage, monkeypatch, failure):
    if failure == "unsolicited-tool":
        output=[_chunk("partial"), _tool_call_chunk(), stop(), _usage_chunk()]
    elif failure == "missing-stop":
        output=[_chunk("partial"), _usage_chunk()]
    elif failure == "length":
        output=[_chunk("partial"), stop("length"), _usage_chunk()]
    else:
        frame = _chunk("partial")
        frame.choices[0].delta.reasoning_content="must not replay reasoning"
        output=[frame,stop(),_usage_chunk()]
    sid,calls,builds=seed(client,sessions,upstream,output)
    before=rows(sessions,sid)
    tool_calls=[]
    monkeypatch.setattr("app.core.streaming.execute_tool_detailed", lambda *a,**k: tool_calls.append(a))
    body=body_for(client,sid,sessions)
    result=frames(client.post(path(sid),headers=HEADERS,json=body))
    assert result[-1]["type"] == "error" and result[-1]["retryable"] is False
    assert rows(sessions,sid)==before and receipt(sessions,sid,body).status=="unknown"
    assert not tool_calls and len(calls.calls)==2 and builds[-1]=={"max_retries":0}
    assert _usage_row(OWNER)["calls"]==2
    assert frames(client.post(path(sid),headers=HEADERS,json=body))[-1]["type"]=="error"
    assert len(calls.calls)==2


def test_partial_cancel_preserves_old_answer_and_replay_no_rebilling(client,registered,sessions,upstream,clean_usage):
    held=GatedStream([_chunk("partial"),_usage_chunk()])
    sid,calls,_=seed(client,sessions,upstream,held)
    before=rows(sessions,sid); body=body_for(client,sid,sessions)
    with ThreadPoolExecutor(1) as worker:
        pending=worker.submit(client.post,path(sid),headers=HEADERS,json=body)
        assert _wait_until(lambda:held._pulled==2)
        assert rows(sessions,sid)==before
        response=client.post(path(sid)+"/cancel",headers=HEADERS,json=body)
        assert response.status_code==200 and response.json()["status"]=="cancelled"
        result=frames(pending.result(timeout=8))
    assert result[-1]["status"]=="cancelled"
    assert rows(sessions,sid)==before and receipt(sessions,sid,body).status=="cancelled"
    assert len(calls.calls)==2 and _usage_row(OWNER)["calls"]==2
    assert frames(client.post(path(sid),headers=HEADERS,json=body))[-1]["status"]=="cancelled"


def test_concurrent_identical_operation_dispatches_one_provider(client,registered,sessions,upstream,clean_usage,monkeypatch):
    sid,calls,_=seed(client,sessions,upstream,[_chunk("new"),stop(),_usage_chunk()])
    body=body_for(client,sid,sessions)
    gate=Barrier(2)
    actual=main._prepare_chat
    def prepare(*a,**kw):
        result=actual(*a,**kw)
        gate.wait(timeout=5)
        return result
    monkeypatch.setattr(main,"_prepare_chat",prepare)
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda _: frames(client.post(path(sid),headers=HEADERS,json=body)),range(2)))
    assert {r[-1]["run_id"] for r in results} == {receipt(sessions,sid,body).run_id}
    assert len(calls.calls)==2 and _usage_row(OWNER)["calls"]==2


def test_same_provider_policy_recheck_after_claim_pre_dispatch(client,registered,sessions,upstream,clean_usage,monkeypatch):
    sid,calls,_=seed(client,sessions,upstream)
    body=body_for(client,sid,sessions); before=rows(sessions,sid)
    import app.core.streaming as streaming
    build=streaming.build_client
    get=main.provider_store.get
    def change_at_build(provider, **kwargs):
        result=build(provider,**kwargs)
        # Change a non-route property to exercise strict policy beyond route tuple.
        monkeypatch.setattr(main.provider_store,"get",lambda pid:{**get(pid),"label":"changed"} if get(pid) else None)
        return result
    monkeypatch.setattr(streaming,"build_client",change_at_build)
    result=frames(client.post(path(sid),headers=HEADERS,json=body))
    assert result[-1]["type"]=="error" and receipt(sessions,sid,body).status=="unknown"
    assert rows(sessions,sid)==before and len(calls.calls)==1 and _usage_row(OWNER)["calls"]==1


def test_storage_failure_keeps_old_answer_and_durable_dispatch_lock(client,registered,sessions,upstream,clean_usage,monkeypatch):
    sid,calls,_=seed(client,sessions,upstream,[_chunk("new"),stop(),_usage_chunk()])
    body=body_for(client,sid,sessions); before=rows(sessions,sid)
    flush=sessions._flush; writes=[]
    def fail_second():
        writes.append(1)
        if len(writes)==2:
            raise OSError("synthetic settlement fault")
        return flush()
    monkeypatch.setattr(sessions,"_flush",fail_second)
    result=frames(client.post(path(sid),headers=HEADERS,json=body))
    assert result[-1]["type"]=="error" and receipt(sessions,sid,body).status=="dispatched"
    assert rows(sessions,sid)==before == rows(SessionStore(sessions.path),sid)
    assert len(calls.calls)==2 and _usage_row(OWNER)["calls"]==2
    stream_runs.clear_all_for_tests()
    assert client.post(path(sid),headers=HEADERS,json=body).status_code==410
    assert client.post(path(sid),headers=HEADERS,json={**body,"operation_id":str(uuid4())}).status_code==409
    assert len(calls.calls)==2


def test_concurrent_ordinary_history_change_keeps_newer_state(client,registered,sessions,upstream,clean_usage):
    held=GatedStream([_chunk("partial"),stop(),_usage_chunk()],free=1,gate_seconds=0.5)
    sid,calls,_=seed(client,sessions,upstream,held)
    before=rows(sessions,sid); body=body_for(client,sid,sessions)
    # A controllable fake stream completes normally only after the next user
    # append. Closing would instead signal cancellation, so release via free.
    with ThreadPoolExecutor(1) as worker:
        pending=worker.submit(client.post,path(sid),headers=HEADERS,json=body)
        assert _wait_until(lambda:held._pulled==1)
        assert rows(sessions,sid)==before
        sessions.add_chat_user_message(sid,OWNER,"newer",source_provider_id="fake-model")
        with held._cv:
            held._free=3
            # the fixture's __next__ has already entered its old wait; shorten
            # the remaining wait by a normal timeout rather than fake cancel
            held._cv.notify_all()
        result=frames(pending.result(timeout=8))
    assert result[-1]["type"]=="error" and receipt(sessions,sid,body).status=="failed"
    assert rows(sessions,sid)[:-1]==before and rows(sessions,sid)[-1]["content"]=="newer"
    assert len(calls.calls)==2 and _usage_row(OWNER)["calls"]==2


def test_cancel_after_commit_linearization_does_not_change_terminal(client,registered,sessions,upstream,clean_usage,monkeypatch):
    from threading import Event
    sid,calls,_=seed(client,sessions,upstream,[_chunk("new"),stop(),_usage_chunk()])
    body=body_for(client,sid,sessions); entered,release=Event(),Event()
    actual=sessions._flush; writes=[]
    def delayed_settlement():
        writes.append(1)
        if len(writes)==2:
            entered.set()
            assert release.wait(8)
        return actual()
    monkeypatch.setattr(sessions,"_flush",delayed_settlement)
    with ThreadPoolExecutor(2) as workers:
        pending=workers.submit(client.post,path(sid),headers=HEADERS,json=body)
        try:
            assert entered.wait(5)
            cancel=workers.submit(client.post,path(sid)+"/cancel",headers=HEADERS,json=body)
        finally:
            release.set()
        assert frames(pending.result(timeout=8))[-1]["status"]=="completed"
        assert cancel.result(timeout=8).json()["status"]=="warning"
    assert receipt(sessions,sid,body).status=="completed"
    assert rows(sessions,sid)[-1]["content"]=="new" and len(calls.calls)==2


@pytest.mark.parametrize("admission_case",["pipeline","memory","thinking","quote","extra-fields","non-user"])
def test_capture_prohibits_implicit_or_dynamic_replay_context(admission_case):
    from app.session.ordinary_replay import capture_stream_admission
    kwargs={"pipe":None,"used_memory_ids":[],"thinking_index":None,"quote":None}
    messages=[{"role":"user","content":"question"}]
    if admission_case=="pipeline": kwargs["pipe"]=object()
    elif admission_case=="memory": kwargs["used_memory_ids"]=["memory"]
    elif admission_case=="thinking": kwargs["thinking_index"]=1
    elif admission_case=="quote": kwargs["quote"]={"message_ref":"ref"}
    elif admission_case=="extra-fields": messages[0]["name"]="not-canonical"
    else: messages[0]["role"]="assistant"
    assert capture_stream_admission({"id":"fake"},messages,**kwargs) is None


def eligibility_path(sid):
    return f"/v1/sessions/{sid}/regeneration/plain-text-sse-v2/eligibility"


def test_eligibility_is_exact_owner_revision_read_only_and_no_model(client,registered,sessions,upstream,clean_usage,monkeypatch):
    sid,calls,_=seed(client,sessions,upstream)
    body=body_for(client,sid,sessions); before=sessions.get(sid,OWNER)
    disk=__import__('pathlib').Path(sessions.path).read_bytes()
    def forbidden(*a, **k):
        pytest.fail("eligibility must not write or prepare a model call")
    monkeypatch.setattr(sessions,"_flush",forbidden)
    monkeypatch.setattr(main,"_prepare_chat",forbidden)
    monkeypatch.setattr(main,"_throttle_chat",forbidden)
    response=client.get(eligibility_path(sid),headers=HEADERS,params={"base_revision":body["base_revision"]})
    assert response.status_code==200 and response.headers["Cache-Control"]=="no-store"
    assert response.json()=={"version":"plain-text-sse-v2","eligible":True,
        "base_revision":body["base_revision"],"user_message_ref":body["user_message_ref"],
        "assistant_message_ref":body["assistant_message_ref"]}
    assert sessions.get(sid,OWNER)==before and __import__('pathlib').Path(sessions.path).read_bytes()==disk
    assert len(calls.calls)==1 and _usage_row(OWNER)["calls"]==1
    assert client.get(eligibility_path(sid),headers=HEADERS,params={"base_revision":"0"*64}).status_code==409
    assert client.get(eligibility_path(sid),headers=HEADERS).status_code==422
    assert client.get(eligibility_path(sid),params={"base_revision":body["base_revision"]}).status_code==409


@pytest.mark.parametrize("block",["old", "provider", "pipeline", "process-key"])
def test_ineligible_get_declares_no_refs_and_never_dispatches(client,registered,sessions,upstream,clean_usage,monkeypatch,block):
    if block=="old":
        sid=client.post("/v1/sessions").json()["session_id"]
        source=sessions.add_chat_user_message(sid,OWNER,"question",source_provider_id="fake-model")
        sessions.add_chat_assistant_message(sid,OWNER,"old",str(uuid4()),user_message_ref=source,ordinary_status="completed")
        calls,_=upstream([])
    else:
        sid,calls,_=seed(client,sessions,upstream)
    body=body_for(client,sid,sessions)
    if block=="provider":
        get=main.provider_store.get
        monkeypatch.setattr(main.provider_store,"get",lambda pid:{**get(pid),"model":"changed"} if get(pid) else None)
    elif block=="pipeline":
        monkeypatch.setattr(main,"USE_PIPELINE",True)
    elif block=="process-key":
        monkeypatch.setattr("app.session.ordinary_replay._SECRET",b"new-process-key")
    before=sessions.get(sid,OWNER)
    response=client.get(eligibility_path(sid),headers=HEADERS,params={"base_revision":body["base_revision"]})
    assert response.status_code==200
    assert response.json()=={"version":"plain-text-sse-v2","eligible":False,"base_revision":body["base_revision"]}
    assert client.post(path(sid),headers=HEADERS,json=body).status_code==409
    assert sessions.get(sid,OWNER)==before and FIELD not in before
    assert len(calls.calls)==(0 if block=="old" else 1)


def test_eligibility_cross_owner_and_concurrent_change_do_not_expose_ids(client,registered,sessions,upstream,clean_usage,enforced,monkeypatch):
    ah,bh=enforced("资格甲"),enforced("资格乙")
    ua=client.get("/v1/auth/me",headers=ah).json()["user_id"]
    ub=client.get("/v1/auth/me",headers=bh).json()["user_id"]
    headers={**ah,"X-Fenver-Expected-Owner":ua}
    sid,calls,_=seed(client,sessions,upstream,owner=ua,headers=headers)
    body=body_for(client,sid,sessions,ua,headers)
    params={"base_revision":body["base_revision"]}
    denied=client.get(eligibility_path(sid),headers={**bh,"X-Fenver-Expected-Owner":ub},params=params)
    assert denied.status_code==404 and body["assistant_message_ref"] not in denied.text
    assert client.get(eligibility_path(sid),params=params).status_code==401
    assert client.get(eligibility_path(sid),headers={**ah,"X-Fenver-Expected-Owner":ub},params=params).status_code==409
    from app.session import answer_replacement_http as router_module
    original=router_module.preview_answer_replacement
    def changed(*a,**kw):
        result=original(*a,**kw)
        sessions.add_chat_user_message(sid,ua,"concurrent mutation",source_provider_id="fake-model")
        return result
    monkeypatch.setattr(router_module,"preview_answer_replacement",changed)
    stale=client.get(eligibility_path(sid),headers=headers,params=params)
    assert stale.status_code==409 and body["assistant_message_ref"] not in stale.text
    assert len(calls.calls)==1
