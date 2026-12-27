"""Real Web source with synthetic browser/API boundaries; no external network."""
import subprocess
from pathlib import Path
import shutil

import pytest

from app import main
from tests.test_message_actions import sessions  # noqa: F401
from tests.test_v025_stream_cancel_contract import real_stream, _chunk, _usage_chunk  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "backend/app/web/static/app.js").read_text()


def extract(name, source=JS):
    import re
    found = re.search(r"(?m)^(?:async )?function " + name + r"\(", source)
    assert found, name
    end = source.index("\n}", found.start()) + 2
    return source[found.start():end]


FUNCS = ["composerScope","sameComposerRoute","sameComposerScope","composerDraftKey",
         "stashComposerDraft","restoreComposerText","markComposerReady","retireComposerRoute",
         "invalidateComposerAuth","resetMessageScope","messageScope","sameMessageScope",
         "hasUnconfirmedReply","hasUnsafeHistory","requireConfirmedHistory",
         "ensureSession","switchSession","newChat","send","sendComposerIntent","restoreQueuedIntent"]

HARNESS = r"""
const assert=require('node:assert/strict');
const location={origin:"https://test.invalid"};
const pref={sessionId:"A",userId:"owner-A",provider:"model"};
const state={me:{user_id:pref.userId},messages:[{role:"user",content:"A secret"}],
             pending:[{id:"Afile"}],sessions:[{session_id:"A"},{session_id:"B"}],
             providers:[{}],streaming:false};
let messageViewEpoch=0,historyWriteReceipt=null,replyDraft=null;
const composerTextDrafts=new Map();
const nodes={input:{value:"A draft",focus(){}},attRow:{innerHTML:""}};
const $=id=>nodes[id]||={classList:{add(){},remove(){}},innerHTML:""};
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve}};
let get=deferred(),create=deferred(),models=deferred(), calls=[], getRequested=[];
const API={getSession:(sid,owner)=>{getRequested.push([sid,owner]);return get.promise},
  createSession:(model,owner)=>{calls.push(["create",owner]);return create.promise}};
const autosize=()=>{},updateSendEnabled=()=>{}, renderMessages=()=>{},renderSessions=()=>{},
 renderQueueStrip=()=>{},syncPersonaChip=()=>{},setStatus=()=>{},needsAuth=()=>false,
 closeMessageMenu=()=>{},releaseRegeneration=()=>{},clearReplyDraft=()=>{replyDraft=null},
 projectCanonicalWebRow=m=>m,rememberHistoryRevision=()=>{},hydrateImageUrls=async()=>{},
 currentProvider=()=>state.providers.length?{name:"model"}:null, isAdmin=()=>false,
 clearPending=()=>{state.pending=[]},openSettings=()=>{},loadSessions=async()=>{},
 loadModels=async()=>{await models.promise;state.providers=[{}]},
 streamInto=async()=>{calls.push(["send",pref.userId,pref.sessionId,state.messages.map(m=>m.content),
   state.messages.at(-1).attachments])};
const retireAttachmentOperations=()=>{},retireVoiceOperations=()=>{},attachmentOperationsBusy=()=>false;
const attachmentsByKey=new Map();
const stashAttachmentDraft=scope=>{attachmentsByKey.set(JSON.stringify(scope),state.pending.slice());state.pending=[]};
const restoreAttachmentDraft=()=>{},migrateAttachmentDraft=()=>{};
const clearAttachmentDrafts=()=>{state.pending=[];attachmentsByKey.clear()};
const resetQueuesForIdentity=()=>{},clearQueue=()=>{};
const putBackQueueItem=(sid,item)=>calls.push(["restore",sid,item.id]);
const ready=()=>{state.composerReady=composerScope();state.composerAuthBlocked=false};
const tick=()=>new Promise(r=>setImmediate(r));
"""


@pytest.mark.parametrize("mutation", [False, True])
def test_route_loading_owner_change_and_immutable_send(tmp_path, mutation):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    source=JS
    if mutation:
        cut='return sameComposerRoute(scope) && !state.composerAuthBlocked'
        assert cut in source
        source=source.replace(cut,'return !!scope && !state.composerAuthBlocked',1)
        cut='!state.composerCreate && !!state.composerReady &&\n    sameMessageScope(state.composerReady) && state.composerReady.origin === scope.origin &&\n    state.composerReady.authGen === scope.authGen'
        assert cut in source
        source=source.replace(cut,'true',1)
    actual="\n".join(extract(n,source) for n in FUNCS)
    program=HARNESS+actual+r"""
(async()=>{
  ready();
  const switching=switchSession("B");
  assert.deepEqual(state.messages,[]);
  assert.deepEqual(state.pending,[]);
  assert.equal($("input").value,"");
  assert.equal(await send("must not dispatch while B loading"),false);
  assert.deepEqual(calls,[]);
  get.resolve({session_id:"B",messages:[{role:"user",content:"B history"}]});await switching;
  assert.deepEqual(getRequested,[["B","owner-A"]]);
  $("input").value="B draft";
  get=deferred();
  const back=switchSession("A");
  assert.equal($("input").value,"A draft");
  get.resolve({session_id:"A",messages:[{role:"user",content:"A history"}]});await back;
  // First outbound intercept while loadModels awaits; account changes, then old continuation.
  state.providers=[];const outgoing=send("A unsent secret");await tick();
  pref.userId="owner-B";pref.sessionId="B";state.me={user_id:pref.userId};
  messageViewEpoch++;state.messages=[];$("input").value="B typed";
  // Another tab or login may already have marked B ready.
  ready();models.resolve();assert.equal(await outgoing,false);
  assert.equal($("input").value,"B typed");assert.deepEqual(calls,[]);
  // Sent queued intent must not overwrite another unsent attachment or draft.
  state.providers=[{}];state.pending=[{id:"B unsent"}];
  const item={attachments:[{id:"B queued"}]};
  state.pendingDispatch={route:composerScope(),item};
  await sendComposerIntent("queued",item);
  assert.equal(calls.length,1);
  assert.equal(calls[0][4][0].id,"B queued");
  assert.equal(state.pending[0].id,"B unsent");
  assert.equal($("input").value,"B typed");
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    path=tmp_path/"scope.js";path.write_text(program)
    result=subprocess.run(["node",str(path)],capture_output=True,text=True,timeout=10)
    if mutation:
        assert result.returncode != 0 and "AssertionError" in result.stderr
    else:
        assert result.returncode == 0, result.stderr


def test_late_create_never_retargets_and_double_submit_once(tmp_path):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    actual="\n".join(extract(n) for n in FUNCS)
    program=HARNESS+actual+r"""
(async()=>{
  pref.sessionId="";state.messages=[];state.pending=[];ready();
  $("input").value="old draft";
  const creating=send("old draft");await tick();
  assert.deepEqual(calls,[["create","owner-A"]]);
  assert.equal(await send("duplicate"),false);
  pref.sessionId="B";pref.userId="owner-B";state.me={user_id:pref.userId};messageViewEpoch++;
  $("input").value="new draft";state.composerPreparing=null;state.composerCreate=null;ready();
  create.resolve({session_id:"orphan-A"});assert.equal(await creating,false);
  assert.equal(pref.sessionId,"B");assert.equal($("input").value,"new draft");
  assert.deepEqual(calls,[["create","owner-A"]]);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    path=tmp_path/"create.js";path.write_text(program)
    result=subprocess.run(["node",str(path)],capture_output=True,text=True,timeout=10)
    assert result.returncode == 0,result.stderr


def test_owner_fence_creates_reads_streams_and_summaries_only_under_correct_owner(client,enforced,sessions,monkeypatch):
    a,b=enforced("scope甲"),enforced("scope乙")
    oid=client.get("/v1/auth/me",headers=a).json()["user_id"]
    bid=client.get("/v1/auth/me",headers=b).json()["user_id"]
    own={**a,"X-Fenver-Expected-Owner":oid}
    wrong={**b,"X-Fenver-Expected-Owner":oid}
    sid=client.post("/v1/sessions",headers=own).json()["session_id"]
    other=client.post("/v1/sessions",headers=b).json()["session_id"]  # legacy absent header
    assert client.get(f"/v1/sessions/{sid}",headers=own).status_code==200
    assert client.get(f"/v1/sessions/{other}",headers=b).status_code==200
    assert client.get(f"/v1/sessions/{other}",headers=wrong).status_code==409
    assert client.get("/v1/sessions",headers=wrong).status_code==409
    assert client.get("/v1/sessions",headers=own).status_code==200
    before=sessions.list_summaries(bid)
    assert client.post("/v1/sessions",headers=wrong).status_code==409
    assert sessions.list_summaries(bid)==before
    calls=[]
    monkeypatch.setattr(main,"_throttle_chat",lambda *a: calls.append("paid"))
    monkeypatch.setattr(main,"_prepare_chat",lambda *a: calls.append("prepare"))
    body={"session_id":other,"provider":"fake-model","messages":[{"role":"user","content":"secret"}]}
    assert client.post("/v1/chat/stream",headers=wrong,json=body).status_code==409
    assert client.post("/v1/chat/summarize",headers=wrong,json=body).status_code==409
    assert client.post("/v1/chat/stream",headers={**wrong,"Last-Event-ID":"bad:1"},json=body).status_code==409
    assert not calls and not sessions.get(other,bid)["messages"]


def test_expected_owner_duplicate_header_fails_before_storage_and_paid_call(client,enforced,sessions,monkeypatch):
    a=enforced("scope duplicate")
    oid=client.get("/v1/auth/me",headers=a).json()["user_id"]
    sid=client.post("/v1/sessions",headers=a).json()["session_id"]
    duplicate=[*a.items(),("X-Fenver-Expected-Owner",oid),("X-Fenver-Expected-Owner",oid)]
    before=sessions.list_summaries(oid)
    assert client.post("/v1/sessions",headers=duplicate).status_code==409
    assert client.get("/v1/sessions",headers=duplicate).status_code==409
    assert client.get(f"/v1/sessions/{sid}",headers=duplicate).status_code==409
    calls=[]
    monkeypatch.setattr(main,"_throttle_chat",lambda *a:calls.append("paid"))
    body={"session_id":sid,"provider":"fake-model","messages":[{"role":"user","content":"secret"}]}
    assert client.post("/v1/chat/stream",headers=duplicate,json=body).status_code==409
    assert client.post("/v1/chat/summarize",headers=duplicate,json=body).status_code==409
    assert not calls and before==sessions.list_summaries(oid) and not sessions.get(sid,oid)["messages"]


def test_correct_owner_stream_still_runs_once(client,enforced,sessions,real_stream,monkeypatch):
    a=enforced("scope positive")
    oid=client.get("/v1/auth/me",headers=a).json()["user_id"]
    headers={**a,"X-Fenver-Expected-Owner":oid}
    sid=client.post("/v1/sessions",headers=headers).json()["session_id"]
    monkeypatch.setattr(main,"USE_PIPELINE",False)
    calls=real_stream([[_chunk("ok"),_usage_chunk()]])
    response=client.post("/v1/chat/stream",headers=headers,json={"session_id":sid,"provider":"fake-model",
        "messages":[{"role":"user","content":"hello"}]})
    assert response.status_code==200 and len(calls.calls)==1
    assert [r["content"] for r in sessions.get(sid,oid)["messages"]]==["hello","ok"]


def test_scoped_web_transport_never_auth_heals_or_replays_original_paid_request(tmp_path):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    api=(ROOT / "backend/app/web/static/api.js").read_text()
    program=api+r"""
const assert=require('node:assert/strict');
const calls=[];
let status=401;
global.fetch=async(path,init)=>{
  calls.push([path,init]);
  return new Response(JSON.stringify({detail:"wrong owner"}),{status,headers:{"Content-Type":"application/json"}});
};
(async()=>{
  for(const code of [401,428,409]){
    status=code;
    for(const call of [
      ()=>API.createSession("provider","owner-a"),
      ()=>API.listSessions("owner-a"),
      ()=>API.getSession("session","owner-a"),
      ()=>API.summarize({model:"provider",messages:[{role:"user",content:"secret"}]},"owner-a"),
      ()=>API.streamChat({sessionId:"session",expectedOwner:"owner-a",scopeCurrent:()=>true,
                         messages:[{role:"user",content:"secret"}]},()=>{})
    ]){
      const n=calls.length;
      await assert.rejects(call());
      assert.equal(calls.length,n+1,"no auto auth healing/replay");
      const [path,init]=calls[n];
      assert.equal(init.headers["X-Fenver-Expected-Owner"],"owner-a");
      assert.equal(init.redirect,"error");
      assert.ok(!path.includes("/v1/auth/"));
    }
  }
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    path=tmp_path/"api.js";path.write_text(program)
    result=subprocess.run(["node",str(path)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr


def test_same_owner_reauthentication_never_restores_old_pending_queue(tmp_path):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    actual="\n".join(extract(n) for n in FUNCS)
    program=HARNESS+actual+r"""
ready();
const scope=composerScope(), pending={id:"old-queue"};
restoreQueuedIntent(scope,pending,"same auth");
assert.deepEqual(calls,[["restore","A","old-queue"]]);
state.composerAuthGeneration=scope.authGen+1;messageViewEpoch++;
ready();restoreQueuedIntent(scope,pending,"old lease");
assert.equal(calls.length,1,"cannot restore private queued intent from a prior authentication");
"""
    path=tmp_path/"queue-auth.js";path.write_text(program)
    result=subprocess.run(["node",str(path)],capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stderr


def test_cookie_switch_rejects_stale_composer_before_any_write_or_model(client, enforced, sessions, monkeypatch):
    alice, bob = enforced("cookie-alice"), enforced("cookie-bob")
    assert client.post("/v1/auth/adopt", headers=alice).status_code == 200
    aid = client.get("/v1/auth/me").json()["user_id"]
    assert client.post("/v1/auth/adopt", headers=bob).status_code == 200
    bid = client.get("/v1/auth/me").json()["user_id"]
    assert aid != bid
    csrf = {"X-CSRF": "1"}
    path = "/v1/sessions"
    sid = client.post(path, headers=csrf).json()["session_id"]
    body = {"session_id": sid, "messages": [{"role": "user", "content": "synthetic"}]}
    before = sessions.list_summaries(bid)
    calls = []
    monkeypatch.setattr(main, "_throttle_chat", lambda *args: calls.append("throttle"))
    monkeypatch.setattr(main, "_prepare_chat", lambda *args: calls.append("prepare"))
    monkeypatch.setattr(main, "get_llm_response", lambda **kwargs: calls.append("model"))
    for value in (aid, "", bid + "," + bid, " " + bid, bid + " "):
        headers = {**csrf, "X-Fenver-Expected-Owner": value}
        for endpoint in ("/v1/chat", "/v1/chat/stream", "/v1/chat/summarize"):
            assert client.post(endpoint, headers=headers, json=body).status_code == 409
        assert client.post("/v1/chat/suggestions", headers=headers, json={"session_id": sid}).status_code == 409
        assert client.post(path, headers=headers).status_code == 409
        assert client.put(f"{path}/{sid}/messages", headers=headers, json=body).status_code == 409
        assert client.delete(f"{path}/{sid}", headers=headers).status_code == 409
    assert not calls
    assert sessions.list_summaries(bid) == before and sessions.get(sid, bid)["messages"] == []
    assert sessions.list_summaries(aid) == []
    headers = {**csrf, "X-Fenver-Expected-Owner": bid}
    assert client.put(f"{path}/{sid}/messages", headers=headers, json=body).status_code == 200
    assert sessions.get(sid, bid)["messages"][0]["content"] == "synthetic"


def test_page_login_and_origin_changes_retire_pending_send():
    from tests.test_web_page_modules import _page
    result = _page(r"""
      location.origin="https://synthetic.invalid";
      const activate = id => {
        addIdentity({user_id:id,username:id});
        state.me={user_id:id}; pref.sessionId="same-id"; pref.provider="p";
        state.providers=[{id:"p",name:"P",usable:true}]; state.messages=[];
        hideAuth(); markComposerReady(composerScope());
      };
      const calls=[];
      streamInto=async()=>{calls.push([pref.userId,pref.sessionId,state.messages.at(-1).content])};
      renderMessages=()=>{};
      activate("A");
      let finish;
      API.models=()=>new Promise(resolve=>{finish=resolve});
      state.providers=[]; $("input").value="old private draft";
      const pending=send($("input").value);
      showAuth("login");
      const blocked=await send("during login");
      activate("B"); $("input").value="new draft";
      finish({models:[]});
      const stale=await pending;
      const draft=$("input").value;
      location.origin="https://different.invalid";
      const wrongOrigin=await send("wrong origin");
      location.origin="https://synthetic.invalid";
      const accepted=await send(draft);
      return [blocked,stale,draft,wrongOrigin,accepted,calls];
    """)
    assert result == [False, False, "new draft", False, True, [["B", "same-id", "new draft"]]]
