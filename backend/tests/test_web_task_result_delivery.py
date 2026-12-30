"""Task completion and the linked chat delivery receipt are distinct (synthetic GET only)."""
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run_task_js(driver):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    source = (STATIC / "task-center.js").read_text()
    source = source.replace("return Object.freeze({\n    bind:", "return Object.freeze({\n    state, openTaskDetail, watchTasks,\n    bind:", 1)
    harness = r"""
const assert = require("node:assert/strict");
let owner="fixture-owner", nextTimer=0;
const timers = new Map(), reads = [];
global.setTimeout=(fn,ms)=>{const id=++nextTimer;timers.set(id,{fn,ms});return id};
global.clearTimeout=id=>timers.delete(id);
global.location={origin:"https://fixture.invalid"};
function element(){
 const classes=new Set();
 return {value:"",checked:false,disabled:false,textContent:"", className:"",
  children:[],get innerHTML(){return ""},set innerHTML(value){if(value==="")this.children=[]},
  classList:{toggle(name,on){if(on)classes.add(name);else classes.delete(name)},contains:name=>classes.has(name)},
  appendChild(e){this.children.push(e)},querySelector:()=>null,querySelectorAll:()=>[]};
}
const els={};const $=id=>els[id]||(els[id]=element());
global.document={visibilityState:"visible",querySelector:()=>$("page"),createElement:()=>element(),addEventListener(){}};
const sid="11111111-1111-4111-8111-111111111111";
const ref="22222222-2222-5222-8222-222222222222";
const detail=(id,status,receiptRef=null)=>({task_id:id,user_id:owner,background:true,
 status:"completed",final_answer:"synthetic result",steering:{session_id:sid},
 result_publication:{status,message_ref:receiptRef}});
let selected=detail("a","pending"), other={task_id:"b",user_id:owner,status:"completed"};
const API=new Proxy({
 taskPageSize:20, getTask:async id=>{reads.push(["detail",id]);return structuredClone(id==="a"?selected:other)},
 listTasks:async()=>{reads.push(["list"]);return {tasks:[{task_id:"a",user_id:owner,status:"completed"},other]}},
},{get(target,prop){ if(!(prop in target))throw Error("unexpected operation: "+String(prop));return target[prop]}});
const center=createTaskCenter({$,API,NetMinder:{note:()=>{}},needsAuth:()=>false,ownerId:()=>owner,providerId:()=>""});
const line=()=>$("taskPublication").classList.contains("hidden")?"":$("taskPublication").textContent;
(async()=>{
""" + driver + r"""
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    result = subprocess.run([node, "-"], input=source + "\n" + harness,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_linked_completed_result_shows_only_authoritative_receipt():
    run_task_js(r"""
await center.openTaskDetail("a");
assert.equal(line(),"结果待写入相关聊天，可先在这里查看。","completed task must expose pending delivery receipt");
assert.match($("taskSummary").textContent,/办完了/);
assert.equal($("taskOutcome").textContent,"synthetic result");
const known=[
 ["published",ref,"结果已写入相关聊天。"],
 ["session_missing",null,"相关聊天已不可用，结果保留在此。"],
 ["conflict",null,"聊天送达未确认，结果保留在此。"],
 ["too_large",null,"结果太长，未写入聊天，可在这里查看。"],
 ["capacity",null,"聊天记录已达上限，结果保留在此。"],
 ["not_ready",null,"结果未确认写入聊天。"],
];
for(const [status,r,label] of known){selected=detail("a",status,r);await center.openTaskDetail("a");assert.equal(line(),label,status)}
const missingReceipt=detail("a","published",ref); delete missingReceipt.result_publication;
const missingLink=detail("a","pending"); delete missingLink.steering;
const badRef=detail("a","published","unknown-ref");
const badPending=detail("a","pending",ref);
const running={...detail("a","pending"),status:"running"};
for(const item of [missingReceipt,missingLink,badRef,badPending,running,detail("a","future")]){
 selected=item;await center.openTaskDetail("a");assert.equal(line(),"",JSON.stringify(item));
}
await center.openTaskDetail("b");assert.equal(line(),"");
""")


def test_only_selected_foreground_pending_receipt_continues_read_only_polling():
    run_task_js(r"""
await center.openTaskDetail("a");
assert.equal(timers.size,1,"pending chat delivery must continue read-only refresh after completion");
assert.equal([...timers.values()][0].ms,10000);
async function tick(){const [id,t]=[...timers.entries()][0];timers.delete(id);t.fn();await new Promise(setImmediate)}
document.visibilityState="hidden";
const before=reads.length;await tick();assert.equal(reads.length,before);assert.equal(timers.size,0);
document.visibilityState="visible";await center.openTaskDetail("a");
selected=detail("a","published",ref);
await tick();assert.deepEqual(reads.slice(-2),[["list"],["detail","a"]]);assert.equal(timers.size,0);
assert.equal(line(),"结果已写入相关聊天。");
selected=detail("a","pending");await center.openTaskDetail("a");assert.equal(timers.size,1);
await center.openTaskDetail("b");assert.equal(timers.size,0,"leaving pending detail must retire its poll");
await center.openTaskDetail("a");assert.equal(timers.size,1);
$("settings").classList.toggle("hidden",true);
const closed=reads.length;await tick();assert.equal(reads.length,closed);
$("settings").classList.toggle("hidden",false);
await center.openTaskDetail("a");assert.equal(timers.size,1);
const old=[...timers.values()][0];center.reset();owner="new-owner";old.fn();await new Promise(setImmediate);
assert.equal(timers.size,0);assert.equal(line(),"");assert.equal(reads.filter(x=>x[0]==="list").length,1);
""")


def test_delivery_status_is_wired_into_both_existing_detail_surfaces():
    html = (STATIC / "index.html").read_text()
    assert '<p class="task-meta-line hidden" id="taskPublication" role="status"></p>' in html
    root = Path(__file__).resolve().parents[2]
    ui = (root / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/TaskCenterUi.kt").read_text()
    card = ui.split("private fun TaskDetailCard(", 1)[1]
    assert "if (task.publicationLine.isNotBlank()) Text(task.publicationLine," in card
    assert "TaskCenterReadPolicy.refreshInterval(rows, detail)" in ui


def test_pending_delivery_recovers_after_transient_list_failure_without_writes():
    run_task_js(r"""
await center.openTaskDetail("a");
const originalList=API.listTasks;
let failedReads=0;
API.listTasks=async()=>{
 reads.push(["failed-list"]);
 failedReads++;
 if(failedReads===1)throw new TypeError("offline");
 throw Object.assign(new Error("temporarily unavailable"),{status:503});
};
async function tick(){
 const entries=[...timers.entries()];
 assert.equal(entries.length,1,"one foreground read timer must be scheduled");
 const [id,t]=entries[0];timers.delete(id);t.fn();await new Promise(setImmediate);
}
await tick();
assert.equal(line(),"结果待写入相关聊天，可先在这里查看。");
assert.equal(timers.size,1,"network failure must not disable selected delivery polling");
assert.match($("taskError").textContent,/上次状态/);
assert.equal([...timers.values()][0].ms,10000);
await tick();assert.equal([...timers.values()][0].ms,20000);
API.listTasks=originalList;
selected=detail("a","published",ref);
await tick();
assert.equal(line(),"结果已写入相关聊天。");
assert.equal($("taskError").textContent,"");
assert.equal(timers.size,0,"terminal receipt stops polling");
assert.equal(failedReads,2);

selected=detail("a","pending");await center.openTaskDetail("a");
API.listTasks=async()=>{throw Object.assign(new Error("forbidden"),{status:403})};
await tick();assert.equal(timers.size,0,"permission errors are not automatically retried");

selected=detail("a","pending");await center.openTaskDetail("a");
API.listTasks=async()=>{throw new TypeError("offline")};
for(const delay of [10000,20000,40000,60000,60000]){
 await tick();assert.equal([...timers.values()][0].ms,delay);
}
document.visibilityState="hidden";
const count=reads.length;await tick();
assert.equal(reads.length,count);assert.equal(timers.size,0);
document.visibilityState="visible";await center.openTaskDetail("a");
API.listTasks=async()=>{throw Object.assign(new Error("login required"),{status:401})};
await tick();assert.equal(timers.size,0,"authentication errors are not automatically retried");
await center.openTaskDetail("a");
API.listTasks=async()=>{throw new TypeError("offline")};await tick();
let old=[...timers.values()][0];assert.ok(old);
center.reset();owner="new-owner";old.fn();await new Promise(setImmediate);
assert.equal(timers.size,0);assert.equal(line(),"");
""")


def test_pending_delivery_detail_failure_recovers_without_stale_actions():
    run_task_js(r"""
await center.openTaskDetail("a");
const originalGet=API.getTask,originalList=API.listTasks;
API.getTask=async id=>{reads.push(["failed-detail",id]);throw new TypeError("offline")};
async function tick(expected=10000){
 const items=[...timers.entries()];assert.equal(items.length,1);
 const [id,t]=items[0];assert.equal(t.ms,expected);timers.delete(id);t.fn();await new Promise(setImmediate);
}
await tick();
assert.equal(timers.size,1,"transient detail failure must not permanently stop delivery refresh");
assert.equal(line(),"","do not retain actionable stale detail");
assert.match($("taskError").textContent,/待写入/);
assert.equal([...timers.values()][0].ms,10000);
for(const delay of [10000,20000,40000,60000])await tick(delay);
assert.equal([...timers.values()][0].ms,60000);
API.listTasks=async()=>{throw Object.assign(new Error("gateway"),{status:503})};
await tick(60000);assert.equal([...timers.values()][0].ms,60000);
API.listTasks=async()=>({tasks:[other]});
API.getTask=originalGet;selected=detail("a","published",ref);
await tick(60000);assert.equal(line(),"结果已写入相关聊天。");
assert.equal($("taskError").textContent,"");
assert.equal(timers.size,0);assert.deepEqual(reads.at(-1),["detail","a"]);
API.listTasks=originalList;
selected=detail("a","pending");await center.openTaskDetail("a");
API.getTask=async()=>{throw Object.assign(new Error("forbidden"),{status:403})};
await tick();assert.equal(timers.size,0);assert.equal(line(),"");
API.getTask=originalGet;await center.openTaskDetail("a");
API.getTask=async()=>{throw new TypeError("offline")};
await tick();assert.equal(timers.size,1);
const old=[...timers.values()][0];
API.getTask=originalGet;await center.openTaskDetail("b");
assert.equal(timers.size,0);old.fn();await new Promise(setImmediate);
assert.equal(timers.size,0);assert.equal(line(),"");
// Even if an owner changes before the page reset callback, never create a
// retry token in the new owner's scope from an old in-flight GET.
await center.openTaskDetail("a");
API.getTask=async()=>{owner="different-owner";throw new TypeError("offline")};
await tick();assert.equal(timers.size,0);assert.equal(line(),"");
""")
