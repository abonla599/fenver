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


def test_web_put_requires_exact_server_ack_before_publishing_edit(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    request = api[api.index("  async function request("):api.index("  /* 断线不重跑整轮")]
    replace = api[api.index("    replaceMessages:"):api.index("    chat: (payload)")]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("let messageViewEpoch ="):app.index("function messageMeta(")]
    tools = app[app.index("async function onTool("):app.index("async function streamInto(")]
    put = app[app.index("async function replaceMessages("):app.index("/* ---------------- 发送与流式")]
    run(tmp_path, """
const assert=require('node:assert/strict');
const NetMinder={ok(){}}, authHeaders=()=>({}), csrfHeaders=()=>({});
const noteSessionExpiry=()=>{},sessionTick=()=>{};
const parseError=async r=>Object.assign(Error('failed'),{status:r.status});
const pref={sessionId:'s',userId:'a'}, row={role:'user',content:'original',message_ref:'ref'};
const state={messages:[row],pending:[{name:'draft.png'}],streaming:false};
let box, calls=0, renders=0, statuses=[];
const body={appendChild(el){box=el}}, node={querySelector(){return body}};
const $=()=>({querySelector(){return node},classList:{add(){}}});
const document={createElement(){return {focus(){}}}};
const setStatus=(msg)=>statuses.push(msg),needsAuth=()=>false;
const renderMessages=()=>renders++,refreshMessageMeta=async()=>{};
""" + request + "const API={" + replace + "};" + helpers + tools + put + """
(async()=>{
 const ok={status:'updated',count:1}, revision='a'.repeat(64);
 for(const [status,ack] of [[204,null],[202,ok],[200,{}],[200,{...ok,count:0}],
     [200,{...ok,count:'1'}],[200,{...ok,status:'pending'}],[409,ok],[200,ok]]) {
  const before=calls, btn={isConnected:true};
  global.fetch=async(path,opts)=>{
   calls++;
   assert.equal(path,'/v1/sessions/s/messages');
   assert.equal(opts.method,'PUT');
   assert.equal(JSON.parse(opts.body).base_revision,revision);
   return {ok:status<300,status,json:async()=>ack};
  };
  rememberHistoryRevision(messageScope(),state.messages,{messages:[row],historyRevision:revision});
  await editMessage(0,btn);
  box.value='draft';
  await btn.onclick();
  assert.equal(calls,before+1);
  if(status===200 && ack===ok) {
   assert.equal(state.messages[0].content,'draft');
   assert.equal(renders,1);
   assert.match(statuses.at(-1),/已保存修改/);
   continue;
  }
  assert.equal(state.messages[0],row,'unconfirmed edit must not replace original');
  assert.equal(renders,0);
  assert.match(statuses.at(-1),status===409?/修改未保存/:/修改结果未确认/);
  assert.match(statuses.at(-1),/重新打开会话/);
  await btn.onclick();
  assert.equal(calls,before+1);
  assert.equal(box.value,'draft');
  assert.equal(state.pending[0].name,'draft.png');
 }
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_web_protected_history_missing_revision_warns_on_open(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    request = api[api.index("  async function request("):api.index("  /* 断线不重跑整轮")]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    warning = app[app.index("let historyWriteReceipt = null;"):app.index("const answeredEditDrafts")]
    reset = app[app.index("function resetMessageScope("):app.index("function messageScope(")]
    boot = app[app.index("async function restore()"):app.index("/* HTML 允许缓存")]
    switch = app[app.index("async function switchSession("):app.index("async function newChat(")]
    run(tmp_path, """
const assert=require('node:assert/strict');
const noop=()=>{}, NetMinder={ok:noop}, authHeaders=()=>({}), csrfHeaders=()=>({});
const noteSessionExpiry=noop,sessionTick=noop;
const pref={userId:'a'},state={me:{user_id:'a'}}, hint={}, $=()=>hint;
let messageViewEpoch=0;
const closeMessageMenu=noop,clearReplyDraft=noop,location={origin:'test'};
const loadModels=noop,loadSessions=noop,needsAuth=()=>false;
const stashComposerDraft=noop,retireComposerRoute=noop,
 restoreComposerText=noop,renderMessages=noop,renderSessions=noop,renderQueueStrip=noop,
 updateSendEnabled=noop,hydrateImageUrls=noop,markComposerReady=noop,syncPersonaChip=noop;
const composerScope=()=>({owner:'a',sid:'s',epoch:messageViewEpoch,origin:'test',authGen:0}),sameComposerRoute=()=>true;
let statuses=[],revision;
const setStatus=msg=>{hint.textContent=msg;statuses.push(msg)},rememberHistoryRevision=(_,rows,full)=>revision=full.historyRevision;
const API={getSession:(sid,expectedOwner)=>request('/v1/sessions/'+sid,{expectedOwner})};
""" + request + warning + reset + boot + switch + """
(async()=>{
 const valid='a'.repeat(64);
 for(const [policy,token,warn] of [[true,null,true],[true,'invalid',true],[true,valid,false],[false,null,false]]) {
  statuses=[];
  const headers=new Headers();
  if(policy) headers.set('X-Fenver-History-Write-Policy','revision-required');
  if(token) headers.set('X-Fenver-History-Revision',token);
  global.fetch=async()=>({ok:true,status:200,headers,json:async()=>({
   session_id:'s',messages:[],historyRevision:valid,historyRevisionRequired:!policy})});
  await switchSession('s');
  assert.equal(revision,token===valid?valid:null);
  assert.equal(statuses.filter(Boolean).length,warn?1:0);
  if(warn) assert.match(hint.textContent,/编辑.*删除.*重新打开会话/);
  else assert.ok(!hint.textContent);
  hint.textContent='';
  await loadServerData();
  if(warn) assert.match(hint.textContent,/编辑.*删除.*重新打开会话/);
  else assert.ok(!hint.textContent);
 }
 hint.textContent='other error';resetMessageScope();assert.equal(hint.textContent,'other error');
})().catch(e=>{console.error(e);process.exit(1)});
""")
