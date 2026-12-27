"""Strict Web suggestion scope, opt-in and real source tests. No real model/network."""
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from tests.test_chat_suggestions import scenario, uid  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "backend/app/web/static/app.js").read_text()
API = (ROOT / "backend/app/web/static/api.js").read_text()
POLICY = JS[JS.index("const HOME_PROMPT_GROUPS"):JS.index("/* ---------- v0.31 审批确认卡片")]
HARNESS = r"""
const assert=require("node:assert/strict");
const storage=new Map();
const localStorage={getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)};
let scope={owner:"a",origin:"https://fixture.invalid",sid:"s",epoch:1,authGen:1};
let ready=true, unsafe=false, uploading=false, pendingRows=[], revision="a".repeat(64), replyDraft=null;
const state={messages:[],pending:[],streaming:false,composerPreparing:null,regeneration:null,pendingDispatch:null};
const composerScope=()=>({...scope});
const routeKey=s=>JSON.stringify([s.owner,s.origin,s.sid,s.epoch,s.authGen]);
const sameComposerRoute=s=>!!s?.owner&&routeKey(s)===routeKey(scope);
const sameComposerScope=s=>ready&&sameComposerRoute(s);
const confirmedHistoryRevision=(s,rows)=>sameComposerScope(s)&&rows===state.messages?revision:null;
const hasUnsafeHistory=()=>unsafe, attachmentOperationsBusy=()=>uploading,
      pendingChatRows=()=>pendingRows;
const isServerEvent=m=>!!(m.task_result_id||m.automation_id||m.automation_event_id);
const input={value:"",focus(){this.focused=true},setSelectionRange(a,b){this.selection=[a,b]},
 dispatchEvent(e){this.event=e;refreshSuggestions()}};
const box={children:[],set innerHTML(v){this.children=[]},appendChild(v){this.children.push(v)}};
let settingsHidden=true;
const settings={classList:{contains:k=>k==="hidden"&&settingsHidden}};
const toggle={checked:false,disabled:false};
const $=name=>({input,suggestions:box,settings,followUpModelEnabled:toggle}[name]);
const document={visibilityState:"visible",createElement:()=>({})};
let requests=[], resolvers=[];
const API={followUpSuggestions:(body,owner,signal)=>{requests.push({body,owner,signal});
 return new Promise(resolve=>resolvers.push(resolve))}};
function turn(id="m",ref="answer",userRef="question",text="Python代码怎么写？"){
 state.messages=[{role:"user",content:text,message_ref:userRef},
 {role:"assistant",content:"可以试这样的代码",message_ref:ref,message_id:id}];
 revision=(id.length%2?"a":"b").repeat(64);
}
const tick=()=>new Promise(r=>setImmediate(r));
"""


def run_node(tmp_path, scenario):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    program = tmp_path / "suggestions.cjs"
    program.write_text(HARNESS + POLICY + "\n(async()=>{" + scenario + "})().catch(e=>{console.error(e);process.exit(1)})")
    result = subprocess.run(["node", str(program)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_home_is_local_rotates_and_click_only_fills_empty_current_composer(tmp_path):
    run_node(tmp_path, r"""
    renderSuggestions(true); assert.equal(box.children.length,3); assert.equal(requests.length,0);
    const old=box.children[0], labels=box.children.map(x=>x.textContent);
    scope={...scope,epoch:2,sid:"new"};renderSuggestions(true);
    assert.notDeepEqual(box.children.map(x=>x.textContent),labels);
    old.onclick();assert.equal(input.value,"");
    const click=box.children[0];input.value="typed draft";click.onclick();assert.equal(input.value,"typed draft");
    input.value="";click.onclick();assert.equal(input.value,click.textContent);
    assert.equal(input.event.type,"input");assert.equal(input.event.bubbles,true);
    assert.deepEqual(input.selection,[input.value.length,input.value.length]);
    assert.equal(requests.length,0);
    """)


def test_completed_only_opt_in_one_shot_and_late_scope_discard(tmp_path):
    run_node(tmp_path, r"""
    turn();renderSuggestions(false);assert.equal(box.children.length,0);
    recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(box.children.length,3);assert.equal(requests.length,0);
    const local=box.children.map(x=>x.textContent);assert(local.every(v=>!v.includes("Python")));
    syncSuggestionPreference();assert.equal(toggle.checked,false);
    settingsHidden=false;toggle.checked=true;changeSuggestionPreference(toggle);
    assert.equal(requests.length,0);settingsHidden=true;refreshSuggestions();
    assert.equal(requests.length,1);assert.equal(requests[0].owner,"a");
    assert.deepEqual(Object.keys(requests[0].body).sort(),["base_revision","local_hour","message_ref","session_id"]);
    recordCompletedSuggestionTurn(composerScope(),"m","question");refreshSuggestions();
    assert.equal(requests.length,1);
    const old=box.children[0];scope={...scope,owner:"b",epoch:2,authGen:2};state.messages=[];
    renderSuggestions(true); const bLabels=box.children.map(x=>x.textContent);
    resolvers[0]({source:"model",suggestions:["迟到的问题？"]});await tick();
    assert(requests[0].signal.aborted);assert.deepEqual(box.children.map(x=>x.textContent),bLabels);
    old.onclick();assert.equal(input.value,"");toggle.checked=true;changeSuggestionPreference(toggle);assert.equal(toggle.checked,false);
    """)


def test_model_output_safety_and_no_calls_for_drafts_partial_events_background(tmp_path):
    run_node(tmp_path, r"""
    assert.deepEqual(safeModelSuggestions({source:"model",suggestions:["普通问题？","含\x60符号？","含\\符号？"]}),["普通问题？"]);
    turn();syncSuggestionPreference();toggle.checked=true;changeSuggestionPreference(toggle);
    document.visibilityState="hidden";recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(requests.length,0);document.visibilityState="visible";refreshSuggestions();
    assert.equal(requests.length,0);
    state.messages[1].task_result_id="event";recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(requests.length,0);turn();
    recordCompletedSuggestionTurn(composerScope(),"other","question");assert.equal(requests.length,0);
    input.value="typed";recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(requests.length,0);input.value="";refreshSuggestions();assert.equal(requests.length,1);
    resolvers[0]({source:"model",suggestions:["怎样验证？","token=private？","https://bad.example？"]});
    await tick();assert.deepEqual(box.children.map(x=>x.textContent),["怎样验证？"]);
    refreshSuggestions();assert.equal(requests.length,1);
    toggle.checked=false;changeSuggestionPreference(toggle);
    assert.equal(requests.length,1);assert.equal(box.children.length,3);
    """)


def make_turn(store, owner, status="completed", *, extra_event=False, memory=False):
    sid = store.create("", owner)["session_id"]
    if extra_event:
        store.publish_task_result(sid, owner, "synthetic-task", "result")
    ref = store.add_chat_user_message(sid, owner, "怎样学习编程？", source_provider_id="fake")
    assert store.add_chat_assistant_message(sid, owner, "先练习基础", str(uuid4()),
        user_message_ref=ref, ordinary_status=status, memory_ids=["synthetic-memory"] if memory else None)
    record = store.get(sid, owner)
    return {"session_id":sid,"message_ref":record["messages"][-1]["message_ref"],
            "base_revision":store.history_revision(sid, record)}


def test_strict_web_http_requires_owner_revision_ordinary_completion(client, enforced, scenario):
    store,calls,usage,_=scenario
    owner,other=enforced("预测 Web 甲"),enforced("预测 Web 乙")
    oid=uid(client,owner)
    headers={**owner,"X-Fenver-Expected-Owner":oid}
    body=make_turn(store,oid)
    path="/v1/chat/suggestions"
    assert client.post(path,headers=owner,json=body).status_code==409
    assert client.post(path,headers={**other,"X-Fenver-Expected-Owner":oid},json=body).status_code==409
    assert client.post(path,headers=headers,json={**body,"base_revision":"0"*64}).json()["source"]=="none"
    assert client.post(path,headers=headers,json=make_turn(store,oid,"cancelled")).json()["source"]=="none"
    assert client.post(path,headers=headers,json=make_turn(store,oid,extra_event=True)).json()["source"]=="none"
    assert client.post(path,headers=headers,json=make_turn(store,oid,memory=True)).json()["source"]=="none"
    assert not calls and not usage
    assert client.post(path,headers=headers,json=body).json()["source"]=="model"
    assert client.post(path,headers=headers,json=body).json()["source"]=="model"
    assert len(calls)==len(usage)==1
    assert usage[0]["user_id"]==oid


def test_web_call_uses_only_owner_bound_optional_prediction_and_completed_observer():
    assert 'path === "/v1/chat/suggestions"' in API
    method=API[API.index("followUpSuggestions:"):API.index("followUpSuggestions:")+850]
    assert 'expectedOwner, signal' in method and 'payload?.base_revision' in method
    observer=JS[JS.index('if (typeof recordCompletedSuggestionTurn'):JS.index('if (typeof recordCompletedSuggestionTurn')+320]
    for guard in ("confirmed","!failed","!aborted","!resumed","receipt?.userRef",'terminal?.status === "completed"'):
        assert guard in observer


def test_scope_setting_storage_error_is_fail_closed(tmp_path):
    run_node(tmp_path, r"""
    syncSuggestionPreference();toggle.checked=true;changeSuggestionPreference(toggle);
    assert(suggestionModelEnabled(composerScope()));
    localStorage.setItem=()=>{throw Error("storage failure")};
    toggle.checked=false;changeSuggestionPreference(toggle);
    assert(!suggestionModelEnabled(composerScope()));
    turn();recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(requests.length,0);
    """)


def test_real_api_optional_suggestions_cannot_auth_heal_or_replay(tmp_path):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    script = tmp_path / "api.cjs"
    script.write_text(API + r"""
const assert=require("node:assert/strict");
const calls=[];let status=401;
global.fetch=async(path,init)=>{
 calls.push([path,init]);
 return new Response(JSON.stringify({detail:"scope unavailable"}),{status,headers:{"Content-Type":"application/json"}});
};
(async()=>{
 const payload={session_id:"session",message_ref:"answer",base_revision:"a".repeat(64),local_hour:6};
 await assert.rejects(API.followUpSuggestions(payload,undefined));
 await assert.rejects(API.followUpSuggestions({...payload,base_revision:null},"owner"));
 assert.equal(calls.length,0);
 for(const code of [401,428,409]) {
  status=code;const n=calls.length;
  await assert.rejects(API.followUpSuggestions(payload,"owner",new AbortController().signal));
  assert.equal(calls.length,n+1);const [path,init]=calls[n];
  assert.equal(path,"/v1/chat/suggestions");assert.equal(init.headers["X-Fenver-Expected-Owner"],"owner");
  assert.equal(init.headers["X-CSRF"],"1");assert.equal(init.redirect,"error");assert.equal(init.cache,"no-store");
  assert.deepEqual(JSON.parse(init.body),payload);
 }
})().catch(e=>{console.error(e);process.exitCode=1});
""")
    result=subprocess.run(["node",str(script)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
