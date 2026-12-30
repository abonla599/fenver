"""Web message gestures/metadata: actual JS state transitions with an isolated Node fixture."""
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def _run(tmp_path, code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    path = tmp_path / "fixture.js"
    path.write_text(code, encoding="utf-8")
    result = subprocess.run([node, str(path)], timeout=10, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_message_metadata_requires_exact_canonical_history_and_scope(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    functions = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'a'};
const m={role:'user',content:'嘿嘿😁'};
const state={messages:[m],streaming:false};
let remote=[{role:'user',content:'嘿嘿😁',message_ref:'opaque',reaction:'❤️'}];
const API={getSession:async()=>({messages:remote})};
""" + functions + """
(async()=>{
 let scope=messageScope();
 await refreshMessageMeta(scope,state.messages);
 assert.equal(m.message_ref,'opaque');
 assert.equal(m.reaction,'❤️');
 remote=[{role:'user',content:'other',message_ref:'wrong'}];
 await refreshMessageMeta(scope,state.messages);
 assert.equal(m.message_ref,null);
 remote=[{role:'user',content:m.content,message_ref:'old'}];
 let release;
 API.getSession=()=>new Promise(r=>release=r);
 const waiting=refreshMessageMeta(scope,state.messages);
 messageViewEpoch++;
 release({messages:remote});
 await waiting;
 assert.equal(m.message_ref,null);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_reaction_transport_refuses_auth_replay_and_redirect(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    request = api[api.index("  async function request("):api.index("  /* 断线不重跑整轮")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
let calls=[];
const statusList=[401,428,200];
const NetMinder={note(){},ok(){}};
const authHeaders=()=>({}),csrfHeaders=()=>({});
const parseError=async r=>Object.assign(Error('failed'),{status:r.status});
const sessionTick=()=>{},noteSessionExpiry=()=>{};
const fetch=async(path,options)=>{
 calls.push([path,options]); const status=statusList.shift();
 return {ok:status===200,status,json:async()=>({message_ref:'r',reaction:null})};
};
""" + request + """
(async()=>{
 const path='/v1/sessions/s/messages/r/reaction';
 await assert.rejects(request(path,{method:'PUT',body:{emoji:'❤️'}}), e=>e.status===401);
 await assert.rejects(request(path,{method:'PUT',body:{emoji:'❤️'}}), e=>e.status===428);
 assert.equal(calls.length,2); // no reauth or replay
 assert.equal(calls[0][1].redirect,'error');
 const result=await request(path,{method:'PUT',body:{emoji:null}});
 assert.equal(result.reaction,null);
 assert.deepEqual(JSON.parse(calls[2][1].body),{emoji:null});
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_assistant_edit_delete_guard_and_quote_contract():
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    assert '''tools.querySelector('[data-act="edit"]').remove()''' in app
    assert '''tools.querySelector('[data-act="del"]').remove()''' in app
    assert '''(act === "edit" || act === "del") && m.role !== "user"''' in app
    assert '''replyTo: lastUser.reply_to?.message_ref''' in app
    assert '''body.reply_to = opts.replyTo''' in api
    assert '''"❤️","👍","👎","‼️","😂","✅"''' in app


def test_quoted_stream_reconnect_is_cursor_only_and_owner_scoped(tmp_path):
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    stream = api[api.index("  async function runResilientStream("):api.index("  /* 图片预览")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
const bytes = s=>new TextEncoder().encode(s);
const frame=(id,evt)=>(id ? 'id: '+id+'\\n' : '')+'data: '+JSON.stringify(evt)+'\\n\\n';
const response=s=>new Response(bytes(s));
const start=frame('run:1',{type:'start',run_id:'run'});
const done=frame('run:2',{type:'done',status:'completed'});
const noCursor=frame(null,{type:'start',run_id:'run'});
const NetMinder={note(){},ok(){}}, authHeaders=()=>({}), csrfHeaders=()=>({});
const noteSessionExpiry=()=>{}, sessionTick=()=>{}, SESSION={streams:0};
const defaultSleep=async()=>{}, STREAM_RESUME_MAX_ATTEMPTS=3, STREAM_RESUME_STATUS='resume';
""" + stream + """
(async()=>{
 const calls=[];
 const good={scopedQuote:true,scopeCurrent:()=>true,sleep:async()=>{},maxAttempts:3};
 await assert.rejects(runResilientStream({...good,open:async cursor=>{
   calls.push(cursor); throw Error('unknown send outcome');
 }}), e=>e.needHistory&&e.retryable===false);
 assert.deepEqual(calls.splice(0),[null]);
 await assert.rejects(runResilientStream({...good,open:async cursor=>{
   calls.push(cursor); return response(noCursor);
 }}), e=>e.needHistory);
 assert.deepEqual(calls.splice(0),[null]);
 let current=true;
 await assert.rejects(runResilientStream({...good,scopeCurrent:()=>current,
   sleep:async()=>{current=false;},open:async cursor=>{
   calls.push(cursor); return response(start);
 }}), e=>e.needHistory);
 assert.deepEqual(calls.splice(0),[null]);
 const ok=await runResilientStream({...good,open:async cursor=>{
   calls.push(cursor);return response(cursor?done:start);
 }});
 assert.equal(ok.done.status,'completed');
 assert.deepEqual(calls.splice(0),[null,'run:1']);
 // Ordinary chat retains its existing initial retry behaviour.
 await runResilientStream({sleep:async()=>{},open:async cursor=>{
   calls.push(cursor);if(calls.length===1)throw Error('disconnected');return response(done);
 }});
 assert.deepEqual(calls.splice(0),[null,null]);
 // Actual streamChat adapter uses redirect:error and preserves cursor header.
 const transport=[];
 global.fetch=async (path,opts)=>{
   transport.push([path,opts]);return response(transport.length===1?start:done);
 };
 await streamChat({replyTo:'ref',scopeCurrent:()=>true,sessionId:'s',messages:[{role:'user',content:'text'}]},()=>{});
 assert.equal(transport.length,2);
 assert.equal(transport[0][1].redirect,'error');
 assert.equal(transport[1][1].redirect,'error');
 assert.equal(transport[1][1].headers['Last-Event-ID'],'run:1');
 assert.equal(JSON.parse(transport[0][1].body).reply_to,'ref');
 assert.equal(SESSION.streams,0);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_duplicate_message_refs_are_not_reassigned_on_refresh(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    functions = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'a'};
const state={messages:[{role:'user',content:'same',message_ref:'a'},
                       {role:'user',content:'same',message_ref:'b'}]};
const API={getSession:async()=>({messages:[
 {role:'user',content:'same',message_ref:'b',reaction:'❤️'},
 {role:'user',content:'same',message_ref:'a',reaction:'✅'}
]})};
""" + functions + """
(async()=>{
 await refreshMessageMeta(messageScope(),state.messages);
 assert.deepEqual(state.messages.map(m=>m.message_ref),[null,null]);
 assert.equal(hasUnsafeHistory(),true);
 await refreshMessageMeta(messageScope(),state.messages);
 assert.deepEqual(state.messages.map(m=>m.message_ref),[null,null]);
 assert.equal(hasUnsafeHistory(),true);
 // A transient read failure on legacy history must not introduce a permanent guard.
 state.messages=[{role:'user',content:'legacy'}];
 API.getSession=async()=>{throw Error('offline')};
 await refreshMessageMeta(messageScope(),state.messages);
 assert.equal(hasUnsafeHistory(),false);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_quoted_preview_remains_unconfirmed_until_owned_get_matches_ref(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    functions = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'a'};
const m={role:'user',content:'reply',reply_to:{message_ref:'target',role:'assistant',excerpt:'preview'},reply_pending:true};
const state={messages:[m]};
const remote={role:'user',content:'reply',message_ref:'record'};
const API={getSession:async()=>({messages:[remote]})};
""" + functions + """
(async()=>{
 await refreshMessageMeta(messageScope(),state.messages);
 assert.equal(m.reply_pending,true);
 assert.equal(m.reply_to.excerpt,'preview');
 remote.reply_to={message_ref:'target',role:'assistant',excerpt:'server authoritative'};
 await refreshMessageMeta(messageScope(),state.messages);
 assert.equal(m.reply_pending,false);
 assert.equal(m.reply_to.excerpt,'server authoritative');
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_full_history_put_preserves_distinct_refs_without_sending_metadata(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("let messageViewEpoch ="):app.index("function messageMeta(")]
    put = app[app.index("async function replaceMessages("):app.index("/* ---------------- 发送与流式")]
    send = app[app.index("async function send(text)"):app.index("/* 触屏那一侧")]
    tools = app[app.index("async function onTool("):app.index("async function streamInto(")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'owner'};
const first={role:'user',content:'same',message_ref:'a',reaction:'❤️'};
const second={role:'user',content:'same',message_ref:'b',reply_to:{message_ref:'a',excerpt:'old'}};
const old={role:'assistant',content:'legacy',message_id:'id'};
const state={messages:[first,second,old],pending:[],streaming:false};
const calls=[],statuses=[];
const setStatus=(text,error)=>statuses.push([text,error]);
const API={replaceMessages:async(sid,payload,baseRevision)=>calls.push({sid,payload,baseRevision})};
const needsAuth=()=>false;
""" + helpers + put + send + tools + """
(async()=>{
 rememberHistoryRevision(messageScope(),state.messages,{messages:state.messages,historyRevision:"a".repeat(64)});
 assert.equal(await replaceMessages(state.messages),true);
 assert.deepEqual(calls[0].payload,[
   {role:'user',content:'same',message_ref:'a'},
   {role:'user',content:'same',message_ref:'b'},
   {role:'assistant',content:'legacy',message_id:'id'}
 ]);
 const edited=editedUserMessage(second,'new');
 assert.equal(edited.message_ref,null);
 assert.equal(edited.reaction,null);
 assert.equal(edited.reply_to,null);
 assert.equal(edited.reply_pending,false);
 assert.equal(second.message_ref,'b');
 rememberHistoryRevision(messageScope(),state.messages,{messages:state.messages,historyRevision:"b".repeat(64)});
 await replaceMessages([first,edited]);
 assert.deepEqual(calls[1].payload,[{role:'user',content:'same',message_ref:'a'},{role:'user',content:'new'}]);
 // Unconfirmed quote cannot be removed through a subset PUT, queued send or old action callback.
 second.reply_pending=true;
 assert.equal(await replaceMessages([first]),false);
 assert.equal(await send('typed text'),false);
 const btn={isConnected:true};
 await onTool('del',0,btn,first,{sid:'s'});
 await onTool('edit',0,btn,first,{sid:'s'});
 await onTool('regen',2,btn,old,{sid:'s'});
 await regenerate(2);
 await editMessage(0,btn);
 assert.equal(calls.length,2);
 assert.equal(state.messages.length,3);
 second.reply_pending=false; second.ref_unverified=true;
 assert.equal(await replaceMessages([first]),false);
 assert.equal(await send('typed text'),false);
 assert.equal(calls.length,2);
 assert.ok(statuses.some(s=>s[0].includes('尚未确认')));
 // A canonical reload clears unresolved state; normal operations are again possible.
 state.messages=[first,old];
 rememberHistoryRevision(messageScope(),state.messages,{messages:state.messages,historyRevision:"a".repeat(64)});
 assert.equal(await replaceMessages(state.messages),true);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_message_actions_only_open_on_hold_context_menu_or_keyboard(tmp_path):
    """Execute gesture wiring; clicking/scrolling/text selection leave native behavior intact."""
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "msg-menu-toggle" not in app + html + css
    assert 'id="messageActionHint" hidden' in html
    functions = app[app.index("function closeMessageMenu("):app.index("function messageNode(")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
let openMessageMenu=null, timer=null, selection='', focused=null, scopeCurrent=true;
const setTimeout=fn=>{timer=fn;return 1;};
const clearTimeout=()=>{timer=null;};
const window={getSelection:()=>({toString:()=>selection})};
const document={activeElement:null};
const m={role:'assistant',content:'text'};
const state={messages:[m],streaming:false};
const messageScope=()=>({});
const sameMessageScope=()=>scopeCurrent;
function fakeNode(){
 const listeners={}, classes=new Set(), attrs={};
 return {isConnected:true,listeners,attrs,
  classList:{add:c=>classes.add(c),remove:c=>classes.delete(c),contains:c=>classes.has(c)},
  addEventListener:(type,fn)=>listeners[type]=fn,
  setAttribute:(k,v)=>attrs[k]=v,
  focus(){focused='message';document.activeElement=this;},closest:()=>null};
}
const node=fakeNode(),tools=fakeNode();
const action={focus(){focused='action';document.activeElement=this;},getClientRects:()=>[{}],closest:()=>null};
tools.querySelector=()=>action;
tools.querySelectorAll=()=>[action];
tools.contains=target=>target===action;
node.contains=target=>target===node||tools.contains(target);
tools.classList.add('hidden');
function emit(type,props={}){
 let prevented=false;
 const e={target:node,clientX:0,clientY:0,pointerType:'touch',isPrimary:true,pointerId:1,
  preventDefault:()=>prevented=true,...props};
 node.listeners[type]?.(e);
 return prevented;
}
const fire=()=>{const fn=timer;if(fn)fn();};
""" + functions + """
bindMessageMenu(node,m,0,tools);
assert.equal(node.tabIndex,0);
assert.equal(node.attrs['aria-keyshortcuts'],'Shift+F10 ContextMenu');
assert.equal(node.listeners.click,undefined);
emit('pointerdown');emit('pointerup');fire();
assert.ok(tools.classList.contains('hidden'));
emit('pointerdown');emit('pointermove',{clientY:30});fire();
assert.ok(tools.classList.contains('hidden'));
emit('pointerdown',{pointerType:'mouse'});fire();
assert.ok(tools.classList.contains('hidden'));
emit('pointerdown');fire();
assert.ok(!tools.classList.contains('hidden'));
emit('pointerup');
assert.ok(!tools.classList.contains('hidden'));
node.focus();
closeMessageMenu(true);
assert.equal(focused,'message');
assert.ok(tools.classList.contains('hidden'));
assert.equal(emit('keydown',{key:'F10',shiftKey:true}),true);
assert.equal(focused,'action');
closeMessageMenu(true);
assert.equal(emit('keydown',{key:'ContextMenu'}),true);
closeMessageMenu();
selection='selected text';
assert.equal(emit('contextmenu'),false);
assert.ok(tools.classList.contains('hidden'));
selection='';
assert.equal(emit('contextmenu',{target:{closest:()=>({tagName:'A'})}}),false);
assert.ok(tools.classList.contains('hidden'));
assert.equal(emit('contextmenu'),true);
assert.ok(!tools.classList.contains('hidden'));
closeMessageMenu();
emit('pointerdown');scopeCurrent=false;fire();
assert.ok(tools.classList.contains('hidden'));
""")


@pytest.mark.parametrize("scenario", [
    "reenter", "tab_out", "pointer_then_keyboard_out", "restore_only_menu_focus",
])
def test_message_menu_keyboard_focus_lifecycle(tmp_path, scenario):
    """Execute actual message menu and document event wiring with a focus-event fixture."""
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    functions = app[app.index("function closeMessageMenu("):app.index("function messageNode(")]
    events = app[app.index('  document.addEventListener("pointerdown", (e) => {\n    if (openMessageMenu'):
                 app.index("\n}\n\nasync function exportCurrent()")]
    _run(tmp_path, r"""
const assert=require('node:assert/strict');
let openMessageMenu=null;
const window={getSelection:()=>({toString:()=>''})};
const globalListeners={}, document={activeElement:null,
  addEventListener(type,fn){globalListeners[type]=fn;}};
const messages=[{role:'assistant',content:'synthetic'}];
const state={messages,streaming:false}, messageScope=()=>({}), sameMessageScope=()=>true;
let layerEscapes=0;
const Layers={closeTop(){layerEscapes++;}};
const sidebar={classList:{contains:()=>false}}, $=id=>id==='sidebar'?sidebar:null;
let sidebarPointerOpening=false, sidebarKeyboardNavigation=false;
function el(parent=null){
  const listeners={}, classes=new Set();
  return {isConnected:true,listeners,parent,
    classList:{add:c=>classes.add(c),remove:c=>classes.delete(c),contains:c=>classes.has(c)},
    addEventListener:(type,fn)=>listeners[type]=fn,setAttribute(){},closest:()=>null,
    contains(target){for(let cur=target;cur;cur=cur.parent) if(cur===this)return true;return false;},
    focus(){
      const prev=document.activeElement;
      if(prev===this)return;
      document.activeElement=this;
      for(let cur=prev;cur;cur=cur.parent)
        cur.listeners.focusout?.({target:prev,relatedTarget:this});
      globalListeners.focusin?.({target:this,relatedTarget:prev});
    }};
}
const outside=el(), node=el(), tools=el(node), first=el(tools), second=el(tools);
tools.querySelector=()=>first;
tools.querySelectorAll=()=>[first,second];
first.getClientRects=second.getClientRects=()=>[{}];
tools.classList.add('hidden');
function key(target,key,shiftKey=false){
  let prevented=false;
  const event={target,key,shiftKey,preventDefault(){prevented=true;}};
  target.listeners.keydown?.(event);
  globalListeners.keydown?.(event);
  return prevented;
}
function pointerOpen(){
  node.listeners.contextmenu({target:node,detail:1,preventDefault(){}});
}
""" + functions + events + "\n" + f"const scenario={scenario!r};\n" + r"""
bindMessageMenu(node,messages[0],0,tools);
if(scenario==='reenter'){
  node.focus();
  assert.equal(key(node,'F10',true),true);
  assert.equal(document.activeElement,first);
  node.focus(); // Shift+Tab to the same message, while the menu is open.
  assert.equal(key(node,'ContextMenu'),true);
  assert.equal(document.activeElement,first,'keyboard must enter an already-open menu');
} else if(scenario==='tab_out'){
  node.focus();key(node,'F10',true);
  second.focus();
  assert.ok(!tools.classList.contains('hidden'),'internal focus movement must retain actions');
  outside.focus();
  assert.ok(tools.classList.contains('hidden'),'leaving the message must dismiss actions');
  assert.equal(openMessageMenu,null);
  key(outside,'Escape');
  assert.equal(document.activeElement,outside,'Escape outside must not steal focus');
  assert.equal(layerEscapes,1);
} else if(scenario==='pointer_then_keyboard_out'){
  pointerOpen(); // pointer menu may not have any focused descendant.
  assert.ok(!tools.classList.contains('hidden'));
  outside.focus();
  assert.ok(tools.classList.contains('hidden'),'focus elsewhere must dismiss pointer-opened menu');
  assert.equal(openMessageMenu,null);
} else if(scenario==='restore_only_menu_focus'){
  outside.focus(); pointerOpen();
  // An asynchronous reaction receipt can request close(true).
  closeMessageMenu(true);
  assert.equal(document.activeElement,outside,'closing must not steal unrelated focus');
  node.focus();key(node,'F10',true);
  assert.equal(document.activeElement,first);
  key(first,'Escape');
  assert.ok(tools.classList.contains('hidden'));
  assert.equal(document.activeElement,node,'Escape within actions returns to its message');
}
""")


def test_canonical_message_timestamp_is_local_and_rejects_unverified_rows(tmp_path):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    function = app[app.index("function messageTimeLabel("):app.index("function messageMeta(")]
    _run(tmp_path, """
const assert=require('node:assert/strict');
process.env.TZ='Asia/Shanghai';
""" + function + """
const row={role:'user',message_ref:'canonical',created_at:'2026-12-31T16:01:02.123456+00:00'};
assert.equal(messageTimeLabel(row),'2027-01-01 00:01:02');
assert.equal(messageTimeLabel({...row,role:'assistant'}),'2027-01-01 00:01:02');
for (const patch of [{message_ref:null},{message_ref:'  '},{ref_unverified:true},{reply_pending:true},{role:'system'},{created_at:null},{created_at:'2026-02-30T00:00:00+00:00'},{created_at:'2026-12-31T24:00:00+00:00'},{created_at:'0000-01-01T00:00:00+00:00'},{created_at:'2026-12-31T16:01:02Z'},{created_at:'2026-12-31T16:01:02+08:00'}]) {
  assert.equal(messageTimeLabel({...row,...patch}),undefined,JSON.stringify(patch));
}
""")
    assert 'complete && messageTimeLabel(m)' in app
    assert 'time.dateTime = m.created_at' in app
    assert 'time.textContent = label' in app
    assert '.app .msg:is(:focus-visible, .menu-open) .msg-role time' in css
    assert '.app .msg:hover .msg-role time' in css
