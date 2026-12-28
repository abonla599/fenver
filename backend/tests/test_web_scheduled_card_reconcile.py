"""Real scheduled-card renderer under synthetic same-DOM idle-history appends."""
from pathlib import Path
import shutil
import subprocess

import pytest

PAGE = Path(__file__).resolve().parents[1] / "app/web/static/schedule-page.js"
HARNESS = r"""
const assert=require('node:assert/strict'),tick=()=>new Promise(r=>setImmediate(r));
const sid='session-a',owner='owner-a',origin='https://fixture.invalid';
let scope={sid,owner,origin,epoch:1,authGen:1};
const pid='baddd95d-6f64-4f7f-a142-8533abfaac10',
 aid='baddd95d-6f64-5f7f-a142-8533abfaac11',event='baddd95d-6f64-5f7f-a142-8533abfaac12';
const spec={kind:'reminder',title:'合成提醒',text:'正文',due_at:'2030-01-01T00:05:00+00:00',
 recurrence:'once',timezone:'UTC',notification_enabled:true,interval_minutes:null,max_runs:1,
 query:null,match_text:null,source:null};
const p={...spec,session_id:sid,proposal_id:pid,assistant_message_id:'assistant-id',
 status:'pending',automation_id:null,expires_at:'2030-01-01T00:04:00+00:00'};
const a={...spec,session_id:sid,automation_id:aid,status:'active',next_run_at:spec.due_at,
 confirmation_delivery:{status:'published',message_ref:'receipt'}};
const ordinary={role:'assistant',message_id:'assistant-id',message_ref:'assistant-ref',
 created_at:spec.due_at,content:'proposal fixture'};
const notice={role:'assistant',message_id:'receipt',message_ref:'receipt',
 created_at:spec.due_at,automation_id:aid,automation_event_id:event};
const appended={role:'user',message_ref:'other-ref',content:'independent synthetic message'};
class Elem {
 constructor(tag){this.tag=tag;this.children=[];this._text='';this.isConnected=true;this.attrs={};}
 appendChild(n){this.children.push(n);n.parent=this;return n}
 set textContent(v){this._text=String(v);for(const n of [...this.children])n.remove();this.children=[]}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join('')}
 setAttribute(k,v){this.attrs[k]=v}
 remove(){this.isConnected=false;for(const n of [...this.children])n.remove();
  if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this)}
 scrollIntoView(){this.scrolled=true}
 focus(){this.focused=true}
 querySelector(selector){const match=selector.match(/data-index="(\d+)"/);
  return match?this.children[Number(match[1])]:null}
}
const make=tag=>new Elem(tag), desc=n=>[n,...n.children.flatMap(desc)];
const btn=(root,label)=>desc(root).find(n=>n.tag==='button'&&n.textContent===label);
const cardNodes=root=>desc(root).filter(n=>n.className?.includes('scheduled-chat-card'));
let viewRows=[ordinary],root=make('div');root.appendChild(make('div'));
let readProps=[p],readList=[a],reads=[],writes=[],pendingConfirm=null,delayedProps=null,delayedDetail=null,failRead=false;
const API={
 automationChatProposals:async(s,u)=>{reads.push(['proposals',s,u]);
  if(failRead)throw Error('synthetic unavailable');if(delayedProps)await delayedProps;
  return {proposals:readProps}},
 automationChatList:async(s,u)=>{reads.push(['list',s,u]);return {automations:readList}},
 automationChatDetail:async(id,u)=>{reads.push(['detail',id,u]);if(delayedDetail)await delayedDetail;return a},
 automationChatConfirm:async(id,s,u,decision)=>{writes.push([id,s,u,decision]);
  if(pendingConfirm)await pendingConfirm;
  return {proposal_id:pid,status:decision==='allow'?'confirmed':'rejected',
   automation_id:decision==='allow'?aid:null,replayed:false}}
};
const current=(s,rows)=>rows===viewRows&&['sid','owner','origin','epoch','authGen'].every(k=>s[k]===scope[k]);
const cards=createScheduledChatCards({API,scopeCurrent:current,make});
const refresh=()=>cards.refresh(root,{...scope},viewRows);
const append=row=>{viewRows=viewRows.concat([row]);root.appendChild(make('div'))};
"""

SCENARIOS = {
    "append_reuses": r"""
    await refresh();const old=cardNodes(root)[0],allow=btn(old,'确认创建');
    append(appended);await refresh();
    assert.equal(cardNodes(root).length,1,'same DOM idle append duplicated task card');
    assert.equal(cardNodes(root)[0],old,'unchanged card should retain its DOM');
    allow.onclick();await tick();
    assert.deepEqual(writes,[[pid,sid,owner,'allow']]);assert.ok(old.textContent.includes('已确认创建'));
    """,
    "detail_back": r"""
    readProps=[{...p,status:'confirmed',automation_id:aid}];await refresh();
    const old=cardNodes(root)[0];btn(old,'查看定时任务').onclick();await tick();
    const n=reads.filter(r=>r[0]==='detail').length,back=btn(old,'返回相关聊天');assert.ok(back);
    append(appended);await refresh();await refresh();
    assert.equal(cardNodes(root).length,1);assert.equal(cardNodes(root)[0],old);
    assert.equal(btn(old,'返回相关聊天'),back,'expanded details were replaced');
    assert.equal(reads.filter(r=>r[0]==='detail').length,n);
    back.onclick();assert.equal(root.children[0].scrolled,true);assert.ok(btn(old,'查看定时任务'));
    assert.deepEqual(writes,[]);
    """,
    "confirmation_and_notice": r"""
    await refresh();const old=cardNodes(root)[0],allow=btn(old,'确认创建');
    let release;pendingConfirm=new Promise(r=>release=r);
    allow.onclick();await tick();assert.equal(writes.length,1);
    append(appended);await refresh();assert.equal(cardNodes(root).length,1);assert.ok(allow.disabled);
    allow.onclick();await tick();assert.equal(writes.length,1);
    release();await tick();assert.ok(old.textContent.includes('已确认创建'));
    btn(old,'查看定时任务').onclick();await tick();
    const back=btn(old,'返回相关聊天');assert.ok(back);
    readProps=[{...p,status:'confirmed',automation_id:aid}];append(notice);await refresh();
    assert.equal(cardNodes(root).length,2,'one proposal and one verified receipt card');
    assert.equal(cardNodes(root)[0],old);assert.equal(btn(old,'返回相关聊天'),back);
    assert.ok(btn(root.children[2],'查看定时任务'));assert.equal(writes.length,1);
    """,
    "changed_spec": r"""
    await refresh();const old=cardNodes(root)[0],allow=btn(old,'确认创建');
    readProps=[{...p,title:'修订后的提醒'}];append(appended);await refresh();
    assert.equal(cardNodes(root).length,1);assert.equal(old.isConnected,false);
    assert.ok(cardNodes(root)[0].textContent.includes('修订后的提醒'));
    allow.onclick();await tick();assert.equal(writes.length,0);
    """,
    "duplicate_anchor": r"""
    await refresh();const old=cardNodes(root)[0],allow=btn(old,'确认创建');
    append({...ordinary,message_id:'duplicate-ref-other-id'});
    const fresh=refresh();allow.onclick();await tick();await fresh;
    assert.equal(writes.length,0);assert.equal(cardNodes(root).length,0);
    """,
    "failed_refresh": r"""
    await refresh();const old=cardNodes(root)[0],allow=btn(old,'确认创建');
    failRead=true;append(appended);await refresh();
    assert.equal(cardNodes(root).length,0);assert.equal(old.isConnected,false);
    allow.onclick();await tick();assert.equal(writes.length,0);
    """,
    "other_owner": r"""
    readProps=[{...p,status:'confirmed',automation_id:aid}];await refresh();
    const old=cardNodes(root)[0];let release;delayedDetail=new Promise(r=>release=r);
    btn(old,'查看定时任务').onclick();await tick();
    scope={...scope,owner:'owner-b',sid:'session-b',epoch:2,authGen:2};
    viewRows=[{...ordinary,message_ref:'new-ref',message_id:'new-id'}];
    root=make('div');root.appendChild(make('div'));readProps=[];
    await refresh();release();await tick();
    assert.equal(cardNodes(root).length,0);assert.equal(old.isConnected,false);
    assert.ok(!old.textContent.includes('确认消息已写入相关聊天'));assert.deepEqual(writes,[]);
    """,
    "reset_releases_old_view": r"""
    readProps=[{...p,status:'confirmed',automation_id:aid}];await refresh();
    const old=cardNodes(root)[0];let release;delayedDetail=new Promise(r=>release=r);
    btn(old,'查看定时任务').onclick();await tick();
    cards.reset();assert.equal(cardNodes(root).length,0);assert.equal(old.isConnected,false);
    release();await tick();assert.ok(!old.textContent.includes('确认消息已写入相关聊天'));
    await refresh();assert.equal(cardNodes(root).length,1);assert.notEqual(cardNodes(root)[0],old);
    assert.deepEqual(writes,[]);
    """,
    # A pending list read begun before a durable confirmation must not reopen
    # the same explicit authorization after the valid receipt has arrived.
    "late_pending_snapshot": r"""
    await refresh();const old=cardNodes(root)[0],allow=btn(old,'确认创建');
    let finish,release;pendingConfirm=new Promise(r=>finish=r);
    allow.onclick();await tick();assert.equal(writes.length,1);
    delayedProps=new Promise(r=>release=r);append(appended);const late=refresh();
    finish();await tick();assert.ok(old.textContent.includes('已确认创建'));
    release();await late;
    assert.equal(cardNodes(root).length,1);assert.equal(cardNodes(root)[0],old);
    assert.ok(!btn(old,'确认创建'));
    allow.onclick();await tick();assert.equal(writes.length,1);
    """,
}


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_scheduled_cards_reconcile_existing_rows(tmp_path, scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    path = tmp_path / "card-fixture.cjs"
    path.write_text(PAGE.read_text(encoding="utf-8") + "\n" + HARNESS +
                    "\n(async()=>{" + SCENARIOS[scenario] + "})().catch(e=>{console.error(e);process.exitCode=1})",
                    encoding="utf-8")
    result = subprocess.run([node, str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr

def test_app_retires_cards_on_full_view_and_owner_changes_but_not_idle_append():
    app = (PAGE.parent / "app.js").read_text(encoding="utf-8")
    full = app[app.index("function renderMessages("):app.index("function emptyState(")]
    scope = app[app.index("function resetMessageScope("):app.index("function messageScope(")]
    idle = app[app.index("function appendIdleEventSuffix("):app.index("async function pollIdleEvents(")]
    assert "scheduledChatCards?.reset?.()" in full
    assert "scheduledChatCards?.reset?.()" in scope
    assert "scheduledChatCards?.reset" not in idle
    assert "scheduledChatCards.refresh(inner,scope,next)" in idle
