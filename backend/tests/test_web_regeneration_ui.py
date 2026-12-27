"""Node integration checks for the Web menu, real SSE parser and GET readback."""
from pathlib import Path
import shutil
import subprocess

import pytest


STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run(tmp_path, scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    source = (STATIC / "api.js").read_text(encoding="utf-8")
    for start, end in [
        ("const MESSAGE_REACTIONS =", "function quoteMessage("),
        ("function messageNode(", "async function streamInto("),
        ("async function persistCurrent(", "async function sendFeedback("),
    ]:
        source += "\n" + app[app.index(start):app.index(end)]
    script = tmp_path / "web-retry.cjs"
    script.write_text(source + HARNESS + "\n(async()=>{\n" + scenario +
                      "\n})().catch(e=>{console.error(e);process.exit(1)});", encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


HARNESS = r"""
const assert = require("node:assert/strict");
globalThis.crypto ??= require("node:crypto").webcrypto;
const id = () => crypto.randomUUID();
const sid=id(), run=id(), mid=id(), path="/v1/sessions/"+sid;
const endpoint=path+"/regeneration/plain-text-v1/stream";
const pref={sessionId:sid,userId:"owner"};
const state={messages:[],streaming:false,pending:[{name:"draft.png"}]};
const user={role:"user",content:"original",message_ref:id(),source_provider_id:"model-a"};
const taskId=id(), task={role:"assistant",content:"event",task_result_id:id(),message_id:taskId,message_ref:taskId};
const answer={role:"assistant",content:"hello",message_id:mid,message_ref:id()};
const calls=[], statuses=[];
let rows=[user,task], header="plain-text-v1", revision="a".repeat(64), serverSid=sid, post;
global.fetch=async(url,init)=>{
 calls.push({url,...init});
 if(url!==path || init.method!=="GET") return post(url,init);
 return Response.json({session_id:serverSid,messages:rows,regenerationStream:true,historyRevision:revision},
   {headers:{"X-Fenver-History-Revision":revision,"X-Fenver-Regeneration-Stream":header}});
};
function element(){
 const children={}, hidden=new Set();
 return {dataset:{},hidden,isConnected:true,remove(){this.isConnected=false},appendChild(el){this.last=el},
  insertBefore(){},setAttribute(){},querySelector(key){return children[key]??=element()},
  querySelectorAll(){return []},cloneNode:element,
  classList:{add:k=>hidden.add(k),remove:k=>hidden.delete(k),toggle:(k,on)=>on?hidden.add(k):hidden.delete(k)}};
}
const els={}, $=k=>els[k]??=element(), document={createElement:element}, MD={render(){}};
$("input").value="unsent"; $("msgTpl").content={firstElementChild:element()};
const setStatus=t=>statuses.push(t), paintTrace=()=>{},paintApproval=()=>{},bindMessageMenu=()=>{},
 paintReaction=()=>{}, closeMessageMenu=()=>{}, hydrateImageUrls=async()=>{}, renderMessages=()=>{},
 pauseQueue=()=>{}, updateSendEnabled=()=>{};
async function load(){
 const full=await API.getSession(sid);
 state.messages=full.messages.map(m=>projectCanonicalWebRow(m));
 rememberHistoryRevision(messageScope(),state.messages,full);
}
const menu=i=>messageNode(state.messages[i],i).querySelector(".msg-tools");
const button=i=>menu(i).querySelector('[data-act="regen"]');
const click=i=>onTool("regen",i,button(i),state.messages[i],messageScope());
const frame=(seq,evt)=>"id: "+run+":"+seq+"\ndata: "+JSON.stringify({...evt,seq,run_id:run})+"\n\n";
const start=frame(1,{type:"start",user_message_ref:user.message_ref,message_id:mid});
const chunk=frame(2,{type:"content",text:"hello"});
const end=(status="completed",full_text="hello")=>frame(3,{type:"done",status,full_text,message_id:mid});
const sse=data=>new Response(data,{headers:{"Content-Type":"text/event-stream"}});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
"""


def test_menu_requires_scoped_header_revision_and_plain_unanswered_history(tmp_path):
    run(tmp_path, """
await load();
assert.equal(button(0).textContent,"重试回答");assert(!button(0).hidden.has("hidden"));
assert(button(1).hidden.has("hidden"));
assert.equal(calls[0].cache,"no-store");assert.equal(calls[0].redirect,"error");
for(const h of ["","plain-text-v2","plain-text-v1, plain-text-v1"]){
 header=h;await load();assert(button(0).hidden.has("hidden"));await click(0);
}
header="plain-text-v1";revision="";await load();await click(0);
revision="a".repeat(64);serverSid=id();await load();await click(0);serverSid=sid;
for(const history of [[user,answer],[user,{...task,message_id:id()}],[user,user],
 [{...user,content:"[附件] file"}],[{...user,reply_to:{}}],[{...user,attachments:[]}],
 [{...user,source_provider_id:null}],[user,{...user,message_ref:id()}]]){
 rows=history;await load();assert(button(0).hidden.has("hidden"));await click(0);
 if(history[1]===answer){
  await click(1);await editMessage(0,button(0));
  assert.equal(state.messages[1].content,"hello");
 }
}
rows=[user];await load();state.messages[0].content="changed";await click(0);
await load();pref.userId="another";await click(0);
assert(calls.every(c=>c.method==="GET"));
""")


def test_same_operation_cancel_during_live_output_and_draft_survives(tmp_path):
    run(tmp_path, """
await load();replyDraft={ref:user.message_ref};let stream;
post=(url,init)=>{
 if(url===endpoint+"/cancel")return Response.json({status:"cancelled",run_id:run});
 return sse(new ReadableStream({start(c){stream=c;c.enqueue(new TextEncoder().encode(start+chunk))}}));
};
const pending=click(0);await tick();await click(0);
assert.equal(state.messages.length,2);
assert.equal(state.regeneration.node.querySelector(".msg-body").textContent,"hello");
await stop();
assert.deepEqual(calls.map(c=>c.url),[path,endpoint,endpoint+"/cancel"]);
assert.equal(calls[1].body,calls[2].body);
const body=JSON.parse(calls[1].body);
assert.deepEqual(body,{user_message_ref:user.message_ref,base_revision:revision,operation_id:body.operation_id});
assert.equal(calls[1].headers["X-Fenver-Expected-Owner"],"owner");
rows.push(answer);revision="b".repeat(64);
stream.enqueue(new TextEncoder().encode(end("cancelled")));await pending;
assert.equal(calls.at(-1).url,path);assert.equal(statuses.at(-1),"已停止重试");
assert.deepEqual(state.messages.map(m=>m.content),["original","event","hello"]);
assert(!state.streaming);assert.equal($("input").value,"unsent");
assert.equal(replyDraft.ref,user.message_ref);assert.equal(state.pending[0].name,"draft.png");
assert(button(0).hidden.has("hidden"));
""")


def test_success_empty_cancel_410_and_unconfirmed_receipt(tmp_path):
    run(tmp_path, """
for(const mode of ["success","empty","gone","mismatch","missing","wrongSession"]){
 rows=[user];serverSid=sid;await load();const before=calls.length;
 post=()=>{
  if(mode==="gone")return new Response("",{status:410});
  if(mode==="empty")return sse(start+end("cancelled",""));
  if(mode==="wrongSession")serverSid=id();
  if(mode!=="missing")rows.push({...answer,content:mode==="mismatch"?"wrong":"hello"});
  return sse(start+chunk+end());
 };
 await click(0);
 assert.deepEqual(calls.slice(before).map(c=>c.url),mode==="gone"?[endpoint]:[endpoint,path]);
 if(mode==="success")assert.equal(state.messages[1].message_id,mid);
 else if(mode==="empty")assert.equal(canRetryAnswer(0),true);
 else {
  assert.match(statuses.at(-1),/刷新/);assert.equal(state.messages.length,1);
  assert(hasUnsafeHistory());assert(!canRetryAnswer(0));
 }
}
""")


def test_identity_change_during_post_or_readback(tmp_path):
    run(tmp_path, """
for(const phase of ["post","get"]){
 pref.userId="owner";rows=[user];await load();let release;
 const normal=global.fetch;
 post=()=>sse(start+chunk+end());
 global.fetch=(url,init)=>url===(phase==="post"?endpoint:path)
   ?new Promise(resolve=>release=()=>resolve(normal(url,init))):normal(url,init);
 const pending=click(0);await tick();assert(release);
 resetMessageScope();pref.userId="other";state.messages=[];setStatus("other");
 const next=state.controller=new AbortController();state.streaming=true;
 rows.push(answer);release();await pending;
 assert.equal(statuses.at(-1),"other");assert.equal(state.controller,next);assert(state.streaming);
 assert.deepEqual(state.messages,[]);state.streaming=false;global.fetch=normal;
}
""")


def test_early_stop_waits_for_cursor_and_failed_cancel_does_not_send_chat(tmp_path):
    run(tmp_path, """
rows=[user];await load();let stream;
post=url=>url.endsWith("/cancel")?new Response("",{status:410})
 :sse(new ReadableStream({start(c){stream=c}}));
const pending=click(0);await stop();await stop();
assert.equal(calls.length,2);
stream.enqueue(new TextEncoder().encode(start));await tick();
assert.equal(calls.at(-1).url,endpoint+"/cancel");
assert.match(statuses.at(-1),/刷新/);
stream.enqueue(new TextEncoder().encode(chunk+end("cancelled")));await pending;
assert.deepEqual(calls.map(c=>c.url),[path,endpoint,endpoint+"/cancel",path]);
assert.match(statuses.at(-1),/刷新/);assert.equal(state.messages[0].content,"original");
""")
