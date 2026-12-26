"""Exercise the real Web stream settlement JS without network/production state."""
import json
import shutil
import subprocess
from pathlib import Path
import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run_node(tmp_path, script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node missing")
    p = tmp_path / "fixture.js"
    p.write_text(script, encoding="utf-8")
    result = subprocess.run([node, str(p)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_real_run_stream_does_not_put_after_server_admission(tmp_path, client, enforced, monkeypatch):
    from app import main
    from app.session.session_store import SessionStore
    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    owner = enforced("Web对账属主")
    other = enforced("Web对账旁人")
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    identity = store._sessions[sid]["owner"]
    user_ref = store.add_chat_user_message(sid, identity, "question", source_provider_id="model")
    assert store.publish_task_result(sid, identity, "job", "done task")[0] == "published"
    assert store.add_chat_user_message(sid, identity, "Android concurrently sent", source_provider_id="model")
    assert store.publish_automation_notice(sid, identity, "schedule", "event", "notice")[0] == "published"
    assert store.add_chat_assistant_message(sid, identity, "answer", "answer-id", ["memory-id"], user_message_ref=user_ref)
    canonical = client.get(f"/v1/sessions/{sid}", headers=owner)
    assert canonical.status_code == 200
    assert client.get(f"/v1/sessions/{sid}", headers=other).status_code == 404
    rows = canonical.json()["messages"]
    payload = {"sid": sid, "userRef": user_ref, "answerRef": rows[-1]["message_ref"], "rows": rows}
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    stream = app[app.index("async function runStream(holder)"):app.index("/* 停止是一个")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
const fixture = """ + json.dumps(payload, ensure_ascii=False) + """;
const pref={sessionId:fixture.sid,userId:'owner'};
let localUser, holder, remote, calls, statuses;
const state={messages:[],lastUsageBySession:{},providers:[],streaming:false};
const element={classList:{add(){},remove(){}},querySelector(){return null},lastElementChild:null};
const $=()=>({ ...element, querySelector:()=>element, focus(){} });
const setStatus=(s,err)=>statuses.push([s,err]);
const API={getSession:async sid=>{calls.push(['get',sid]);return {messages:remote}},
  streamChat:async(opts,chunk)=>{
    opts.onEvent({type:'start',message_id:'answer-id',user_message_ref:fixture.userRef});
    chunk('answer');
    return {message_id:'answer-id',status:'completed',full_text:'answer'};
  }};
const closeMessageMenu=()=>{}, traceTickStart=()=>{},traceTickStop=()=>{},stashKeyboardAfterSend=()=>{};
const closePendingTrace=()=>{},paintTrace=()=>{},renderMessages=()=>{},loadSessions=async()=>{};
const budgetProviderId=()=>'p', currentProvider=()=>({id:'p'}),clientContextK=()=>({known:1});
const outbound=()=>[],thinkingLevelForSend=()=>'',accumulateTrace=()=>false,updateSendEnabled=()=>{};
const renderContextRing=()=>{},isTouchPrimary=()=>true,needsAuth=()=>false;
const replaceMessages=async list=>{calls.push(['put',list]);return true};
const hydrateImageUrls=async()=>{};
""" + helpers + stream + """
(async()=>{
  calls=[];statuses=[];
  localUser={role:'user',content:'question'};holder={role:'assistant',content:'',trace:[]};
  state.messages=[localUser,holder];
  remote=fixture.rows;
  await runStream(holder);
  assert.equal(calls.filter(c=>c[0]==='put').length,0,'post-stream whole history write erases other client');
  assert.deepEqual(state.messages.map(x=>x.content),remote.map(x=>x.content));
  assert.equal(state.messages[1].task_result_id,'job');
  assert.equal(state.messages[3].automation_event_id,'event');
  assert.equal(state.messages[4].message_ref,fixture.answerRef);
  assert.deepEqual(state.messages[4].memory_ids,['memory-id']);
  assert.equal(state.messages[4].created_at,remote[4].created_at);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_scoped_ordinary_stream_never_replays_ambiguous_first_post(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    stream = api[api.index("  async function runResilientStream("):api.index("  /* 图片预览")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
const NetMinder={note(){},ok(){}},authHeaders=()=>({}),csrfHeaders=()=>({});
const noteSessionExpiry=()=>{},sessionTick=()=>{},SESSION={streams:0};
const defaultSleep=async()=>{},STREAM_RESUME_MAX_ATTEMPTS=3,STREAM_RESUME_STATUS='resume';
let calls=0;
global.fetch=async()=>{calls++;throw Error('response lost after possibly accepted send')};
""" + stream + """
(async()=>{
 await assert.rejects(streamChat({sessionId:'s',scopeCurrent:()=>true,messages:[{role:'user',content:'q'}]},()=>{}),e=>e.needHistory);
 assert.equal(calls,1);
})().catch(e=>{console.error(e);process.exit(1)});
""")

def test_settlement_cancel_unknown_mismatch_legacy_and_scope_changes(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    settle = app[app.index("async function persistCurrent("):app.index("/* 停止是一个")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'owner'};
let state={messages:[],streaming:true}, remote, calls=0, statuses=[];
const API={getSession:async()=>{calls++;return {messages:remote}}};
const setStatus=(...a)=>statuses.push(a);
const hydrateImageUrls=async()=>{};
""" + helpers + settle + r"""
const no={failed:false,aborted:false,resumed:false,receiptConflict:false};
const receipt={messageId:'id',userRef:'ur'};
const user={role:'user',content:'Q',message_ref:'ur'};
const answer={role:'assistant',content:'partial',message_id:'id',message_ref:'ar'};
const notice={role:'assistant',content:'notice',message_id:'nr',message_ref:'nr',automation_id:'auto',automation_event_id:'event'};
function local(text='partial') {
  const u={role:'user',content:'Q'}, a={role:'assistant',content:text,message_id:'id'};
  state.messages=[u,a];
  return {u,a,scope:messageScope(),snapshot:state.messages};
}
const settleFor=(l,r,t,o=no)=>persistCurrent(l.scope,l.snapshot,l.a,l.u,r,t,o);
(async()=>{
 let l=local('partial\n\n_（已停止生成）_');
 remote=[user,notice,answer];
 assert.equal(await settleFor(l,receipt,{status:'cancelled',message_id:'id',full_text:'partial'},{...no,aborted:true}),true);
 assert.deepEqual(state.messages.map(m=>m.content),['Q','notice','partial']);
 l=local('已停止');remote=[user,notice];
 assert.equal(await settleFor(l,receipt,{status:'cancelled',message_id:'id',full_text:''},{...no,aborted:true}),true);
 assert.deepEqual(state.messages.map(m=>m.content),['Q','notice']);
 l=local('maybe');remote=[user,notice];
 assert.equal(await settleFor(l,receipt,null,{...no,resumed:true}),false);
 assert.equal(state.messages,l.snapshot);assert.equal(l.u.ref_unverified,true);
 l=local('maybe');remote=[user,{...notice,message_id:'id'}];
 assert.equal(await settleFor(l,receipt,{status:'completed',message_id:'id'}),false);
 assert.equal(l.a.message_ref,null);
 l=local('maybe');remote=[{...user,content:'different'},answer];
 assert.equal(await settleFor(l,receipt,{status:'completed',message_id:'id'}),false);
 l=local();remote=[user,answer];
 assert.equal(await settleFor(l,null,{status:'completed',message_id:'id'}),true);
 assert.equal(l.a.message_ref,'ar');
 l=local();remote=[user,answer,notice];
 assert.equal(await settleFor(l,null,{status:'completed',message_id:'id'}),false);
 l=local();remote=[user,answer];
 let release;
 API.getSession=()=>new Promise(r=>release=r);
 const timed=settleFor(l,receipt,{status:'completed',message_id:'id'});
 messageViewEpoch++;state.messages=[{role:'user',content:'other account'}];release({messages:remote});
 assert.equal(await timed,false);
 assert.equal(state.messages[0].content,'other account');
 assert.equal(l.u.ref_unverified,undefined);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_web_attachment_only_sends_actual_last_user_and_keeps_receipt(tmp_path, client, monkeypatch):
    """The real producer receives an empty user DTO + files, not prior assistant."""
    from app import main
    from app.session.session_store import SessionStore
    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    sid = client.post("/v1/sessions").json()["session_id"]
    owner = store._sessions[sid]["owner"]
    assert store.add_message(sid, owner, "assistant", "previous", "previous-id")
    upload = client.post("/v1/uploads", files={"file": ("fixture.txt", b"synthetic text", "text/plain")})
    assert upload.status_code == 200
    att = upload.json()
    response = client.post("/v1/chat/stream", json={"provider": "fake-model", "session_id": sid,
            "attachments": [att["id"]],
            "messages": [{"role": "assistant", "content": "previous"}, {"role": "user", "content": ""}]})
    assert response.status_code == 200
    frames = [json.loads(line[5:].strip()) for line in response.text.splitlines() if line.startswith("data:")]
    start, done = frames[0], frames[-1]
    assert start["type"] == "start" and done["type"] == "done"
    rows = client.get(f"/v1/sessions/{sid}").json()["messages"]
    assert rows[-2]["role"] == "user" and rows[-2]["content"] == "[附件] fixture.txt"
    assert rows[-2]["message_ref"] == start["user_message_ref"]
    fixture = dict(sid=sid, attachment=att, start=start, done=done, rows=rows)

    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    stream = app[app.index("async function runStream(holder)"):app.index("/* 停止是一个")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
const f=""" + json.dumps(fixture, ensure_ascii=False) + """;
const pref={sessionId:f.sid,userId:'owner'};
const user={role:'user',content:'',attachments:[f.attachment]};
const holder={role:'assistant',content:'',trace:[]};
const state={messages:[{role:'assistant',content:'previous',message_ref:f.rows[0].message_ref,message_id:'previous-id'},user,holder],
 lastUsageBySession:{},providers:[],streaming:false};
const element={classList:{add(){},remove(){}},querySelector(){return null},lastElementChild:null};
const $=()=>({ ...element, querySelector:()=>element, focus(){} });
let observed,writeCount=0;
const API={
  getSession:async()=>({messages:f.rows}),
  streamChat:async(opts,chunk)=>{observed=opts;opts.onEvent(f.start);chunk(f.done.full_text);return f.done}
};
const closeMessageMenu=()=>{},traceTickStart=()=>{},traceTickStop=()=>{},stashKeyboardAfterSend=()=>{};
const closePendingTrace=()=>{},paintTrace=()=>{},renderMessages=()=>{},loadSessions=async()=>{};
const budgetProviderId=()=>'p',currentProvider=()=>({id:'p'}),clientContextK=()=>({known:1});
const outbound=()=>[{role:'assistant',content:'previous'}];
const thinkingLevelForSend=()=>'',accumulateTrace=()=>false,updateSendEnabled=()=>{};
const renderContextRing=()=>{},isTouchPrimary=()=>true,needsAuth=()=>false,setStatus=()=>{};
const replaceMessages=async()=>{writeCount++};const hydrateImageUrls=async()=>{};
""" + helpers + stream + """
(async()=>{
 await runStream(holder);
 assert.deepEqual(observed.messages,[{role:'assistant',content:'previous'},{role:'user',content:''}]);
 assert.deepEqual(observed.attachments,[f.attachment.id]);
 assert.equal(writeCount,0);
 assert.equal(state.messages[1].content,'[附件] fixture.txt');
 assert.equal(state.messages[1].attachments[0].id,f.attachment.id);
})().catch(e=>{console.error(e);process.exit(1)});
""")
