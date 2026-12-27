"""Actual JS presentation/FIFO against local browser boundary, no model or network."""
from pathlib import Path
import shutil
import subprocess

import pytest

from tests.test_web_composer_scope import extract

ROOT=Path(__file__).resolve().parents[2]
JS=(ROOT/"backend/app/web/static/app.js").read_text()
FUNCS=("queueKey","queueFor","enqueueQueueItem","nextQueueItem","finishQueueItem",
       "pauseQueue","queueUiRefresh","canRelay","relayImageBlocked","putBackQueueItem",
       "restoreQueuedIntent","maybeRelay","pendingChatRows","pendingChatBubble",
       "recoverPendingMessage","retryPendingMessage","renderPendingChatRows","renderQueueStrip")

HARNESS=r"""
const assert=require("node:assert/strict");
const location={origin:"https://fixture.invalid"};
const pref={sessionId:"a",userId:"owner"};
const state={me:{user_id:"owner"},messages:[{role:"assistant",content:"previous"}],
             pending:[],streaming:false,composerAuthGeneration:1};
let epoch=7, active=true, replyDraft=null, statuses=[], timers=[], sent=[], resolveSend;
const document={visibilityState:"visible",createElement:tag=>node(tag)};
const node=tag=>({
 tag,className:"",children:[],attrs:{},value:"",classList:{add(){},remove(){}},
 setAttribute(k,v){this.attrs[k]=v}, appendChild(el){this.children.push(el);el.parent=this;return el},
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(el=>el!==this)},
 querySelector(selector){return this.children.find(el=>selector==="."+el.className)||null},
 focus(){},scrollHeight:0,scrollTop:0,clientHeight:800,
});
const inner=node("inner");inner.className="messages-inner";
const messages=node("messages");messages.appendChild(inner);
const input=node("textarea"), strip=node("strip");
const $=id=>({messages,input,queueStrip:strip}[id]);
const currentProvider=()=>({supports_vision:true});
const renderContextRing=()=>{},setStatus=(...a)=>statuses.push(a),updateSendEnabled=()=>{},autosize=()=>{};
const requireConfirmedHistory=()=>true;
const composerScope=()=>({sid:pref.sessionId,owner:pref.userId,epoch,origin:location.origin,authGen:state.composerAuthGeneration});
const sameComposerRoute=s=>s&&s.sid===pref.sessionId&&s.owner===pref.userId&&s.epoch===epoch&&
 s.origin===location.origin&&s.authGen===state.composerAuthGeneration;
const sameComposerScope=s=>active&&sameComposerRoute(s);
const setTimeout=fn=>{timers.push(fn);return timers.length};
const tick=()=>new Promise(r=>setImmediate(r));
const sendComposerIntent=async(text,item)=>{
 sent.push({text,item});
 return new Promise(r=>resolveSend=r);
};
const adoptAttachmentDraft=(scope,items)=>{if(!sameComposerScope(scope)||state.pending.length)return false;state.pending=items.slice();return true;};
"""


def run(tmp_path, script, mutant=None):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    source=JS
    if mutant:
        old,new=mutant
        assert old in source
        source=source.replace(old,new,1)
    real="\n".join(extract(n,source) for n in FUNCS)
    p=tmp_path/"natural.js";p.write_text(HARNESS+real+"\n"+script)
    result=subprocess.run(["node",str(p)],capture_output=True,text=True,timeout=10)
    if mutant:
        assert result.returncode!=0 and "AssertionError" in result.stderr
    else:
        assert result.returncode==0,result.stderr


def test_pending_row_is_not_canonical_and_restore_to_empty_draft_only(tmp_path):
    run(tmp_path,r"""
const route=composerScope(), a={id:"a",text:"first",attachments:[{id:"file",name:"file.txt"}]};
assert(enqueueQueueItem("a",a));
assert.equal(state.messages.length,1);
const rows=pendingChatRows(route);assert.equal(rows.length,1);
assert.equal(rows[0].status,"等待发送");assert(!rows[0].canRetry);
const bubble=pendingChatBubble(rows[0],route);
assert.equal(bubble.className,"msg user pending-chat-row");
assert.equal(bubble.children[0].textContent,"first");
assert.equal(bubble.attrs["message_ref"],undefined);
assert.equal(bubble.attrs["message_id"],undefined);
input.value="independent draft";
assert.equal(recoverPendingMessage(route,a),false);
assert.equal(input.value,"independent draft");
assert.equal(queueFor("a").items.length,1);
input.value="";
assert(recoverPendingMessage(route,a));
assert.equal(input.value,"first");
assert.equal(state.pending[0].id,"file");
assert.equal(queueFor("a").items.length,0);
assert.equal(sent.length,0,"editing a pending message must not dispatch");
""")


@pytest.mark.parametrize("mutant",[None,("!result || !result.normal || pref.sessionId !== sidAtSend","!result || pref.sessionId !== sidAtSend")])
def test_fifo_dispatches_only_after_normal_completion_and_claims_once(tmp_path,mutant):
    run(tmp_path,r"""
(async()=>{
 const a={id:"a",text:"first"},b={id:"b",text:"second"};
 enqueueQueueItem("a",a);enqueueQueueItem("a",b);
 maybeRelay({normal:false},"a","owner");
 assert.equal(timers.length,0); assert.equal(sent.length,0);
 assert(queueFor("a").paused);
 // An explicit retry resumes only the head without stopping any prior turn.
 retryPendingMessage(composerScope(),b);assert.equal(timers.length,0);
 retryPendingMessage(composerScope(),a);assert.equal(timers.length,1);
 timers.shift()();await tick();
 assert.equal(sent.length,1);
 assert.equal(sent[0].text,"first");
 assert.equal(pendingChatRows(composerScope())[0].status,"正在准备");
 assert.equal(queueFor("a").items[0],b);
 maybeRelay({normal:true},"a","owner");timers.shift()();await tick();
 assert.equal(sent.length,1);
 resolveSend(true);await tick();
 assert.equal(queueFor("a").sendingId,null);
 assert.equal(state.pendingDispatch,null);
 maybeRelay({normal:true},"a","owner");timers.shift()();await tick();
 assert.equal(sent.length,2);assert.equal(sent[1].text,"second");
 resolveSend(false);await tick();
 assert(queueFor("a").paused);assert.equal(queueFor("a").items[0],b);
 assert.equal(state.messages.length,1);
})().catch(e=>{console.error(e);process.exitCode=1});
""",mutant)


def test_stale_scope_cannot_send_or_restore_into_new_owner(tmp_path):
    run(tmp_path,r"""
(async()=>{
 const a={id:"a",text:"first"};
 enqueueQueueItem("a",a);maybeRelay({normal:true},"a","owner");
 const stale=composerScope();
 pref.userId="other";state.me.user_id="other";epoch++;state.composerAuthGeneration++;
 state.queues={};timers.shift()();
 assert.equal(sent.length,0);
 restoreQueuedIntent(stale,a,"wrong owner");
 assert.equal(pendingChatRows(composerScope()).length,0);
 assert.equal(recoverPendingMessage(stale,a),false);
 assert.equal(state.pending.length,0);
})().catch(e=>{console.error(e);process.exitCode=1});
""")
