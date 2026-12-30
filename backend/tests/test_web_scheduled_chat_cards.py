"""Real Web card source and protected scheduled API; synthetic fixtures only."""
from pathlib import Path
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
import uuid

import pytest
from tests.test_web_task_suggestion_browser import product_browser, ui
from tests.test_scheduled_recurrence import PLAN_TIME_CASES
from app import main
from app.core import scheduled_actions as sa
from app.session.session_store import SessionStore

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "backend/app/web/static/schedule-page.js"
API = ROOT / "backend/app/web/static/api.js"


def run_node(tmp_path, source, program):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    script = tmp_path / "fixture.js"
    script.write_text(source + "\n" + program)
    result = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr


HARNESS = r"""
const assert = require("node:assert/strict");
const tick = ()=>new Promise(resolve=>setImmediate(resolve));
const sid="a", owner="synthetic", scope={sid,owner,origin:"https://fixture.invalid",epoch:1,authGen:1};
const pid="baddd95d-6f64-4f7f-a142-8533abfaac10";
const aid="baddd95d-6f64-5f7f-a142-8533abfaac11";
const event="baddd95d-6f64-5f7f-a142-8533abfaac12";
const spec={kind:"reminder",title:"<script>测试",text:"正文",due_at:"2030-01-01T00:05:00+00:00",
 recurrence:"once",timezone:"UTC",notification_enabled:true,interval_minutes:null,max_runs:1,
 query:null,match_text:null,source:null};
const p={...spec,session_id:sid,proposal_id:pid,assistant_message_id:"assistant-id",status:"pending",
 automation_id:null,expires_at:"2030-01-01T00:04:00+00:00"};
const a={...spec,session_id:sid,automation_id:aid,status:"active",next_run_at:spec.due_at,
 confirmation_delivery:{status:"published",message_ref:"receipt"}};
const ordinary={role:"assistant",message_id:"assistant-id",message_ref:"assistant-ref",created_at:spec.due_at,content:"fake proposal"};
const notice={role:"assistant",message_id:"receipt",message_ref:"receipt",created_at:spec.due_at,
 automation_id:aid,automation_event_id:event};
class Elem {
 constructor(tag){this.tag=tag;this.children=[];this._text="";this.isConnected=true;this.attrs={};}
 appendChild(n){this.children.push(n);n.parent=this;return n}
 set textContent(v){this._text=String(v);this.children.forEach(n=>n.remove());this.children=[]}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join("")}
 setAttribute(k,v){this.attrs[k]=v}
 remove(){this.isConnected=false;for(const n of [...this.children]) n.remove();
  if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this)}
 scrollIntoView(){this.scrolled=true}
 querySelector(selector){const match=selector.match(/data-index="(\d+)"/);return match ? this.children[Number(match[1])] : null;}
}
const make = tag=>new Elem(tag);
const mount=rows=>{const inner=make("div");rows.forEach(()=>inner.appendChild(make("div")));return inner};
function descendants(node){return [node,...node.children.flatMap(descendants)]}
function btn(root,label){return descendants(root).find(n=>n.tag==="button"&&n.textContent===label)}
let current=true,readProps=[p],readList=[a],reads=[],writes=[],pendingConfirm=null,badReceipt=false;
const API={
 automationChatProposals:async(s,u)=>{reads.push(["proposals",s,u]);return {proposals:readProps}},
 automationChatList:async(s,u)=>{reads.push(["list",s,u]);return {automations:readList}},
 automationChatDetail:async(id,u)=>{reads.push(["detail",id,u]);return a},
 automationChatConfirm:async(id,s,u,decision)=>{
  writes.push([id,s,u,decision]);
  if(pendingConfirm) await pendingConfirm;
  if(badReceipt) return {proposal_id:"wrong",status:"confirmed",automation_id:aid,replayed:false};
  return {proposal_id:pid,status:decision==="allow"?"confirmed":"rejected",
    automation_id:decision==="allow"?aid:null,replayed:false};
 }
};
const cards=createScheduledChatCards({API,scopeCurrent:(s,r)=>current&&s===scope,make});
"""


def test_reminder_card_uses_plan_zone_for_server_occurrence(tmp_path, monkeypatch):
    from app.core.scheduled_recurrence import next_due

    monkeypatch.setenv("TZ", "America/Los_Angeles")
    anchor = datetime.fromisoformat("2032-01-31T00:05:00+08:00")
    following = next_due(anchor, "monthly", "Asia/Shanghai", None, anchor)
    test_real_scheduled_card_source(tmp_path, f"""
    Object.assign(a, {{timezone:"Asia/Shanghai",recurrence:"monthly",max_runs:4,
      due_at:"{sa._iso(anchor)}",next_run_at:"{sa._iso(following)}"}});
    const rows=[notice],root=mount(rows);
    async function openDetail() {{
      await cards.refresh(root,scope,rows);
      btn(root,"查看定时任务").onclick();await tick();
      return root.textContent;
    }}
    const shown=await openDetail();
    assert.ok(shown.includes("首轮：2032-01-31 00:05:00 GMT+08:00（Asia/Shanghai）"),shown);
    assert.ok(shown.includes("下次运行：2032-02-29 00:05:00 GMT+08:00（Asia/Shanghai）"),shown);
    Object.assign(a,{{status:"cancelled",next_run_at:null}});
    const cancelled=await openDetail();
    assert.ok(cancelled.includes("无下次运行时间") && !cancelled.includes("2032-02-29"));
    assert.deepEqual(writes,[]);
    """)


@pytest.mark.parametrize("scenario", [
    # Read-only and no inference from model text; exact manual click creates once.
    r"""
    const rows=[ordinary], root=mount(rows);await cards.refresh(root,scope,rows);
    assert.deepEqual(writes,[]); assert.ok(root.textContent.includes("<script>测试"));
    assert.ok(btn(root,"确认创建"));
    let resolve;pendingConfirm=new Promise(r=>resolve=r);
    btn(root,"确认创建").onclick();await tick();
    btn(root,"确认创建").onclick();await tick();
    assert.deepEqual(writes,[[pid,sid,owner,"allow"]]);
    assert.ok(!root.textContent.includes("已确认创建"));
    resolve();await tick();
    assert.ok(root.textContent.includes("已确认创建"));
    btn(root,"查看定时任务").onclick();await tick();
    assert.ok(root.textContent.includes("已开启"));
    assert.ok(root.textContent.includes("确认消息已写入相关聊天"));
    btn(root,"返回相关聊天").onclick();
    assert.equal(root.children[0].scrolled,true);
    assert.ok(btn(root,"查看定时任务"));
    """,
    # Stale view while confirm preflight returns, no paid/mutation request.
    r"""
    const rows=[ordinary],root=mount(rows);await cards.refresh(root,scope,rows);
    btn(root,"确认创建").onclick();current=false;await tick();
    assert.deepEqual(writes,[]);assert.ok(!root.textContent.includes("已确认创建"));
    """,
    # Stale view after actual approval, no success projected into next chat.
    r"""
    const rows=[ordinary],root=mount(rows);await cards.refresh(root,scope,rows);
    let resolve;pendingConfirm=new Promise(r=>resolve=r);btn(root,"确认创建").onclick();await tick();
    assert.equal(writes.length,1);current=false;resolve();await tick();
    assert.ok(!root.textContent.includes("已确认创建"));
    """,
    # Unconfirmed/bad receipt cannot show success; no auto-retry.
    r"""
    const rows=[ordinary],root=mount(rows);await cards.refresh(root,scope,rows);
    badReceipt=true;btn(root,"确认创建").onclick();await tick();
    assert.equal(writes.length,1);assert.ok(!root.textContent.includes("已确认创建"));
    assert.ok(root.textContent.includes("确认结果未核对"));assert.ok(!btn(root,"查看定时任务"));
    """,
    # The real displayed spec is rechecked before dispatch; changed values blocked.
    r"""
    const rows=[ordinary],root=mount(rows);await cards.refresh(root,scope,rows);
    readProps=[{...p,title:"changed"}];btn(root,"确认创建").onclick();await tick();
    assert.equal(writes.length,0);assert.ok(root.textContent.includes("确认结果未核对"));
    """,
    # Invalid/cross-session proposal, duplicate/forged message, nonexistent server proposal.
    r"""
    for(const [props,rows] of [
      [[{...p,session_id:"other"}],[ordinary]],[[p,p],[ordinary]],
      [[p],[ordinary,{...ordinary,message_ref:"different"}]],
      [[p],[{...ordinary,created_at:null}]], [[],[ordinary]],
      [[{...p,max_runs:100}],[ordinary]], [[{...p,status:"confirmed",automation_id:null}],[ordinary]]
    ]){readProps=props;const root=mount(rows);await cards.refresh(root,scope,rows);
      assert.equal(btn(root,"确认创建"),undefined);assert.equal(btn(root,"查看定时任务"),undefined)}
    assert.deepEqual(writes,[]);
    """,
    # Only server-confirmed notification ref gets a detail button, not run results.
    r"""
    const run={...notice,message_ref:"run",message_id:"run"};
    const rows=[notice,run],root=mount(rows);await cards.refresh(root,scope,rows);
    assert.ok(btn(root.children[0],"查看定时任务"));assert.ok(!btn(root.children[1],"查看定时任务"));
    btn(root.children[0],"查看定时任务").onclick();await tick();
    assert.ok(root.children[0].textContent.includes("确认消息已写入相关聊天"));
    assert.deepEqual(writes,[]);
    """,
    # Reject exact decision only, not create.
    r"""
    const rows=[ordinary],root=mount(rows);await cards.refresh(root,scope,rows);
    btn(root,"拒绝").onclick();await tick();
    assert.deepEqual(writes,[[pid,sid,owner,"reject"]]);assert.ok(root.textContent.includes("已拒绝"));
    assert.ok(!btn(root,"查看定时任务"));
    """
])
def test_real_scheduled_card_source(tmp_path, scenario):
    run_node(tmp_path, PAGE.read_text(), HARNESS + "\n(async()=>{" + scenario +
             "})().catch(e=>{console.error(e);process.exitCode=1})")


def test_scheduled_transport_owner_header_never_auto_heals(tmp_path):
    run_node(tmp_path, API.read_text(), r"""
const assert=require("node:assert/strict"), calls=[];
const pid="baddd95d-6f64-4f7f-a142-8533abfaac10", aid="baddd95d-6f64-5f7f-a142-8533abfaac11";
let status=401, cache="no-store";
global.fetch=async(path,init)=>{calls.push([path,init]);return new Response(JSON.stringify({detail:"fixture"}),{
 status, headers:{"Content-Type":"application/json","Cache-Control":cache}})};
(async()=>{
 for(const code of [401,428,409]){
  status=code;
  for(const call of [
   ()=>API.automationChatProposals("s","a"),()=>API.automationChatList("s","a"),
   ()=>API.automationChatDetail(aid,"a"),()=>API.automationChatConfirm(pid,"s","a","allow")
  ]){const n=calls.length;await assert.rejects(call());assert.equal(calls.length,n+1);
    assert.equal(calls[n][1].headers["X-Fenver-Expected-Owner"],"a");
    assert.equal(calls[n][1].redirect,"error");assert.equal(calls[n][1].cache,"no-store")}
 }
 const body=JSON.parse(calls.at(-1)[1].body);
 assert.deepEqual(body,{expected_user_id:"a",session_id:"s",decision:"allow"});
 status=200;cache="public";await assert.rejects(API.automationChatDetail(aid,"a"));
 cache="no-store";assert.deepEqual(await API.automationChatDetail(aid,"a"),{detail:"fixture"});
 await assert.rejects(API.automationChatConfirm(pid,"s","a","allow")); // exact 202 only
 const n=calls.length;await assert.rejects(API.automationChatList("s",undefined));assert.equal(calls.length,n);
})().catch(e=>{console.error(e);process.exitCode=1})
""")


def test_scheduled_reads_reject_changed_cookie_before_projection(client, enforced, monkeypatch, tmp_path):
    owner, other = enforced("网页计划属主"), enforced("网页计划旁人")
    owner_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    other_id = client.get("/v1/auth/me", headers=other).json()["user_id"]
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)
    actions = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=lambda: now)
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: actions)
    monkeypatch.setattr(main, "sessions_store", sessions)
    sid = sessions.create("model", owner_id)["session_id"]
    proposal = actions.propose(owner_id, sid, str(uuid.uuid4()), {
        "kind":"reminder","title":"合成计划","text":"合成提醒","due_at":(now+timedelta(minutes=5)).isoformat()
    })
    pid = proposal["proposal_id"]
    path = f"/v1/automations/proposals/{pid}/confirm"
    decision = {"expected_user_id":owner_id,"session_id":sid,"decision":"allow"}
    assert client.post(path, headers=other, json=decision).status_code == 409
    assert client.post(path, headers={**owner,"X-Fenver-Expected-Owner":other_id}, json=decision).status_code == 409
    duplicate = list(owner.items()) + [("X-Fenver-Expected-Owner",owner_id)]*2
    assert client.post(path,headers=duplicate,json=decision).status_code == 409
    assert actions.actions(owner_id,sid) == []
    accepted = client.post(path, headers=owner, json=decision)
    assert accepted.status_code == 202
    aid = accepted.json()["automation_id"]
    assert client.post(path,headers=owner,json=decision).json()["replayed"]
    good = {**owner,"X-Fenver-Expected-Owner":owner_id}
    wrong = {**owner,"X-Fenver-Expected-Owner":other_id}
    for route in (f"/v1/automations/proposals?session_id={sid}",f"/v1/automations?session_id={sid}",f"/v1/automations/{aid}"):
        assert client.get(route,headers=wrong).status_code == 409
        dup = list(owner.items()) + [("X-Fenver-Expected-Owner",owner_id)]*2
        assert client.get(route,headers=dup).status_code == 409
        res = client.get(route,headers=good)
        assert res.status_code == 200 and res.headers["Cache-Control"] == "no-store"
        assert client.get(route,headers=owner).status_code == 200 # legacy
    assert len(actions.actions(owner_id,sid)) == 1
    assert actions.actions(owner_id,sid)[0]["runs_started"] == 0


@pytest.mark.parametrize("host", ["America/Los_Angeles", "Asia/Shanghai", "Pacific/Auckland"])
@pytest.mark.parametrize("case", PLAN_TIME_CASES, ids=lambda case: case[0])
def test_plan_card_ignores_host_zone(tmp_path, monkeypatch, host, case):
    monkeypatch.setenv("TZ", host)
    test_real_scheduled_card_source(tmp_path, f"""
    const [,timezone,recurrence,interval_minutes,due_at,next_run_at,first,second]={json.dumps(case)};
    Object.assign(a,{{timezone,recurrence,interval_minutes,due_at,next_run_at,max_runs:4}});
    const rows=[notice],root=mount(rows);
    await cards.refresh(root,scope,rows);
    btn(root,"查看定时任务").onclick();await tick();
    const shown=root.textContent;
    assert.ok(shown.includes("首轮："+first+"（"+timezone+"）"),shown);
    assert.ok(shown.includes("下次运行："+second+"（"+timezone+"）"),shown);
    assert.deepEqual(writes,[]);
    """)


@pytest.mark.parametrize("ui", [dict(timezone_id="America/Los_Angeles")], indirect=True)
@pytest.mark.parametrize("case", PLAN_TIME_CASES, ids=lambda case: case[0])
def test_plan_card_browser_offsets(ui, case):
    from tests.test_web_task_suggestion_browser import AID, MID, ORIGIN, PID, SID, open_chat

    app, page, expect = ui
    app.history()
    _, zone, rule, interval, start, following, first, second = case
    plan = dict(kind="reminder", title="合成计划", text="复习", recurrence=rule,
                interval_minutes=interval, timezone=zone, due_at=start, max_runs=4,
                notification_enabled=True, session_id=SID, automation_id=AID)
    app.proposal = dict(plan, proposal_id=PID, assistant_message_id=MID, status="confirmed",
                        expires_at="2026-12-31T00:00:00Z")
    detail = dict(plan, status="active", next_run_at=following)
    page.route(f"{ORIGIN}/v1/automations/{AID}", lambda route: route.fulfill(
        headers={"Cache-Control": "no-store"}, json=detail)
        if route.request.method == "GET" else route.fallback())
    open_chat(page)
    card = page.locator("#messages .scheduled-chat-card")
    card.get_by_role("button", name="查看定时任务").click()
    for label in (f"首轮：{first}（{zone}）", f"下次运行：{second}（{zone}）"):
        expect(card.get_by_text(label, exact=True)).to_be_visible()
    assert not app.writes
