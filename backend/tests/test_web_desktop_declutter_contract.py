"""Desktop declutter: source contracts and actual state/transport logic in Node."""
from pathlib import Path
import re
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def test_plain_home_desktop_center_and_account_entry_contract():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    row = re.search(r'<button class="who-row" id="whoRow".*?</button>', html, re.S).group()
    assert 'aria-labelledby="userName whoActionHint"' in row and 'id="whoActionHint" hidden' in row
    assert "who-cta" not in row and "who-gear" not in row and "<svg" not in row
    assert "messages-inner:has(> .empty-state:only-child:not(.native-home-deck))" in css
    assert re.search(r"\.app \.messages-inner > \.empty-state:only-child:not\(\.native-home-deck\)\s*\{[^}]*margin-block:\s*auto", css)
    assert re.search(r'@media \(hover:\s*hover\) and \(pointer:\s*fine\)\s*\{[^}]*\.msg-tools \[data-act="select"\]\s*\{[^}]*display:\s*none', css)


def test_subordinate_feedback_disclosure_not_duplicate_action_row():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    disclosure = re.search(r'<details class="msg-feedback hidden".*?</details>', html, re.S)
    assert disclosure and all(x in disclosure.group() for x in (
        "<summary", "评价回复", 'data-act="good"', 'data-act="bad"'))
    assert "后续回答" in disclosure.group()
    assert "open=" not in disclosure.group().split(">", 1)[0]
    assert html.count('data-act="good"') == html.count('data-act="bad"') == 1
    assert 'btn.closest("details.msg-feedback")?.open' in app


def test_reactions_and_explicit_model_feedback_use_only_own_endpoint(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node not available")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    reaction = app[app.index("async function reactToMessage("):app.index("async function refreshMessageMeta(")]
    actions = app[app.index("async function onTool("):app.index("// Editing is an explicit save only.")]
    feedback = app[app.index("async function sendFeedback("):app.index("/* ---------------- 搜索源")]
    script = r"""
const assert=require('node:assert/strict');
const MESSAGE_REACTIONS=["❤️","👍","👎","‼️","😂","✅"];
const m={role:"assistant",content:"synthetic",message_ref:"ref",message_id:"id"};
const state={messages:[m],streaming:false};
const scope={sid:"session",owner:"owner",epoch:1};
const messageScope=()=>scope;
const sameMessageScope=s=>s===scope;
const pendingReactions=new Set(),pendingModelFeedback=new Set();
const calls=[],statuses=[];
const API={
 setMessageReaction:async(sid,ref,emoji)=>{calls.push(["reaction",sid,ref,emoji]);return {message_ref:ref,reaction:emoji}},
 feedbackScoped:async(sid,ref,id,rating)=>{calls.push(["feedback",sid,ref,id,rating]);return {
   status:"success",session_id:sid,message_ref:ref,message_id:id,rating,replayed:false}},
};
const paintReaction=()=>{},setStatus=(...x)=>statuses.push(x),renderMessages=()=>{};
const isServerEvent=row=>!!(row.task_result_id||row.automation_id||row.automation_event_id);
const openMessageMenu=null;
let expanded=false;
const target={isConnected:true};
const btn={isConnected:true,closest:selector=>selector==='details.msg-feedback'?{open:expanded}:null};
""" + reaction + actions + feedback + r"""
(async()=>{
 await reactToMessage(m,0,target,"👍",scope);
 assert.deepEqual(calls,[["reaction","session","ref","👍"]]);
 await onTool("good",0,btn,m,scope);
 assert.equal(calls.length,1,"closed feedback disclosure must never send a rating");
 expanded=true;
 await onTool("good",0,btn,m,scope);
 assert.deepEqual(calls[1],["feedback","session","ref","id",1]);
 assert.equal(m.reaction,"👍");assert.equal(m.feedback,1);
 await onTool("good",0,btn,m,scope);
 assert.equal(calls.length,2,"same rating must not re-submit");
 await reactToMessage(m,0,target,"👍",scope);
 assert.deepEqual(calls[2],["reaction","session","ref",null]);
 assert.equal(m.feedback,1,"clearing a reaction is not a model feedback undo");
 await onTool("bad",0,btn,m,scope);
 assert.deepEqual(calls[3],["feedback","session","ref","id",-1]);
 assert.equal(m.reaction,null);assert.equal(m.feedback,-1);
 await onTool("good",0,btn,m,{...scope,owner:"other"});
 assert.equal(calls.length,4);
})().catch(e=>{console.error(e);process.exit(1)});
"""
    path = tmp_path / "actions.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run([node, str(path)], timeout=10, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_keyboard_skips_css_hidden_select_and_closed_rating_controls(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node not available")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    functions = app[app.index("function closeMessageMenu("):app.index("function messageNode(")]
    script = r"""
const assert=require('node:assert/strict');
const window={getSelection:()=>({toString:()=>""})};
let openMessageMenu=null, focus=null;
const document={activeElement:null};
const m={role:'assistant',content:'synthetic'},state={messages:[m],streaming:false};
const messageScope=()=>({}),sameMessageScope=()=>true;
const make=()=>({isConnected:true, listeners:{}, attrs:{},
 classList:{add(){},remove(){}},setAttribute(k,v){this.attrs[k]=v},
 addEventListener(k,v){this.listeners[k]=v},focus(){focus=this;document.activeElement=this;},
 closest(){return null}});
const msg=make(),tools=make(),closedDetails={open:false};
const control=(tagName,visible,closed)=>({
 tagName,getClientRects:()=>visible?[{}]:[],
 closest:()=>closed?closedDetails:null,focus(){focus=this;document.activeElement=this;}
});
const select=control('BUTTON',false,false);
const rating=control('BUTTON',true,true);
const copy=control('BUTTON',true,false);
const summary=control('SUMMARY',true,true);
let actions=[select,rating,copy,summary];
tools.querySelectorAll=()=>actions;
tools.querySelector=()=>closedDetails;
tools.contains=x=>actions.includes(x);
""" + functions + r"""
bindMessageMenu(msg,m,0,tools);
const keyboardOpen=()=>msg.listeners.keydown({target:msg,key:'F10',shiftKey:true,preventDefault(){}});
keyboardOpen();assert.equal(focus,copy);
closedDetails.open=true;closeMessageMenu(true);assert.equal(closedDetails.open,false);
assert.equal(focus,msg);
actions=[select,rating,summary];keyboardOpen();assert.equal(focus,summary);
"""
    path = tmp_path / "keyboard.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run([node, str(path)], timeout=10, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
