"""Web P1 steering: one explicit persisted user message, no chat/model replay."""
import json
import shutil
import subprocess
import threading
from pathlib import Path

import pytest
from tests.test_web_task_suggestion_browser import product_browser, ui

from app import main
from app.agents import task_agent, orchestrator
from tests.test_task_center import isolated, owner, charges, create, read
from tests.test_task_followups import _id, _session, _chat, _body, sessions
from tests.test_v0350_task_ui_web_contract import _api_source, _run_node

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run_task_js(driver):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    source = (STATIC / "task-center.js").read_text()
    # Test-only exposure of actual factory internals, no test substitute for
    # admission / target / receipt / async scope guards.
    source = source.replace("return Object.freeze({\n    bind:", "return Object.freeze({\n    state, loadTaskFollowupChoices, chooseTaskFollowup, submitTaskFollowup, startBackgroundTask, openTaskDetail,\n    bind:", 1)
    harness = """
const assert=require("assert").strict;
let user="u1", origin="https://fixture.invalid", visible=true;
global.location={get origin(){return origin}};
global.document={visibilityState:"hidden",querySelector:()=>els.page,createElement:()=>element(),addEventListener(){}};
const element=()=>({value:"",checked:false,disabled:false,textContent:"",get innerHTML(){return ""},set innerHTML(v){if(v==="")this.children=[]},children:[],classList:{toggle(){},contains(){return false}},appendChild(e){this.children.push(e)},querySelector:()=>null,querySelectorAll:()=>[]});
const els={}; function $(id){if(!els[id])els[id]=element();return els[id]}
els.page=element();
const id="11111111-1111-4111-8111-111111111111", sid="22222222-2222-4222-8222-222222222222", attempt="33333333-3333-4333-8333-333333333333", ref="44444444-4444-4444-8444-444444444444", other="55555555-5555-4555-8555-555555555555", req="66666666-6666-4666-8666-666666666666";
Object.defineProperty(globalThis,"crypto",{value:{randomUUID:()=>req}});
const makeDetail=()=>({task_id:id,user_id:"u1",background:true,status:"running",stop_requested:false,steering:{session_id:sid,provider_id:"p",attempt_id:attempt,accepts_input:true,followups:[]}});
let detail=makeDetail(), messages=[{message_ref:ref,role:"user",content:"补充真实消息",source_provider_id:"p"},{message_ref:other,role:"assistant",content:"not user",source_provider_id:"p"}];
let writes=[], reads=[];
const API={
  taskPageSize:20,
  getFollowupTask:async (tid,owner)=>{reads.push([tid,owner]);return JSON.parse(JSON.stringify(detail));},
  getSession:async (s,owner)=>{reads.push([s,owner]);return {session_id:s,messages};},
  addTaskFollowup:async (tid,owner,body)=>{writes.push([tid,owner,body]);return {request_id:body.request_id,message_ref:body.message_ref,status:"recorded",replayed:false};},
  getTask:async()=>detail,listTasks:async()=>({tasks:[]}),
};
let linked={sid,owner:"u1",epoch:1};
const center=createTaskCenter({$,API,NetMinder:{note(){}},needsAuth:()=>false,ownerId:()=>user,providerId:()=>"p",sessionScope:()=>linked,sessionCurrent:s=>s===linked});
center.state.taskOpenId=id;center.state.taskDetail=detail;
const load=async()=>{await center.loadTaskFollowupChoices(); $("taskFollowupSelect").value=ref;center.chooseTaskFollowup();};
(async()=>{
""" + driver + """
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    result = subprocess.run([node, "-"], input=source + "\n" + harness, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr


def test_explicit_selected_message_exact_receipt_and_no_second_write():
    run_task_js("""
await load();
assert.equal(center.state.taskFollowupDraft.rows.length,1);
assert.equal($("taskFollowupPreview").textContent,"补充真实消息");
await Promise.all([center.submitTaskFollowup(),center.submitTaskFollowup()]);
await center.submitTaskFollowup();
assert.equal(writes.length,1);
assert.deepEqual(writes[0],[id,"u1",{request_id:req,session_id:sid,expected_user_id:"u1",expected_provider_id:"p",expected_attempt_id:attempt,message_ref:ref,association:"explicit"}]);
assert.match($("taskFollowupNotice").textContent,/尚未确认任务读取/);
assert.equal(reads.length,4); // exactly two scoped reads at selection, two before write
""")


@pytest.mark.parametrize("transition", ["user='u2'", "origin='https://other.invalid'",
                                      "center.state.taskOpenId=other",
                                      "detail.steering.attempt_id=other",
                                      "detail.steering.accepts_input=false",
                                      "messages[0].message_ref=other",
                                      "messages[0].content='changed'",
                                      "messages[0].source_provider_id='different'"])
def test_stale_selection_or_message_cannot_dispatch(transition):
    run_task_js(f"""
await load();
{transition};
await center.submitTaskFollowup();
assert.deepEqual(writes,[]);
""")


def test_post_loss_readback_only_and_no_automatic_retry():
    run_task_js("""
await load();
API.addTaskFollowup=async(tid,owner,body)=>{
  writes.push([tid,owner,body]); throw Error("network");
};
await center.submitTaskFollowup();
assert.equal(writes.length,1);
assert.match($("taskFollowupNotice").textContent,/尚未确认/);
await center.submitTaskFollowup();
assert.equal(writes.length,1);
detail.steering.followups=[{request_id:req,message_ref:ref,status:"included",replayed:false}];
await center.submitTaskFollowup(true);
assert.equal(writes.length,1);
assert.match($("taskFollowupNotice").textContent,/纳入一次模型输入/);
""")


def test_account_switch_during_preflight_and_after_write_no_foreign_ui():
    run_task_js("""
await load();
let resolve;
API.getFollowupTask=()=>new Promise(r=>resolve=r);
const posting=center.submitTaskFollowup();
user="u2"; resolve(detail);
await posting;assert.equal(writes.length,0);
""")
    run_task_js("""
await load();
let settle;
API.addTaskFollowup=async(tid,owner,body)=>{writes.push([tid,owner,body]);return new Promise(r=>settle=r)};
const posting=center.submitTaskFollowup();
while(!settle) await Promise.resolve();
user="u2";center.reset();
$("taskFollowupNotice").textContent="new account";
settle({request_id:req,message_ref:ref,status:"recorded",replayed:false});
await posting;assert.equal(writes.length,1);
assert.equal($("taskFollowupNotice").textContent,"new account");
assert.equal(center.state.taskFollowupIntents.size,0);
assert.equal($("taskFollowupSelect").children.length,0);
assert.equal($("taskFollowupPreview").textContent,"");
""")


def test_task_creation_linkage_is_explicit_and_not_silent():
    run_task_js("""
API.startTask=async(...args)=>{writes.push(args);return {task_id:id}};
$("taskGoal").value="new standalone";
await center.startBackgroundTask();
assert.equal(writes[0].length,4);
$("taskGoal").value="linked";$("taskLinkSession").checked=true;
await center.startBackgroundTask();
assert.equal(writes[1][4],sid);
$("taskGoal").value="invalid";$("taskLinkSession").checked=true;linked=null;
await center.startBackgroundTask();assert.equal(writes.length,2);
""")


def test_followup_api_scoped_one_attempt_and_exact_body():
    result = _run_node(_api_source(), r"""
      const calls = [], body={request_id:"request",session_id:"session",expected_user_id:"owner",expected_provider_id:"provider",expected_attempt_id:"attempt",message_ref:"ref",association:"explicit"};
      for (const status of [401,428,503]) {
        globalThis.fetch = async (path, init) => {
          calls.push([path,init.method,init.redirect,init.cache,init.headers["X-Fenver-Expected-Owner"],init.body?JSON.parse(init.body):null]);
          return {ok:false,status,headers:{get:()=>null},json:async()=>({detail:"unaccepted"})};
        };
        try { await API.getFollowupTask("a/b","owner"); } catch(e) {}
        try { await API.addTaskFollowup("a/b","owner",body); } catch(e) {}
      }
      try { await API.addTaskFollowup("a/b","other",body); } catch(e) {}
      return calls;
    """)
    assert len(result) == 6
    for n, call in enumerate(result):
        assert call[:5] == ["/v1/tasks/a%2Fb" + ("/followups" if n%2 else ""),
                           "POST" if n%2 else "GET", "error", "no-store", "owner"]
        if n%2:
            assert call[5]["association"] == "explicit"
            assert call[5]["expected_user_id"] == "owner"
            assert "content" not in call[5]
        else:
            assert call[5] is None


def test_http_scoped_task_header_and_mailbox_no_extra_model_charge(
        client, owner, enforced, isolated, sessions, charges, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **k: ["first"])
    def reply(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return "synthetic result"
    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    monkeypatch.setattr(orchestrator, "get_llm_response", lambda **kw: "synthetic completion")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    sid = _session(client, owner)
    tid = create(client, owner, request_id=_id(), session_id=sid, expected_user_id=uid)
    try:
        assert entered.wait(5)
        detail = read(client, owner, tid)
        pid = detail["steering"]["provider_id"]
        ref, _ = _chat(client, owner, sid, pid, "synthetic supplement", monkeypatch)
        body = _body(detail, ref)
        endpoint = f"/v1/tasks/{tid}"
        baseline = len(charges)
        wrong = {**owner,"X-Fenver-Expected-Owner":"different"}
        assert client.get(endpoint,headers=wrong).status_code == 409
        assert client.post(endpoint+"/followups",headers=wrong,json=body).status_code == 409
        # Actual account and expected header are both required.
        foreign = enforced("foreign")
        assert client.get(endpoint,headers={**foreign,"X-Fenver-Expected-Owner":uid}).status_code == 409
        assert read(client, owner, tid)["steering"]["followups"] == []
        good = {**owner,"X-Fenver-Expected-Owner":uid}
        assert client.get(endpoint,headers=good).status_code == 200
        response = client.post(endpoint+"/followups",headers=good,json=body)
        assert response.status_code == 202
        assert response.json()["status"] == "recorded"
        assert client.post(endpoint+"/followups",headers=good,json=body).json()["replayed"] is True
        assert len(read(client,owner,tid)["steering"]["followups"]) == 1
        assert read(client,owner,tid)["status"] == "running"
        assert len(charges) == baseline # followup admission itself is not a paid upstream call
    finally:
        release.set()


def test_reopened_detail_keeps_unconfirmed_followup_visible_until_readback():
    run_task_js("""
const second="77777777-7777-4777-8777-777777777777", secondRequest="88888888-8888-4888-8888-888888888888";
messages.push({...messages[0],message_ref:second,content:"第二条补充"});
await load();
await center.submitTaskFollowup();
crypto.randomUUID=()=>secondRequest;
$("taskFollowupSelect").value=second;
center.chooseTaskFollowup();
API.addTaskFollowup=async(tid,owner,body)=>{writes.push([tid,owner,body]);throw Error("network")};
await center.submitTaskFollowup();
assert.match($("taskFollowupNotice").textContent,/尚未确认。只核对/);
await center.openTaskDetail(id);
assert.equal($("taskFollowupPreview").textContent,"");
assert.match($("taskFollowupNotice").textContent,/未确认.*不要重复发送/);
detail.steering.followups=[{request_id:secondRequest,message_ref:second,status:"included",replayed:false}];
await center.openTaskDetail(id,true);
assert.match($("taskFollowupNotice").textContent,/纳入一次模型输入/);
assert.equal(writes.length,2);
""")


@pytest.mark.parametrize("scenario", [
    "middle", "partial", "all", "duplicate", "wrong-request", "bad-replayed",
    "foreign", "terminal", "resolved",
])
def test_three_followup_receipts(scenario):
    run_task_js("const scenario=" + json.dumps(scenario) + ";\n" + r"""
for (const name of ["taskFollowup", "taskFollowupSend"]) {
  const classes = new Set();
  $(name).classList = {
    toggle(k,on) { if(on) classes.add(k); else classes.delete(k); },
    contains(k) { return classes.has(k); }
  };
}
const target = {origin,owner:user,id,session:sid,provider:"p",attempt};
const makeId = n => "00000000-0000-4000-8000-"+String(n).padStart(12,"0");
const entries = [1,2,3].map(n=>({target:{...target},state:"unknown",
  body:{request_id:makeId(n),message_ref:makeId(10+n)}}));
const [a,b,c] = entries;
const receipt = (entry,status="included") => ({...entry.body,status,replayed:false});
const partial = ["partial","all"].includes(scenario);
const terminal = ["terminal","resolved"].includes(scenario);
if (!partial) a.state="included";
c.state = partial ? "included" : "recorded";
const rows = [receipt(a),receipt(c,c.state)];
if (scenario==="duplicate") rows.push(receipt(b),receipt(b));
if (scenario==="wrong-request") rows.push({...receipt(b),request_id:makeId(999)});
if (scenario==="bad-replayed") rows.push({...receipt(b),replayed:"false"});
if (scenario==="foreign") {
  b.target.owner="u2";
  c.target.attempt=makeId(999);
  c.state="unknown";
  rows.pop();
}
if (terminal) {
  detail.status="completed";
  detail.steering.accepts_input=false;
}
detail.steering.followups=rows;
const intents = center.state.taskFollowupIntents;
for (const entry of entries) {
  const t = entry.target;
  intents.set(JSON.stringify([t.origin,t.owner,t.id,t.session,t.provider,t.attempt,entry.body.message_ref]),entry);
}
await center.openTaskDetail(id);
const notice = () => $("taskFollowupNotice").textContent;
assert.match(notice(),scenario==="foreign" ? /已纳入一次模型输入/ : /未确认.*不要重复发送/);
assert.equal(a.state,"included");
assert.equal(b.state,"unknown");
if (scenario==="foreign") assert.equal(c.state,"unknown");
if (terminal) {
  assert.equal($("taskFollowupLoad").disabled,true);
  assert.equal($("taskFollowupSend").classList.contains("hidden"),true);
  assert.equal($("taskFollowup").classList.contains("hidden"),false);
}
if (scenario==="all" || scenario==="resolved") {
  rows.splice(1,0,receipt(b));
  await center.openTaskDetail(id,true);
  assert.equal(b.state,"included");
  assert.match(notice(),terminal ? /已记录补充.*尚未确认任务读取/ : /已纳入一次模型输入/);
  assert.equal($("taskFollowupSend").classList.contains("hidden"),true);
}
assert.deepEqual(writes,[]);
""")


def test_three_followups_browser_terminal_readback(ui):
    from tests.test_web_task_suggestion_browser import AID, PID, SID, open_chat

    app, page, expect = ui
    refs = [f"00000000-0000-4000-8000-{n:012d}" for n in (1, 2, 3)]
    app.sessions[SID]["messages"] = [
        dict(role="user", content=f"补充 {n}", message_ref=ref, source_provider_id="fake")
        for n, ref in enumerate(refs)]
    steering = dict(session_id=SID, provider_id="fake", attempt_id=PID,
                    accepts_input=True, followups=[])
    task = dict(task_id=AID, user_id="fixture", goal="合成任务", background=True,
                status="running", stop_requested=False, steering=steering)
    app.tasks[AID] = task
    open_chat(page)
    page.locator("#navTask").click()
    notice = page.locator("#taskFollowupNotice")
    send = page.locator("#taskFollowupSend")
    load = page.locator("#taskFollowupLoad")
    receipts = []
    for n, ref in enumerate(refs):
        load.click()
        page.locator("#taskFollowupSelect").select_option(ref)
        expect(page.locator("#taskFollowupPreview")).to_have_text(f"补充 {n}")
        send.click()
        expect(notice).to_contain_text("尚未确认。只核对")
        assert len(app.writes) == n + 1
        method, path, body = app.writes[-1]
        assert (method, path, body["message_ref"]) == ("POST", f"/v1/tasks/{AID}/followups", ref)
        receipts.append(dict(request_id=body["request_id"], message_ref=ref,
                             replayed=False, status="recorded" if n == 2 else "included"))
    assert len({r["request_id"] for r in receipts}) == 3
    steering.update(accepts_input=False, followups=[receipts[0], receipts[2]])
    task.update(status="completed", final_answer="合成结果")
    page.locator("#taskRefresh").click()
    expect(page.locator("#taskSummary")).to_have_text("办完了")
    expect(notice).to_contain_text("未确认；请刷新任务状态核对。不要重复发送")
    expect(load).to_be_disabled()
    expect(send).to_be_hidden()
    steering["followups"] = receipts
    page.locator("#taskRefresh").click()
    expect(notice).to_have_text("已记录补充；尚未确认任务读取。")
    expect(send).to_be_hidden()
    assert len(app.writes) == 3
