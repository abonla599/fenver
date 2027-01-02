"""Fresh current transcript policy, actual pipeline-on with synthetic model only."""
import types
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest
from app import main, pipeline
from app.core import auth_router as ar
from app.session.ordinary_replay import CURRENT_CHAT_VERSION
from app.session.answer_replacement_http import CURRENT_CHAT_EDIT_VERSION, CURRENT_CHAT_POLICY
from app.session.regeneration_claim import FIELD
from app.session.session_store import ORDINARY_REPLAY_CONTEXT
from tests.test_message_actions import sessions
from tests.test_v025_stream_cancel_contract import (
    GatedStream, _chunk, _usage_chunk, _usage_row, _wait_until, clean_usage, _clean_runs,
)
from tests.test_answer_replacement_http import (
    upstream, seed, frames, stop, rows, body_for, OWNER, HEADERS,
)

def path(sid,edit=False):
    version=CURRENT_CHAT_EDIT_VERSION if edit else CURRENT_CHAT_VERSION
    return f"/v1/sessions/{sid}/regeneration/{version}"

def req(client,sid,store,edit=False):
    body=dict(body_for(client,sid,store),context_policy=CURRENT_CHAT_POLICY)
    if edit: body["content"]="edited question"
    return body

@pytest.fixture
def current(client,monkeypatch,tmp_path):
    from app.agents import task_store
    assert client.post(path("unregistered")+"/stream",json={}).status_code==404
    before=list(main.app.router.routes)
    main.app.include_router(main.current_chat_stream_router())
    main.app.include_router(main.current_chat_stream_router(edit=True))
    main.app.include_router(main.answer_replacement_stream_router())
    main.app.include_router(main.user_edit_stream_router())
    monkeypatch.setattr(main,"USE_PIPELINE",True)
    monkeypatch.setattr(main,"_current_chat_stream_version",CURRENT_CHAT_VERSION)
    monkeypatch.setattr(task_store,"task_store",task_store._TaskStore())
    monkeypatch.setattr(task_store,"edit_dependency_restore_uncertain",False)
    monkeypatch.setenv("TASKS_DB_PATH",str(tmp_path/"tasks.json"))
    monkeypatch.setenv("SCHEDULED_ACTIONS_DB_PATH",str(tmp_path/"plans.json"))
    spy={"search":[],"save":[],"preference":[],"results":[]}
    def search(*args,**kwargs):
        spy["search"].append(args)
        return spy["results"]
    def preference(owner):
        spy["preference"].append(owner)
        return "SECRET SYNTHETIC PREFERENCE"
    monkeypatch.setattr(pipeline.memory_backend,"memory_manager",types.SimpleNamespace(search_memory=search))
    monkeypatch.setattr(pipeline,"read_preference",preference)
    monkeypatch.setattr(pipeline.ChatPipeline,"save_interaction",lambda self,text:spy["save"].append(text))
    ar._CHATS.clear()
    try: yield spy
    finally:
        main.app.router.routes[:]=before
        ar._CHATS.clear()

def test_current_plain_policy_no_hidden_context_tools_memory_or_double_charge(client,current,sessions,upstream,clean_usage):
    sid,calls,builds=seed(client,sessions,upstream,[_chunk("new answer"),stop(),_usage_chunk()],
                         [_chunk("edited answer"),stop(),_usage_chunk()])
    before=rows(sessions,sid)
    assert calls.calls[0]["messages"][0]["role"]=="system"
    assert "SECRET SYNTHETIC PREFERENCE" in calls.calls[0]["messages"][0]["content"]
    assert ORDINARY_REPLAY_CONTEXT in before[-1]
    assert "SECRET SYNTHETIC PREFERENCE" not in str(sessions.get(sid,OWNER))
    spy={k:list(v) for k,v in current.items()}
    body=req(client,sid,sessions)
    reply=client.get(path(sid)+"/eligibility",headers=HEADERS,params={"base_revision":body["base_revision"]})
    assert reply.status_code==200 and reply.json()["eligible"] is True
    assert reply.json()["context_policy"]==CURRENT_CHAT_POLICY
    assert current==spy and len(calls.calls)==1 and FIELD not in sessions.get(sid,OWNER)
    assert client.post(path(sid)+"/stream",headers=HEADERS,json={k:v for k,v in body.items() if k!="context_policy"}).status_code==422
    assert client.post(path(sid)+"/stream",headers=HEADERS,json={**body,"context_policy":"exact"}).status_code==422
    assert client.post(f"/v1/sessions/{sid}/regeneration/plain-text-sse-v2/stream",headers=HEADERS,json={k:v for k,v in body.items() if k!="context_policy"}).status_code==409
    terminal=frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]
    assert terminal["status"]=="completed"
    assert calls.calls[1]["messages"]==[{"role":"user","content":"question"}]
    assert not calls.calls[1].get("tools")
    assert rows(sessions,sid)[0]==before[0] and rows(sessions,sid)[-1]["content"]=="new answer"
    assert frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]["run_id"]==terminal["run_id"]
    edit=req(client,sid,sessions,True)
    assert frames(client.post(path(sid,True)+"/stream",headers=HEADERS,json=edit))[-1]["status"]=="completed"
    assert calls.calls[2]["messages"]==[{"role":"user","content":"edited question"}]
    assert not calls.calls[2].get("tools")
    assert [r["content"] for r in rows(sessions,sid)]==["edited question","edited answer"]
    assert current==spy and len(calls.calls)==3 and _usage_row(OWNER)["calls"]==3
    assert builds==[{},{ "max_retries":0},{"max_retries":0}]

@pytest.mark.parametrize("failure",["wrong-owner","stale","proof","memory","fabricated","event","task","schedule","ambiguous-task-store"])
def test_current_ineligible_no_provider_or_memory_calls(client,current,sessions,upstream,clean_usage,monkeypatch,failure):
    from app.agents import task_store
    from app.core import scheduled_actions
    if failure=="memory":
        current["results"].append(("SYNTHETIC PRIVATE MEMORY",0.1,{"memory_id":"synthetic"}))
    messages=[{"role":"assistant","content":"unpersisted fabricated history"},{"role":"user","content":"question"}] if failure=="fabricated" else None
    sid,calls,_=seed(client,sessions,upstream,messages=messages)
    body=req(client,sid,sessions)
    headers=HEADERS
    if failure=="wrong-owner": headers={"X-Fenver-Expected-Owner":"different"}
    elif failure=="stale": sessions.add_chat_user_message(sid,OWNER,"newer",source_provider_id="fake-model")
    elif failure=="proof":
        with sessions._lock: sessions._sessions[sid]["messages"][-1].pop(ORDINARY_REPLAY_CONTEXT)
        body=req(client,sid,sessions)
    elif failure=="event":
        sessions.publish_task_result(sid,OWNER,str(uuid4()),"task result")
        body["base_revision"]=client.get(f"/v1/sessions/{sid}",headers=HEADERS).headers["X-Fenver-History-Revision"]
    elif failure=="task":
        task=task_store.Task("synthetic",user_id=OWNER,provider_id="fake-model")
        task.steering_session_id=sid
        task_store.task_store[task.task_id]=task
    elif failure=="schedule":
        from datetime import timedelta
        service=scheduled_actions.service()
        service.propose(OWNER,sid,str(uuid4()),{"kind":"reminder","title":"synthetic","text":"reminder",
            "due_at":(service.clock()+timedelta(days=1)).isoformat(),"timezone":"UTC"})
    elif failure=="ambiguous-task-store": monkeypatch.setattr(task_store,"edit_dependency_restore_uncertain",True)
    spy={k:list(v) for k,v in current.items()}
    before=rows(sessions,sid)
    outcome=client.post(path(sid)+"/stream",headers=headers,json=body)
    assert outcome.status_code==409,outcome.text
    assert rows(sessions,sid)==before and len(calls.calls)==1 and current==spy
    assert FIELD not in sessions.get(sid,OWNER)

@pytest.mark.parametrize("failure",["cancel","disk"])
def test_current_edit_rollback_preserves_both_rows(client,current,sessions,upstream,clean_usage,monkeypatch,failure):
    held=GatedStream([_chunk("partial"),stop(),_usage_chunk()],free=1,gate_seconds=0.5)
    sid,calls,_=seed(client,sessions,upstream,held if failure=="cancel" else [_chunk("new"),stop(),_usage_chunk()])
    before=rows(sessions,sid)
    body=req(client,sid,sessions,True)
    if failure=="cancel":
        with ThreadPoolExecutor(1) as pool:
            pending=pool.submit(client.post,path(sid,True)+"/stream",headers=HEADERS,json=body)
            assert _wait_until(lambda:held._pulled==1)
            assert rows(sessions,sid)==before
            assert client.post(path(sid,True)+"/stream/cancel",headers=HEADERS,json=body).json()["status"]=="cancelled"
            terminal=frames(pending.result(timeout=8))[-1]
    else:
        flush=sessions._flush; writes=[]
        def fail_second():
            writes.append(1)
            if len(writes)==2: raise OSError("synthetic settlement fault")
            return flush()
        monkeypatch.setattr(sessions,"_flush",fail_second)
        terminal=frames(client.post(path(sid,True)+"/stream",headers=HEADERS,json=body))[-1]
    assert terminal["status"]!="completed"
    assert rows(sessions,sid)==before and len(calls.calls)==2

@pytest.mark.parametrize("failure",["tool","missing-stop","length","refusal"])
def test_observed_prior_nonplain_turn_is_not_eligible(client,current,sessions,upstream,clean_usage,monkeypatch,failure):
    from app.core import streaming
    from tests.test_v025_stream_cancel_contract import _tool_call_chunk
    calls_to_tool=[]
    output=[_chunk("original")]
    if failure=="tool":
        rounds=[[ _tool_call_chunk(),stop("tool_calls"),_usage_chunk() ],[_chunk("tool answer"),stop(),_usage_chunk()]]
        def fake_tool(*args,**kwargs):
            calls_to_tool.append((args,kwargs))
            return streaming.ToolOutcome(text="2",ok=True,artifacts=None,truncated=False,elapsed_ms=0)
    elif failure=="missing-stop":
        rounds=[output+[_usage_chunk()]]
    elif failure=="length":
        rounds=[output+[stop("length"),_usage_chunk()]]
    else:
        output[0].choices[0].delta.refusal="synthetic"
        rounds=[output+[stop(),_usage_chunk()]]
    calls,_=upstream(rounds)
    if failure=="tool":
        monkeypatch.setattr(streaming,"execute_tool_detailed",fake_tool)
    sid=client.post("/v1/sessions",headers=HEADERS).json()["session_id"]
    result=frames(client.post("/v1/chat/stream",headers=HEADERS,json={"session_id":sid,"messages":[{"role":"user","content":"question"}]}))
    assert result[-1]["status"]=="completed"  # ordinary engine behavior retained
    before=rows(sessions,sid)
    assert ORDINARY_REPLAY_CONTEXT not in before[-1]
    n=len(calls.calls)
    assert n==(2 if failure=="tool" else 1)
    assert len(calls_to_tool)==(1 if failure=="tool" else 0)
    assert client.post(path(sid)+"/stream",headers=HEADERS,json=req(client,sid,sessions)).status_code==409
    assert rows(sessions,sid)==before and len(calls.calls)==n
    assert len(calls_to_tool)==(1 if failure=="tool" else 0)

def test_current_cannot_dispatch_unsolicited_tool(client,current,sessions,upstream,clean_usage,monkeypatch):
    from app.core import streaming
    from tests.test_v025_stream_cancel_contract import _tool_call_chunk
    sid,calls,_=seed(client,sessions,upstream,[_chunk("partial"),_tool_call_chunk(),stop(),_usage_chunk()])
    before=rows(sessions,sid)
    tools=[]
    monkeypatch.setattr(streaming,"execute_tool_detailed",lambda *a,**k:tools.append(a))
    body=req(client,sid,sessions)
    result=frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))
    assert result[-1]["type"]=="error" and result[-1]["retryable"] is False
    assert not tools and rows(sessions,sid)==before and len(calls.calls)==2
    assert frames(client.post(path(sid)+"/stream",headers=HEADERS,json=body))[-1]["type"]=="error"
    assert len(calls.calls)==2

def test_current_actual_cross_owner_refused(client,current,sessions,upstream,clean_usage,enforced):
    owner,other=enforced("current owner positive"),enforced("current owner negative")
    uid=client.get("/v1/auth/me",headers=owner).json()["user_id"]
    other_uid=client.get("/v1/auth/me",headers=other).json()["user_id"]
    headers={**owner,"X-Fenver-Expected-Owner":uid}
    sid,calls,_=seed(client,sessions,upstream,owner=uid,headers=headers)
    body=dict(body_for(client,sid,sessions,owner=uid,headers=headers),context_policy=CURRENT_CHAT_POLICY)
    before=rows(sessions,sid,uid)
    response=client.post(path(sid)+"/stream",headers={**other,"X-Fenver-Expected-Owner":other_uid},json=body)
    assert response.status_code==404
    assert len(calls.calls)==1 and rows(sessions,sid,uid)==before

def test_current_proof_never_reinterpreted_as_exact(client,current,sessions,upstream,clean_usage,monkeypatch):
    sid,calls,_=seed(client,sessions,upstream)
    before=rows(sessions,sid)
    body=req(client,sid,sessions)
    monkeypatch.setattr(main,"USE_PIPELINE",False)
    old=f"/v1/sessions/{sid}/regeneration/plain-text-sse-v2/stream"
    assert client.post(old,headers=HEADERS,json={k:v for k,v in body.items() if k!="context_policy"}).status_code==409
    assert client.post(path(sid)+"/stream",headers=HEADERS,json=body).status_code==409
    monkeypatch.setattr(main,"USE_PIPELINE",True)
    orig=main.provider_store.get
    def changed(id):
        record=orig(id)
        return {**record,"model":"synthetic-changed"} if record and id=="fake-model" else record
    monkeypatch.setattr(main.provider_store,"get",changed)
    assert client.post(path(sid)+"/stream",headers=HEADERS,json=body).status_code==409
    assert len(calls.calls)==1 and rows(sessions,sid)==before
