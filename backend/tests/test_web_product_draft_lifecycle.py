"""Actual product Web navigation and drafts with deterministic synthetic I/O.

No browser session, real account, model call, persistent draft storage or external
network. The existing tab-memory and identity boundaries remain the contract.
"""
from pathlib import Path
import re
import shutil
import subprocess

import pytest


APP = Path(__file__).resolve().parents[1] / "app/web/static/app.js"
FUNCTIONS = [
    "messageScope", "sameMessageScope", "composerScope", "sameComposerRoute",
    "sameComposerScope", "composerDraftKey", "stashComposerDraft", "restoreComposerText",
    "markComposerReady", "retireComposerRoute", "invalidateComposerAuth", "onComposerStorageChanged",
    "clearReplyDraft", "resetMessageScope", "captureAttachmentScope", "attachmentScopeCurrent",
    "attachmentOperationsBusy", "revokeAttachmentUrl", "retireAttachmentOperations",
    "attachmentDraftKey", "attachmentDraftReady", "stashAttachmentDraft",
    "restoreAttachmentDraft", "discardAttachmentDraft", "clearAttachmentDrafts",
    "migrateAttachmentDraft", "clearPending", "ensureSession", "switchSession", "newChat", "restore",
]

HARNESS = r"""
const assert=require('node:assert/strict');
const location={origin:"https://fixture.invalid"};
const CURRENT_KEY="fixture-current", ID_KEY="fixture-identities";
const pref={sessionId:"A", userId:"owner-A", provider:"fixture-model"};
const state={me:{user_id:pref.userId},messages:[],pending:[],sessions:[],streaming:false};
let messageViewEpoch=0,historyWriteReceipt=null,replyDraft=null;
const composerTextDrafts=new Map(),attachmentDrafts=new Map(),attachmentUploads=new Set();
let attachmentEpoch=0,attachmentVisibleKey=null,attachmentPickers=new WeakMap();
const cam={scope:null,stream:null};
const revoked=[],status=[],creates=[],gets=[];
const URL={revokeObjectURL:url=>revoked.push(url)};
const nodes={};
const $=id=>nodes[id]??(nodes[id]={value:"",innerHTML:"",focus(){},appendChild(){},
                                  classList:{add(){},remove(){}}});
const autosize=()=>{},updateSendEnabled=()=>{},renderMessages=()=>{},renderSessions=()=>{},
  renderQueueStrip=()=>{},syncPersonaChip=()=>{},closeMessageMenu=()=>{},
  setStatus=(message)=>status.push(message),needsAuth=()=>false,loadSessions=async()=>{},
  rememberHistoryRevision=()=>{},hydrateImageUrls=async()=>{},projectCanonicalWebRow=m=>m,
  attachmentChip=a=>a;
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}}
const API={
  createSession(model,owner){const d=deferred();creates.push({model,owner,...d});return d.promise},
  getSession(id,owner){const d=deferred();gets.push({id,owner,...d});return d.promise},
};
const turn=()=>new Promise(r=>setImmediate(r));
const file=id=>({id,name:id,kind:"text",url:"blob:"+id});
function setDraft(text,ids=[]){$("input").value=text;state.pending=ids.map(file);
  attachmentVisibleKey=attachmentDraftKey(composerScope());}
function start(id="A"){pref.sessionId=id;markComposerReady(composerScope());}
function readReady(id){assert.equal(pref.sessionId,id);assert(sameComposerScope(composerScope()));}
function draft(text,ids=[]){assert.equal($("input").value,text);
  assert.deepEqual(state.pending.map(x=>x.id),ids);}
function namedHistory(id){return {session_id:id,messages:[{role:"user",content:"history of "+id}]};}
"""


def run_node(tmp_path, scenario):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node unavailable")
    source = APP.read_text(encoding="utf-8")
    snippets = []
    for name in FUNCTIONS:
        start = re.search(r"(?m)^(?:async )?function " + name + r"\(", source)
        assert start, name
        end = source.index("\n}", start.start()) + 2
        snippets.append(source[start.start():end])
    script = tmp_path / "product_draft.cjs"
    script.write_text(HARNESS + "\n".join(snippets) + "\n(async()=>{\n" + scenario
                      + "\n})().catch(e=>{console.error(e);process.exit(1)});", encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


def test_new_chat_does_not_adopt_abandoned_unnamed_draft_or_duplicate_create(tmp_path):
    run_node(tmp_path, r"""
start("");
setDraft("abandoned unnamed text",["abandoned"]);
const oldLease=captureAttachmentScope();
const newChatOpening=newChat();
assert.equal(creates.length,1);
draft("");
assert.deepEqual(revoked,["blob:abandoned"]);
assert(!attachmentScopeCurrent(oldLease));
// User types while the new session's creation is in flight. Double click
// must not retire that reservation, discard new input or create a second session.
setDraft("new text typed while waiting");
const duplicate=newChat();await turn();
assert.equal(creates.length,1);await duplicate;
draft("new text typed while waiting");
creates[0].resolve({session_id:"fresh"});
await newChatOpening;
readReady("fresh");
draft("new text typed while waiting");
""")


def test_double_new_chat_keeps_inflight_reservation(tmp_path):
    run_node(tmp_path, r"""
start("A");
const first=newChat();
assert.equal(creates.length,1);
setDraft("typed during create");
const duplicate=newChat();await turn();
assert.equal(creates.length,1);
await duplicate;draft("typed during create");
creates[0].resolve({session_id:"fresh"});await first;
readReady("fresh");draft("typed during create");
""")


def test_named_draft_returns_and_stale_unnamed_draft_is_not_reused(tmp_path):
    run_node(tmp_path, r"""
start("A");
setDraft("A editable text",["A-file"]);
// Previously failed create, then switched to named A. A fresh explicit New
// Chat must not move that abandoned local content onto a new server id.
const oldLocal={...composerScope(),sid:""};
composerTextDrafts.set(composerDraftKey(oldLocal),"old unnamed");
attachmentDrafts.set(attachmentDraftKey(oldLocal),[file("old-local")]);
const creating=newChat();
draft("");
assert.deepEqual(revoked,["blob:old-local"]);
setDraft("new message before failure");
creates[0].reject(Error("synthetic create failure"));await creating;
draft("new message before failure");
assert(status.some(x=>x.includes("草稿已保留")));
// Ordinary retry in the same unnamed route preserves current typed text.
const retry=ensureSession(composerScope());
creates[1].resolve({session_id:"N"});await retry;
readReady("N");draft("new message before failure");
const back=switchSession("A");gets[0].resolve(namedHistory("A"));await back;
readReady("A");draft("A editable text",["A-file"]);
const again=switchSession("N");gets[1].resolve(namedHistory("N"));await again;
readReady("N");draft("new message before failure");
""")


def test_cancelled_creation_cannot_retarget_newer_selected_session_or_old_attachment(tmp_path):
    run_node(tmp_path, r"""
start("A");setDraft("keep A",["A"]);
const cancelledReader={aborts:0,abort(){this.aborts++}};
state.controller=cancelledReader;state.streaming=true;
const opening=newChat();assert.equal(cancelledReader.aborts,1);
setDraft("draft in new route");
const oldCreate=creates[0];
const back=switchSession("A");
gets[0].resolve(namedHistory("A"));await back;
readReady("A");draft("keep A",["A"]);
oldCreate.resolve({session_id:"late-orphan"});await opening;
readReady("A");draft("keep A",["A"]);
assert.equal(creates.length,1);
""")


def test_restart_loads_history_without_resurrecting_process_draft_and_auth_retirement(tmp_path):
    run_node(tmp_path, r"""
// A newly created tab/process starts with no private draft map. Only the
// existing session pointer is restored; no send or create occurs.
const reading=restore();gets[0].resolve(namedHistory("A"));await reading;
readReady("A");draft("");assert.equal(state.messages[0].content,"history of A");
assert.equal(creates.length,0);
setDraft("private current text",["private-file"]);
const old=captureAttachmentScope();
const away=switchSession("B");gets[1].resolve(namedHistory("B"));await away;
setDraft("private B text",["B-file"]);
invalidateComposerAuth();
assert.equal(composerTextDrafts.size,0);assert.equal(attachmentDrafts.size,0);
assert(!attachmentScopeCurrent(old));
assert.deepEqual(new Set(revoked),new Set(["blob:private-file","blob:B-file"]));
pref.userId="owner-B";state.me={user_id:"owner-B"};pref.sessionId="A";
state.composerAuthBlocked=false;markComposerReady(composerScope());
draft("");
// New origin is a separate authority; no old capture is valid there.
location.origin="https://other.invalid";assert(!sameComposerScope(composerScope()));
""")


def test_same_account_other_tab_pointer_change_cannot_relabel_visible_draft(tmp_path):
    run_node(tmp_path, r"""
start("A");setDraft("text from A",["A-only"]);
// localStorage pointer can change before the queued storage event runs.
pref.sessionId="B";
const next=switchSession("C");gets[0].resolve(namedHistory("C"));await next;
readReady("C");draft("");
const onB=switchSession("B");gets[1].resolve(namedHistory("B"));await onB;
readReady("B");draft("");
const onA=switchSession("A");gets[2].resolve(namedHistory("A"));await onA;
readReady("A");draft("text from A",["A-only"]);
assert.deepEqual(revoked,[]);
""")


def test_deleted_boot_pointer_cannot_carry_input_to_replacement_session(tmp_path):
    run_node(tmp_path, r"""
const reading=restore();
$("input").value="typed against missing session";
gets[0].reject(Object.assign(Error("removed"),{status:404}));await reading;
readReady("");draft("");
const creating=ensureSession(composerScope());
creates[0].resolve({session_id:"replacement"});await creating;
readReady("replacement");draft("");
""")

def test_input_during_initial_history_load_keeps_its_exact_session(tmp_path):
    run_node(tmp_path, r"""
const loading=restore();
$("input").value="edited while A is loading";
const next=switchSession("B");
gets[1].resolve(namedHistory("B"));await next;
readReady("B");draft("");
gets[0].resolve(namedHistory("A"));await loading;readReady("B");
const back=switchSession("A");gets[2].resolve(namedHistory("A"));await back;
readReady("A");draft("edited while A is loading");
""")


def test_storage_event_during_initial_load_retires_unready_visible_editor(tmp_path):
    run_node(tmp_path, r"""
const loading=restore();
$("input").value="private old pending editor";
pref.sessionId="B";
onComposerStorageChanged({key:ID_KEY});
assert(state.composerAuthBlocked);draft("");
gets[0].resolve(namedHistory("A"));await loading;
assert(state.composerAuthBlocked);assert.deepEqual(state.messages,[]);draft("");
""")
