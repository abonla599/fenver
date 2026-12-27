"""Exercise shipped append-only event reconciliation with real receipt hashes and delayed GET."""
import json
import uuid
from pathlib import Path
from test_web_history_revision import run

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
OWNER = "account-a"
SID = "11111111-1111-4111-8111-111111111111"
TASK = "22222222-2222-4222-8222-222222222222"
AUTO = "33333333-3333-5333-8333-333333333333"
EVENT = "44444444-4444-5444-8444-444444444444"


def server_event(task=True, owner=OWNER, session=SID):
    kind, event = ("fenver-task-result", TASK) if task else ("fenver-automation", EVENT)
    ref = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps([kind, owner, session, event], ensure_ascii=False)))
    return dict(role="assistant", content="真正任务结果" if task else "自动化已确认",
                message_ref=ref, message_id=ref, created_at="2026-12-27T01:02:03.123456+00:00",
                reaction=None, **({"task_result_id": TASK} if task else {"automation_id": AUTO, "automation_event_id": EVENT}))


def harness(owner=OWNER, sid=SID):
    app = (STATIC / "app.js").read_text()
    # Actual composer scope, canonical receipt and metadata functions; synthetic DOM
    # and transport isolate race behavior from network/account credentials.
    helpers = app[app.index("const MESSAGE_REACTIONS ="):app.index("function quoteMessage(")]
    return """
const assert=require('node:assert/strict');
globalThis.crypto=require('node:crypto').webcrypto;
const owner=%s, sid=%s, task=%s, automation=%s, wrongOwner=%s, wrongSession=%s;
const pref={userId:owner,sessionId:sid};
let body={tagName:'BODY'},input={tagName:'TEXTAREA',value:'',selectionStart:0,selectionEnd:0};
const authModal={classList:{contains:()=>true}};
const suggestions={replaceChildren(){this.cleared=true;}};
const recoveryClasses=new Set(['hidden']), recoveryAttrs={}, recoveryButton={classList:{toggle:(k,v)=>v?recoveryClasses.add(k):recoveryClasses.delete(k)},setAttribute:(k,v)=>recoveryAttrs[k]=v};
const statuses=[]; const setStatus=(...args)=>statuses.push(args);
const document={visibilityState:'visible',activeElement:body,events:{},addEventListener(k,cb){this.events[k]=cb;},
 createDocumentFragment:()=>({nodes:[],appendChild(n){this.nodes.push(n);}})};
global.document=document; global.location={origin:'https://example.invalid'};
let coarse=false,layer=0,selected='',attachmentBusy=false,attachmentReady=true;
const window={innerHeight:800,visualViewport:{height:800,scale:1},events:{},addEventListener(k,cb){this.events[k]=cb;},
 matchMedia:()=>({matches:coarse}),getSelection:()=>({toString:()=>selected})};
const Layers={depth:()=>layer};
let editOpen=false, nodes=[], made=[], empty=false, renderCalls=0;
const inner={querySelectorAll:()=>nodes,querySelector:()=>empty?{remove(){empty=false;}}:null,
 appendChild(fragment){nodes.push(...fragment.nodes);host.scrollHeight+=100*fragment.nodes.length;}};
const host={scrollTop:150,scrollHeight:1000,clientHeight:400,querySelector:q=>q===' .bad' ? null :
 q==='.messages-inner'?inner:q==='.edit-box'&&editOpen?{}:null};
const $=k=>({messages:host,input,authModal,suggestions,historyConflictRecovery:recoveryButton}[k]);
const voice={armed:false,active:false},cam={scope:null,stream:null};
const pendingChatRows=()=>[],attachmentOperationsBusy=()=>attachmentBusy,attachmentDraftReady=()=>attachmentReady;
const canEditLastUser=()=>false;
const messageNode=(m,i)=>{const n={dataset:{index:String(i)},row:m,querySelector:()=>null};made.push(n);return n;};
let allowRecoveryRender=false;
const renderMessages=(recovery)=>{renderCalls++;if (!allowRecoveryRender || recovery!==true) throw Error('no history rerender');};
const renderContextRing=()=>{renderCalls++;throw Error('no provider context call')};
const state={me:{user_id:owner},messages:[],pending:[],composerAuthGeneration:0,compactingBySession:{}};
const cardRefreshes=[];
const scheduledChatCards={refresh:async (host,scope,rows)=> {
 assert.equal(host,inner);assert.equal(scope.owner,owner);assert.equal(scope.sid,sid);
 assert.equal(rows,state.messages);cardRefreshes.push(rows);
}};
let requests=[], remote, release, delayed=false;
const API={getAnswerReplacementHistory:async(opts)=>{
 requests.push(opts); if(delayed) await new Promise(r=>release=r); return remote;
}};
""" % tuple(json.dumps(x, ensure_ascii=False) for x in (owner,sid,server_event(),server_event(False),server_event(owner="other"),server_event(session="55555555-5555-4555-8555-555555555555"))) + helpers + """
const user={role:'user',content:'hello',message_ref:'user-ref',message_id:'user-id',reaction:null};
const answer={role:'assistant',content:'answer',message_ref:'answer-ref',message_id:'answer-id',reaction:null};
function setup(raw=[user,answer],revision='a'.repeat(64)) {
 state.messages=raw.map(x=>projectCanonicalWebRow(x));state.composerReady=composerScope();
 state.pending=[{id:'file',name:'test.pdf',kind:'file',size:7}];
 nodes=state.messages.map(messageNode);made=[];empty=!nodes.length;
 historyWriteReceipt=null;rememberHistoryRevision(composerScope(),state.messages,{session_id:sid,messages:raw,historyRevision:revision});
 remote={session_id:sid,messages:[...raw,task,automation],historyRevision:'b'.repeat(64)};
}
function currentRows(){return state.messages.map(m=>m.content);}
function expectUnchanged(){assert.deepEqual(currentRows(),['hello','answer']);assert.equal(made.length,0);}
"""


def execute(tmp_path, body, owner=OWNER, sid=SID):
    run(tmp_path, harness(owner, sid) + "\n(async()=>{\n" + body + "\n})().catch(e=>{console.error(e);process.exit(1)});")


def test_append_real_task_and_automation_preserving_draft_feedback_focus_and_scroll(tmp_path):
    execute(tmp_path, """
setup();
const old=state.messages.slice(), oldNodes=nodes.slice(), attachment=state.pending[0];
state.messages[1].feedback=1; // local-only feedback needn't invalidate authoritative prefix
input.value='未发送草稿'; input.selectionStart=2; input.selectionEnd=4; document.activeElement=input;
await pollIdleEvents();
assert.equal(requests.length,1);assert.equal(requests[0].expectedOwner,owner);assert.equal(requests[0].sessionId,sid);
assert.equal(state.messages.length,4);
assert.equal(state.messages[0],old[0]);assert.equal(state.messages[1],old[1]);assert.equal(state.messages[1].feedback,1);
assert.equal(nodes[0],oldNodes[0]);assert.equal(nodes[1],oldNodes[1]);
assert.equal(state.messages[2].task_result_id,task.task_result_id);
assert.equal(state.messages[3].automation_event_id,automation.automation_event_id);
assert.equal(state.messages[2].created_at,task.created_at);
assert.equal(state.pending[0],attachment);assert.equal(input.value,'未发送草稿');assert.equal(input.selectionStart,2);
assert.equal(input.selectionEnd,4);assert.equal(document.activeElement,input);assert.equal(host.scrollTop,150);
assert.equal(renderCalls,0);assert.equal(cardRefreshes.length,1);assert.equal(cardRefreshes[0],state.messages);assert.equal(historyWriteReceipt.revision,'b'.repeat(64));
await pollIdleEvents();assert.equal(state.messages.length,4);assert.equal(made.length,2);assert.equal(cardRefreshes.length,1);
""")


def test_delayed_get_rejects_session_auth_epoch_and_draft_mutation(tmp_path):
    execute(tmp_path, """
for (const mutate of [
 ()=>{pref.sessionId='other';}, ()=>{pref.userId='other';state.me={user_id:'other'};},
 ()=>{state.composerAuthGeneration++;}, ()=>{messageViewEpoch++;},
 ()=>{input.value+='new draft';}, ()=>{state.pending.push({id:'new'});},
 ()=>{state.messages[1].feedback=-1;}, ()=>{state.streaming=true;},
 ()=>{document.visibilityState='hidden';}, ()=>{location.origin='https://different.invalid';}
]) {
 setup();const before=state.messages, previous=historyWriteReceipt;delayed=true;
 const promise=pollIdleEvents();assert.equal(requests.at(-1).scopeCurrent(),true);
 const count=requests.length;await pollIdleEvents();assert.equal(requests.length,count);
 mutate();assert.equal(requests.at(-1).scopeCurrent(),false);release();await promise;
 assert.equal(state.messages,before);assert.equal(historyWriteReceipt,previous);assert.equal(made.length,0);
 pref.sessionId=sid;pref.userId=owner;state.me={user_id:owner};state.streaming=false;
 document.visibilityState='visible';location.origin='https://example.invalid';input.value='';
}
""")


def test_refuse_conflicting_prefix_ordinary_append_and_malformed_duplicate_receipts(tmp_path):
    execute(tmp_path, """
for(const change of [
 r=>[ {...r[0],content:'changed'},...r.slice(1)],
 r=>[ {...r[0],reaction:'👍'},...r.slice(1)],
 r=>[ ...r.slice(0,2),wrongOwner ],
 r=>[ ...r.slice(0,2),wrongSession ],
 r=>[ ...r.slice(0,2),{...task,role:'user'} ],
 r=>[ ...r.slice(0,2),{...task,created_at:'bad'} ],
 r=>[ ...r.slice(0,2),{...task,model:'untrusted'} ],
 r=>[ ...r.slice(0,2),{...task,automation_id:automation.automation_id} ],
 r=>[ ...r.slice(0,2),task,task ],
 r=>[ ...r.slice(0,2),{role:'assistant',content:'other device response',message_ref:'foreign-ref'} ],
 r=>r.slice(0,1)
]) {
 setup();remote.messages=change(remote.messages);const prior=historyWriteReceipt;
 await pollIdleEvents();expectUnchanged();assert.equal(historyWriteReceipt,prior);assert.equal(prior.idleConflict,true);
 const count=requests.length;await pollIdleEvents();assert.equal(requests.length,count,'conflict suspends until new canonical receipt');
}
""")


def test_gate_edit_stream_upload_keyboard_hidden_and_untrusted_history(tmp_path):
    execute(tmp_path, """
setup();
for (const [block,unblock] of [
 [()=>state.streaming=true,()=>state.streaming=false],
 [()=>state.composerPreparing={},()=>state.composerPreparing=null],
 [()=>state.controller={},()=>state.controller=null],
 [()=>attachmentBusy=true,()=>attachmentBusy=false],
 [()=>attachmentReady=false,()=>attachmentReady=true],
 [()=>editOpen=true,()=>editOpen=false],
 [()=>layer=1,()=>layer=0],
 [()=>voice.active=true,()=>voice.active=false],
 [()=>cam.scope={},()=>cam.scope=null],
 [()=>selected='selected text',()=>selected=''],
 [()=>window.visualViewport.height=400,()=>window.visualViewport.height=800],
 [()=>{coarse=true;document.activeElement=input},()=>{coarse=false;document.activeElement=body}],
 [()=>document.visibilityState='hidden',()=>document.visibilityState='visible']
]) {
 block();await pollIdleEvents();assert.equal(requests.length,0);unblock();
}
historyWriteReceipt=null;await pollIdleEvents();assert.equal(requests.length,0);
setup();state.messages[0].ref_unverified=true;await pollIdleEvents();assert.equal(requests.length,0);
""")


def test_new_empty_session_result_and_background_lifecycle(tmp_path):
    execute(tmp_path, """
setup([]);historyWriteReceipt=null;
delete remote.messages[0].created_at; // a genuine legacy event lacks time: never invent it
await pollIdleEvents();assert.equal(state.messages.length,2);assert.equal(state.messages[0].created_at,null);
assert.equal(empty,false);assert.equal(suggestions.cleared,true);
startIdleEventPolling();assert.notEqual(idleEventTimer,null);
delayed=true;remote.messages=[...remote.messages];
const promise=pollIdleEvents();const req=requests.at(-1);assert.equal(req.signal.aborted,false);
window.events.pagehide();assert.equal(req.signal.aborted,true);assert.equal(idleEventTimer,null);
release();await promise;scheduleIdleEventPoll();assert.equal(idleEventTimer,null);
window.events.pageshow();assert.notEqual(idleEventTimer,null);
document.visibilityState='hidden';document.events.visibilitychange();assert.equal(idleEventTimer,null);
""")


def test_poll_timeout_aborts_single_flight_without_retry(tmp_path):
    execute(tmp_path, """
setup();delayed=true;
const timers=new Map();let n=0;
global.setTimeout=(fn,ms)=>{timers.set(++n,{fn,ms});return n;};
global.clearTimeout=id=>timers.delete(id);
const pending=pollIdleEvents(), req=requests[0];
assert.equal(timers.size,1);const timer=[...timers.values()][0];assert.equal(timer.ms,6000);
timer.fn();assert.equal(req.signal.aborted,true);assert.equal(req.scopeCurrent(),false);
await pollIdleEvents();assert.equal(requests.length,1,'aborted fetch must settle before another poll');
release();await pending;expectUnchanged();assert.equal(idleEventFlight,null);assert.equal(timers.size,0);
""")


def test_live_read_transport_owner_bound_no_auth_heal_or_write(tmp_path):
    api = (STATIC / "api.js").read_text()
    read = api[api.index("  async function answerReplacementRead("):api.index("  /* 图片预览", api.index("  async function answerReplacementRead("))]
    run(tmp_path, """
const assert=require('node:assert/strict');
const owner=%s,sid=%s;
let current=true, status=200, historySession=sid, calls=[];
global.fetch=async(path,options)=>{calls.push([path,options]);return {status,headers:new Headers({'X-Fenver-History-Revision':'a'.repeat(64)}),
 json:async()=>({session_id:historySession,messages:[]})};};
""" % (json.dumps(OWNER), json.dumps(SID)) + read + """
(async()=>{
const controller=new AbortController(), opts={expectedOwner:owner,sessionId:sid,scopeCurrent:()=>current,signal:controller.signal};
assert.equal((await answerReplacementRead(opts,false)).historyRevision,'a'.repeat(64));
assert.equal(calls[0][0],'/v1/sessions/'+sid);assert.equal(calls[0][1].method,'GET');
assert.equal(calls[0][1].headers['X-Fenver-Expected-Owner'],owner);assert.equal(calls[0][1].cache,'no-store');
assert.equal(calls[0][1].credentials,'same-origin');assert.equal(calls[0][1].redirect,'error');
status=401;await assert.rejects(answerReplacementRead(opts,false));assert.equal(calls.length,2);
status=200;historySession='other';await assert.rejects(answerReplacementRead(opts,false));assert.equal(calls.length,3);
current=false;await assert.rejects(answerReplacementRead(opts,false));assert.equal(calls.length,3);
current=true;controller.abort();await assert.rejects(answerReplacementRead(opts,false));assert.equal(calls.length,3);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_other_client_chat_then_task_across_foreground_polls(tmp_path, client, enforced, monkeypatch):
    from contextlib import closing

    from app import main
    from app.session.session_store import SessionStore
    from tests.conftest import peer_client

    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    auth = enforced("跨端追加")
    other = enforced("隔离账户")
    sid = client.post("/v1/sessions", headers=auth).json()["session_id"]
    owner = client.get("/v1/auth/me", headers=auth).json()["user_id"]
    path = f"/v1/sessions/{sid}"
    assert store.add_message(sid, owner, "user", "old")
    with closing(peer_client(("127.0.0.1", 54322))) as web:
        def read():
            response = web.get(path, headers={**auth, "X-Fenver-Expected-Owner": owner})
            assert response.status_code == 200
            return dict(response.json(), historyRevision=response.headers["X-Fenver-History-Revision"])

        initial = read()
        ref = store.add_chat_user_message(sid, owner, "remote question", source_provider_id="synthetic")
        question = read()
        assert store.add_chat_assistant_message(sid, owner, "remote answer", str(uuid.uuid4()), user_message_ref=ref)
        assert store.publish_task_result(sid, owner, TASK, "finished")[0] == "published"
        latest = read()
        assert client.get(path, headers=auth).json()["messages"] == latest["messages"]
        assert web.get(path, headers=other).status_code == 404

    execute(tmp_path, """
const [initial,question,latest] = %s;
setup(initial.messages,initial.historyRevision);
const attachment=state.pending[0];
input.value='local only';
const read=API.getAnswerReplacementHistory;
API.getAnswerReplacementHistory=async()=>{throw Error('offline')};
await pollIdleEvents();
assert.deepEqual(currentRows(),['old']);
assert.equal(historyWriteReceipt.revision,initial.historyRevision);
API.getAnswerReplacementHistory=read;
remote=question;
await pollIdleEvents();
assert.deepEqual(currentRows(),['old','remote question']);
remote=latest;
await pollIdleEvents();
await pollIdleEvents();
assert.deepEqual(currentRows(),['old','remote question','remote answer','finished']);
assert.equal(state.messages.at(-1).task_result_id,task.task_result_id);
assert.equal(historyWriteReceipt.revision,latest.historyRevision);
assert.equal(input.value,'local only');assert.equal(state.pending[0],attachment);
assert.equal(nodes.length,4);
setup(initial.messages,initial.historyRevision);remote=latest;
await pollIdleEvents(); // a single read after both appends
assert.deepEqual(currentRows(),['old','remote question','remote answer','finished']);
// A delayed read must not replace a newer view, even on the same route.
setup(initial.messages,initial.historyRevision);
delayed=true;
const pending=pollIdleEvents();
setup(latest.messages,latest.historyRevision);
remote=question;
release();await pending;
assert.equal(historyWriteReceipt.revision,latest.historyRevision);
assert.equal(historyWriteReceipt.idleConflict,undefined);
assert.deepEqual(currentRows(),['old','remote question','remote answer','finished']);
setup(initial.messages,initial.historyRevision);
remote=latest;
const switched=pollIdleEvents();
pref.userId='other';state.me={user_id:'other'};
release();await switched;
assert.deepEqual(currentRows(),['old']);
assert.equal(made.length,0);
""" % json.dumps([initial, question, latest]), owner, sid)


def test_known_idle_conflict_cannot_authorize_writes(tmp_path):
    execute(tmp_path, """
setup(); input.value='synthetic draft'; const attach=state.pending[0];
remote.messages=[{...remote.messages[0],content:'remote edit'},...remote.messages.slice(1)];
await pollIdleEvents(); expectUnchanged(); assert.equal(historyWriteReceipt.idleConflict,true);
assert.equal(input.value,'synthetic draft'); assert.equal(state.pending[0],attach);
assert.equal(confirmedHistoryRevision(messageScope(),state.messages),null,'known conflict cannot offer old revision');
""")


def test_explicit_recovery_is_read_only_preserves_draft_and_rejects_bad_or_late_reads(tmp_path):
    execute(tmp_path, """
setup(); input.value='未发送草稿'; input.selectionStart=1;input.selectionEnd=3;
const attach=state.pending[0], old=state.messages;
remote.messages=[{...remote.messages[0],content:'remote edit'},...remote.messages.slice(1)];
await pollIdleEvents(); assert.equal(recoveryClasses.has('hidden'),false); assert(!requireConfirmedHistory());
assert.equal(requests.length,1); assert.equal(renderCalls,0);
const good=remote;
for (const bad of [
 {...good,session_id:'other'}, {...good,historyRevision:'bad'},
 {...good,historyRevision:'a'.repeat(64)}, {...good,messages:[...good.messages,wrongOwner]},
 {...good,messages:[{...good.messages[0],created_at:'not a date'},...good.messages.slice(1)]},
 {...good,messages:[...good.messages,{...task}]}
]) {
 remote=bad;assert.equal(await refreshKnownHistoryConflict(),false);
 assert.equal(state.messages,old);assert.equal(historyWriteReceipt.idleConflict,true);
 assert.equal(input.value,'未发送草稿');assert.equal(state.pending[0],attach);
 assert.equal(recoveryClasses.has('hidden'),false);assert.equal(renderCalls,0);
}
remote=good;delayed=true;const pending=refreshKnownHistoryConflict();
assert.equal(recoveryAttrs['aria-disabled'],'true');
assert.equal(await refreshKnownHistoryConflict(),false,'duplicate click must not fetch');
input.value+='new';release();await pending;assert.equal(state.messages,old);
assert.equal(historyWriteReceipt.idleConflict,true);assert.equal(state.pending[0],attach);
assert.equal(input.value,'未发送草稿new');
delayed=false;allowRecoveryRender=true;
assert.equal(await refreshKnownHistoryConflict(),true);
assert.equal(state.pending[0],attach);assert.equal(input.value,'未发送草稿new');
assert.equal(input.selectionStart,1);assert.equal(input.selectionEnd,3);
assert.equal(host.scrollTop,150);assert.equal(renderCalls,1);
assert.deepEqual(currentRows(),['remote edit','answer',task.content,automation.content]);
assert.equal(recoveryClasses.has('hidden'),true);assert.equal(historyWriteReceipt.idleConflict,undefined);
assert.equal(confirmedHistoryRevision(messageScope(),state.messages),'b'.repeat(64));
assert.equal(await refreshKnownHistoryConflict(),false);
""")


def test_explicit_recovery_rejects_active_work_and_stale_owner(tmp_path):
    execute(tmp_path, """
setup(); remote.messages=[{...remote.messages[0],content:'remote edit'},...remote.messages.slice(1)];
await pollIdleEvents(); const before=state.messages, oldReceipt=historyWriteReceipt;
for (const [block,unblock] of [
 [()=>state.streaming=true,()=>state.streaming=false],
 [()=>attachmentBusy=true,()=>attachmentBusy=false],
 [()=>editOpen=true,()=>editOpen=false],
 [()=>layer=1,()=>layer=0],
]) {
 block();assert.equal(await refreshKnownHistoryConflict(),false);unblock();
}
assert.equal(requests.length,1);
delayed=true; const pending=refreshKnownHistoryConflict();
pref.userId='other'; state.me={user_id:'other'};release();await pending;
assert.equal(state.messages,before);assert.equal(historyWriteReceipt,oldReceipt);
assert.equal(recoveryClasses.has('hidden'),true);assert.equal(renderCalls,0);
""")
