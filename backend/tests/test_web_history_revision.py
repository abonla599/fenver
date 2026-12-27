"""Use the shipped Web request and history mutation control flow, without live services."""
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run(tmp_path, source):
    node = shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    script = tmp_path / "history-revision.js"
    script.write_text(source, encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr + result.stdout


def test_transport_revision_header_only_and_no_history_write_replay(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    request = api[api.index("  async function request("):api.index("  /* 断线不重跑整轮")]
    run(tmp_path, """
const assert=require('node:assert/strict');
const NetMinder={note(){},ok(){}}, authHeaders=()=>({}), csrfHeaders=()=>({});
const noteSessionExpiry=()=>{},sessionTick=()=>{};
const parseError=async r=>Object.assign(Error('failed'),{status:r.status});
const calls=[];
let code=200, header='a'.repeat(64);
global.fetch=async(path,options)=>{
 calls.push([path,options]);
 return {ok:code===200,status:code,headers:new Headers(header?{'X-Fenver-History-Revision':header}:{}),
 json:async()=>({messages:[],historyRevision:'b'.repeat(64)})};
};
""" + request + """
(async()=>{
 const path='/v1/sessions/s';
 assert.equal((await request(path)).historyRevision,'a'.repeat(64));
 assert.equal(calls[0][1].cache,'no-store');
 header=null;assert.equal((await request(path)).historyRevision,null);
 header='junk';assert.equal((await request(path)).historyRevision,null);
 for(const status of [401,428,409]) {
  code=status;
  await assert.rejects(request(path+'/messages',{method:'PUT',body:{messages:[],base_revision:'a'.repeat(64)}}),e=>e.status===status);
  assert.equal(calls.at(-1)[1].redirect,'error');
 }
 assert.equal(calls.length,6);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_conflict_does_not_retry_change_view_or_consume_pending_text(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("let messageViewEpoch ="):app.index("function messageMeta(")]
    put = app[app.index("async function replaceMessages("):app.index("/* ---------------- 发送与流式")]
    run(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'a'};
const row={role:'user',content:'original',message_ref:'ref'};
const state={messages:[row],pending:[{name:'draft.png'}],streaming:false};
let calls=[],statuses=[],release;
const setStatus=(...a)=>statuses.push(a),needsAuth=()=>false;
const API={replaceMessages:async(...args)=>{calls.push(args);await new Promise((_,r)=>release=r);}};
""" + helpers + put + """
(async()=>{
 const scope=messageScope(),snapshot=state.messages;
 const proposed=[editedUserMessage(row,'new edit')];
 assert.equal(await replaceMessages(proposed),false,'no legacy unguarded mutation');
 rememberHistoryRevision(scope,snapshot,{messages:snapshot,historyRevision:'a'.repeat(64)});
 const pending=replaceMessages(proposed);
 assert.equal(calls[0][2],'a'.repeat(64));
 assert.equal(await replaceMessages(proposed),false,'duplicate click must not send');
 release(Object.assign(Error('stale'),{status:409}));
 assert.equal(await pending,false);
 assert.equal(state.messages,snapshot);assert.equal(row.content,'original');
 assert.equal(proposed[0].content,'new edit');assert.equal(state.pending[0].name,'draft.png');
 assert.equal(await replaceMessages(proposed),false);
 assert.equal(calls.length,1);
 assert.match(statuses.at(-2)[0],/修改未保存/);
 // A stale GET from another view cannot authorize a new session.
 pref.sessionId='other';state.messages=[{role:'user',content:'other'}];
 rememberHistoryRevision(scope,state.messages,{messages:[],historyRevision:'b'.repeat(64)});
 assert.equal(await replaceMessages([]),false);assert.equal(calls.length,1);
 // A locally changed projection cannot reuse the old receipt.
 rememberHistoryRevision(messageScope(),state.messages,{messages:state.messages,historyRevision:'c'.repeat(64)});
 state.messages.push({role:'assistant',content:'unconfirmed'});
 assert.equal(await replaceMessages([]),false);assert.equal(calls.length,1);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_real_edit_action_keeps_inline_text_after_conflict(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("let messageViewEpoch ="):app.index("function messageMeta(")]
    tools = app[app.index("async function onTool("):app.index("async function streamInto(")]
    put = app[app.index("async function replaceMessages("):app.index("/* ---------------- 发送与流式")]
    run(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'a'};
const row={role:'user',content:'original',message_ref:'ref'};
const state={messages:[row],pending:[{name:'draft.png'}],streaming:false};
let calls=0,rendered=0,streamed=0,box,statuses=[];
const body={innerHTML:'original',appendChild(el){box=el}};
const node={querySelector(){return body}};
const $=()=>({querySelector(){return node}});
const document={createElement(){return {value:'',focus(){}}}};
const btn={textContent:'编辑',isConnected:true};
const setStatus=(...a)=>statuses.push(a),needsAuth=()=>false;
const renderMessages=()=>rendered++,streamInto=async()=>streamed++;
const API={replaceMessages:async()=>{calls++;throw Object.assign(Error('stale'),{status:409});}};
""" + helpers + tools + put + """
(async()=>{
 rememberHistoryRevision(messageScope(),state.messages,{messages:state.messages,historyRevision:'a'.repeat(64)});
 await editMessage(0,btn);
 box.value='edited but not saved';
 await btn.onclick();
 assert.equal(calls,1);
 assert.equal(box.value,'edited but not saved');
 assert.equal(row.content,'original');assert.equal(state.pending.length,1);
 assert.equal(rendered,0);assert.equal(streamed,0);
 assert.match(statuses.at(-1)[0],/修改未保存/);
 await btn.onclick();
 assert.equal(calls,1);assert.equal(box.value,'edited but not saved');
})().catch(e=>{console.error(e);process.exit(1)});
""")
