"""Web receipt handling against real scoped feedback responses, no live provider."""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run_node(tmp_path, script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node missing")
    p = tmp_path / "feedback.js"
    p.write_text(script, encoding="utf-8")
    result = subprocess.run([node, str(p)], capture_output=True, text=True, timeout=12)
    assert result.returncode == 0, result.stdout + result.stderr


def test_scoped_model_feedback_replay_receipt_does_not_fake_undo(tmp_path, client, enforced, monkeypatch):
    from app import main, feedback_storage as fs
    from app.session.session_store import SessionStore
    from app.memory import memory_router

    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    monkeypatch.setattr(fs, "FEEDBACK_FILE", str(tmp_path / "feedback.json"))
    monkeypatch.setattr(main, "HAS_BG_TASKS", False)
    calls = []
    def adjust(ids, owner, delta):
        calls.append((ids, owner, delta))
        return {"updated": ids}
    monkeypatch.setattr(memory_router, "memory_manager", SimpleNamespace(adjust_weights=adjust))
    owner, other = enforced("网页模型反馈属主"), enforced("网页模型反馈旁人")
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    identity = store._sessions[sid]["owner"]
    assert store.add_message(sid, identity, "assistant", "actual reply", "model-id", ["mem"])
    row = client.get(f"/v1/sessions/{sid}", headers=owner).json()["messages"][0]
    body = {"session_id": sid, "message_ref": row["message_ref"], "message_id": row["message_id"], "rating": 1}
    first = client.post("/v1/feedback/scoped", headers=owner, json=body)
    second = client.post("/v1/feedback/scoped", headers=owner, json=body)
    assert first.status_code == second.status_code == 200
    assert first.json()["replayed"] is False and second.json()["replayed"] is True
    assert client.post("/v1/feedback/scoped", headers=other, json=body).status_code == 404
    assert calls == [(["mem"], identity, 0.1)]
    fixture = {"body": body, "row": row, "receipt": second.json(), "owner": identity}

    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    feedback = app[app.index("async function sendFeedback("):app.index("/* ---------------- 搜索源")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
const f=""" + json.dumps(fixture, ensure_ascii=False) + """;
const pref={sessionId:f.body.session_id,userId:f.owner};
const state={messages:[{...f.row}],streaming:false};
const statuses=[],calls=[];
let renders=0,impl=async()=>{throw Error('response lost after commit')};
const API={feedback:async()=>calls.push('legacy'),
  feedbackScoped:async(sid,ref,id,rating)=>{calls.push([sid,ref,id,rating]);return impl()}};
const renderMessages=()=>{renders++};const setStatus=(s,e)=>statuses.push([s,e]);
""" + helpers + feedback + """
(async()=>{
 const row=state.messages[0];
 await sendFeedback(0,1);
 assert.equal(row.feedback,undefined);
 assert.deepEqual(calls,[[f.body.session_id,f.body.message_ref,f.body.message_id,1]]);
 impl=async()=>f.receipt;
 await sendFeedback(0,1);
 assert.equal(row.feedback,1);assert.equal(renders,1);
 await sendFeedback(0,1);
 assert.equal(row.feedback,1);assert.equal(calls.length,2,'same rating is not a fake undo');
 // A different rating requires the exact returned rating and reference.
 impl=async()=>({...f.receipt,rating:-1,message_ref:'wrong'});
 await sendFeedback(0,-1);assert.equal(row.feedback,1);
 assert.equal(renders,1);
 impl=async()=>{throw Object.assign(Error('missing legacy endpoint'),{status:404})};
 await sendFeedback(0,-1);assert.equal(calls.length,4);assert.ok(!calls.includes('legacy'));
 // Missing ref or server event is ineligible, no network.
 state.messages=[{...f.row,message_ref:null},{...f.row,task_result_id:'task'}];
 await sendFeedback(0,1);await sendFeedback(1,1);assert.equal(calls.length,4);
 state.messages=[{...f.row}];let old=state.messages[0],release;
 impl=()=>new Promise(resolve=>release=resolve);
 const waiting=sendFeedback(0,1);await sendFeedback(0,-1);assert.equal(calls.length,5);
 messageViewEpoch++;pref.userId='other';state.messages=[{...f.row,content:'another account'}];
 release(f.receipt);await waiting;
 assert.equal(old.feedback,undefined);assert.equal(state.messages[0].feedback,undefined);
 assert.equal(renders,1);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_scoped_feedback_transport_does_not_reauth_or_follow_redirect(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    request = api[api.index("  async function request("):api.index("  /* 断线不重跑整轮")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
let calls=[];const statusList=[401,428,404,200];
const NetMinder={note(){},ok(){}},authHeaders=()=>({}),csrfHeaders=()=>({});
const parseError=async r=>Object.assign(Error('failed'),{status:r.status});
const sessionTick=()=>{},noteSessionExpiry=()=>{},HEAL_EXEMPT_PATHS=new Set();
const reauthOnce=()=>{throw Error('must not reauth')},askAdminReauth=()=>{throw Error('must not reauth')};
const fetch=async(path,options)=>{
 calls.push([path,options]);const status=statusList.shift();
 return {ok:status===200,status,json:async()=>({status:'success'})};
};
""" + request + """
(async()=>{
 const p='/v1/feedback/scoped',body={session_id:'sid',message_ref:'ref',message_id:'id',rating:1};
 for(const code of [401,428,404]) await assert.rejects(request(p,{method:'POST',body}),e=>e.status===code);
 assert.equal(calls.length,3);
 assert.equal(await request(p,{method:'POST',body}).then(r=>r.status),'success');
 assert.equal(calls.length,4);
 assert.ok(calls.every(c=>c[0]===p&&c[1].redirect==='error'&&JSON.stringify(JSON.parse(c[1].body))===JSON.stringify(body)));
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_scoped_adapter_serializes_exact_session_and_receipts(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    adapter = api[api.index("    feedbackScoped:"):api.index("    /* 意见反馈")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');let got;
const request=(p,o)=>{got=[p,o];return 'receipt'};
const API={""" + adapter + """};
assert.equal(API.feedbackScoped('sid','ref','id',-1),'receipt');
assert.deepEqual(got,['/v1/feedback/scoped',{method:'POST',body:{
  session_id:'sid',message_ref:'ref',message_id:'id',rating:-1}}]);
""")
