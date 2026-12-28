"""Real scoped upload HTTP admission and synthetic deterministic JS async races."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app import main
from app.core.uploads import UploadStore


STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def test_upload_expected_owner_is_optional_but_exact_and_precedes_persistence(client, enforced, monkeypatch, tmp_path):
    store = UploadStore(str(tmp_path / "uploads"))
    monkeypatch.setattr(main, "upload_store", store)
    alice = enforced("attachment-alice")
    bob = enforced("attachment-bob")
    alice_id = client.get("/v1/auth/me", headers=alice).json()["user_id"]
    bob_id = client.get("/v1/auth/me", headers=bob).json()["user_id"]
    assert alice_id != bob_id
    files = {"file": ("note.txt", b"synthetic attachment", "text/plain")}

    for supplied in ([alice_id], [""], [bob_id, bob_id], [bob_id, alice_id]):
        headers = list(bob.items()) + [("X-Fenver-Expected-Owner", x) for x in supplied]
        refused = client.post("/v1/uploads", headers=headers, files=files)
        assert refused.status_code == 409
        assert not list(Path(store.dir).iterdir())
        assert store._index == {}

    # Browser-scope and old native-client routes still work, with real principal
    # as the only authoritative owner for both.
    first = client.post("/v1/uploads", headers={**alice, "X-Fenver-Expected-Owner": alice_id}, files=files)
    legacy = client.post("/v1/uploads", headers=bob, files=files)
    assert first.status_code == legacy.status_code == 200
    aid, bid = first.json()["id"], legacy.json()["id"]
    assert store.get(aid, alice_id) is not None
    assert store.get(aid, bob_id) is None
    assert store.get(bid, bob_id) is not None
    assert store.get(bid, alice_id) is None
    assert client.get(f"/v1/uploads/{aid}/file", headers=bob).status_code == 404


HARNESS = r"""
const assert = require("node:assert/strict");
const nodes = {}, revoked = [], status = [], calls = [];
function el(name = "") {
  const classes = new Set();
  return { name, parentNode:null, children:[], value:"", files:[], disabled:false, srcObject:null,
    set className(value){classes.clear();value.split(" ").forEach(k=>classes.add(k))},
    classList:{add(...x){x.forEach(k=>classes.add(k))},remove(...x){x.forEach(k=>classes.delete(k))},
      contains(k){return classes.has(k)}},
    setAttribute(){}, click(){}, append(...x){x.forEach(n=>this.appendChild(n))},
    appendChild(child){if(child.parentNode) child.remove(); this.children.push(child);child.parentNode=this;return child;},
    replaceWith(child){const parent=this.parentNode;if(!parent)return; const i=parent.children.indexOf(this);
      parent.children[i]=child;child.parentNode=parent;this.parentNode=null;},
    remove(){if(this.parentNode){const p=this.parentNode;p.children=p.children.filter(x=>x!==this);this.parentNode=null;}},
    set innerHTML(value){if(value==="") {this.children.forEach(x=>x.parentNode=null);this.children=[];}},
    get innerHTML(){return "";},
  }
}
const $ = name=>nodes[name]??(nodes[name]=el(name));
const state={pending:[],streaming:false};
const events={};
const document={createElement:el, visibilityState:"visible", addEventListener(k,f){events[k]=f}};
const window={addEventListener(k,f){events[k]=f}};
const location={origin:"https://fixture.invalid"};
let owner="owner-A", sid="session-A", epoch=1, ready=true;
const composerScope=()=>({owner,sid,epoch,origin:location.origin});
const sameComposerScope=s=>!!s&&ready&&s.owner===owner&&s.sid===sid&&s.epoch===epoch&&s.origin===location.origin;
const fmtSize=n=>String(n);
const setStatus=(s,e)=>status.push([s,e]);
const URL={revokeObjectURL:s=>revoked.push(s)};
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}};
const turn=()=>new Promise(r=>setImmediate(r));
let uploadResults=[];
const API={upload(file,opts){calls.push({file,opts});return uploadResults.shift().promise;}};
let permissionResults=[], pendingLayerHide=null, visibleLayer=null, blobCallbacks=[];
const navigator={mediaDevices:{getUserMedia(){return permissionResults.shift().promise}}};
const Layers={open(id,hide){visibleLayer=id;pendingLayerHide=hide},close(id){assert.equal(id,visibleLayer)}};
function finishClose(){const hide=pendingLayerHide;pendingLayerHide=null;visibleLayer=null;hide();}
function fakeStream(){const track={stops:0,stop(){this.stops++}};return {track,getTracks(){return [track]}}}
global.File=class{constructor(parts,name,opts){this.parts=parts;this.name=name;this.size=3;this.type=opts?.type}}
$("cameraModal").classList.add("hidden");
$("camVideo").videoWidth=10;
$("camVideo").videoHeight=10;
$("camVideo").play=()=>Promise.resolve();
$("camCanvas").getContext=()=>({drawImage(){}});
$("camCanvas").toBlob=f=>blobCallbacks.push(f);
function item(id){return {id,name:id,kind:"text",size:1,url:"blob:"+id};}
function switchToRoute(next){stashAttachmentDraft(composerScope());sid=next;epoch++;restoreAttachmentDraft(composerScope());}
"""


def run_node(tmp_path, scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    a = app[app.index("/* ---------------- 附件 ---------------- */"):app.index("/* 图片预览并发取")]
    camera = app[app.index("const cam ="):app.index("/* ---------------- 侧栏开合")]
    f = tmp_path / "scope.cjs"
    f.write_text(HARNESS + a + "\n" + camera + "\n(async()=>{\n" + scenario
                 + "\n})().catch(e=>{console.error(e);process.exit(1)});", encoding="utf-8")
    r = subprocess.run([node, str(f)], capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, r.stdout + r.stderr


def test_picker_binds_at_open_no_late_batch_or_status_and_preserves_confirmed_draft(tmp_path):
    run_node(tmp_path, r"""
const input=$("fileInput");
const first=deferred();uploadResults.push(first);
beginAttachmentPick(input);input.files=[{name:"first.txt",size:1}];
let p=pickFiles(input);await turn();
assert(attachmentOperationsBusy());assert($("sendBtn").disabled);
assert.equal(calls[0].opts.expectedOwner,"owner-A");
first.resolve(item("confirmed"));await p;
assert.deepEqual(state.pending.map(a=>a.id),["confirmed"]);
assert(!$("sendBtn").disabled);
const late=deferred();uploadResults.push(late);
beginAttachmentPick(input);input.files=[{name:"late.txt",size:1},{name:"second.txt",size:2}];
p=pickFiles(input);await turn();
const controller=calls[1].opts.signal;
assert.equal($("attRow").children.length,3);
switchToRoute("session-B");
assert(controller.aborted);assert.equal(state.pending.length,0);assert(!$("attRow").children.length);
late.resolve(item("late"));await p;
assert.equal(calls.length,2);assert.equal(state.pending.length,0);assert.deepEqual(status,[]);
assert.deepEqual(revoked,["blob:late"]);
switchToRoute("session-A");assert.deepEqual(state.pending.map(a=>a.id),["confirmed"]);
assert.equal($("attRow").children.length,1);
beginAttachmentPick(input);switchToRoute("session-B");input.files=[{name:"stale picker",size:1}];
await pickFiles(input);assert.equal(calls.length,2);
switchToRoute("session-A");assert.deepEqual(state.pending.map(a=>a.id),["confirmed"]);
clearAttachmentDrafts();owner="owner-B";sid="session-A";epoch++;
restoreAttachmentDraft(composerScope());assert.equal(state.pending.length,0);
assert.deepEqual(revoked,["blob:late","blob:confirmed"]);
""")


def test_failed_owner_response_stops_batch_and_send_discards_stale_completion(tmp_path):
    run_node(tmp_path, r"""
const input=$("imageInput");
let x=deferred();uploadResults.push(x);
beginAttachmentPick(input);input.files=[{name:"a.png",size:1},{name:"b.png",size:1}];
let p=pickFiles(input);await turn();
x.reject(Object.assign(Error("scope changed"),{status:409}));await p;
assert.equal(calls.length,1);assert.equal(state.pending.length,0);assert.equal(status.length,1);
assert(!attachmentOperationsBusy());
x=deferred();uploadResults.push(x);
beginAttachmentPick(input);input.files=[{name:"c.png",size:1}];
p=pickFiles(input);await turn();clearPending();
assert(calls[1].opts.signal.aborted);x.resolve(item("old"));await p;
assert.equal(state.pending.length,0);assert.deepEqual(revoked,["blob:old"]);
""")


def test_camera_close_stops_late_permission_and_prevents_retake_resurrection(tmp_path):
    run_node(tmp_path, r"""
const early=deferred();permissionResults.push(early);
const old=openCamera();closeCamera();assert(cam.closing);
const oldStream=fakeStream();early.resolve(oldStream);await old;
assert.equal(oldStream.track.stops,1);assert.equal(cam.stream,null);finishClose();
const next=deferred();permissionResults.push(next);const opening=openCamera();
const stream=fakeStream();next.resolve(stream);await opening;assert.equal(cam.stream,stream);
shootPhoto();assert($("camUse").disabled);retake();blobCallbacks.shift()({id:"stale"});
assert.equal(cam.blob,null);shootPhoto();blobCallbacks.shift()({id:"fresh"});assert.equal(cam.blob.id,"fresh");
assert(!$("camUse").disabled);
const late=deferred();uploadResults.push(late);
const pending=usePhoto();await turn();assert.equal(stream.track.stops,1);finishClose();
assert.equal(calls.length,1);
switchToRoute("session-B");assert(calls[0].opts.signal.aborted);late.resolve(item("old-photo"));await pending;
assert.equal(state.pending.length,0);assert.deepEqual(revoked,["blob:old-photo"]);
""")


def test_camera_rejection_and_route_change_cannot_close_reopened_camera(tmp_path):
    run_node(tmp_path, r"""
let permission=deferred();permissionResults.push(permission);
let p=openCamera();closeCamera();finishClose();
const next=deferred();permissionResults.push(next);const fresh=openCamera();
const stream=fakeStream();next.resolve(stream);await fresh;
permission.reject(Error("late rejection"));await p;
assert.equal(status.length,0);assert.equal(cam.stream,stream);assert.equal(stream.track.stops,0);
switchToRoute("session-B");assert.equal(stream.track.stops,1);finishClose();
permission=deferred();permissionResults.push(permission);p=openCamera();
permission.reject(Object.assign(Error("denied"),{name:"NotAllowedError"}));await p;
assert(cam.closing);assert.equal(status.length,1);finishClose();
""")


def test_upload_transport_uses_exact_owner_and_scope_signal_without_credentials_in_js(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = tmp_path / "upload.cjs"
    script.write_text((STATIC / "api.js").read_text(encoding="utf-8") + r"""
const assert=require("node:assert/strict");
const controller=new AbortController(), seen=[];
global.fetch=async(path,opts)=>{seen.push({path,opts});return {ok:true,json:async()=>({id:"fixture"})}};
(async()=>{
 const file=new File(["hello"],"note.txt",{type:"text/plain"});
 await API.upload(file,{expectedOwner:"owner-A",signal:controller.signal});
 assert.equal(seen[0].path,"/v1/uploads");
 const opts=seen[0].opts;assert.equal(opts.headers["X-Fenver-Expected-Owner"],"owner-A");
 assert.equal(opts.headers["X-CSRF"],"1");assert.equal(opts.headers.Authorization,undefined);
 assert.equal(opts.redirect,"error");assert.equal(opts.credentials,"same-origin");assert.equal(opts.signal,controller.signal);
 await assert.rejects(API.upload(file,{expectedOwner:""}));assert.equal(seen.length,1);
 await API.upload(file);assert.equal(seen[1].opts.headers["X-Fenver-Expected-Owner"],undefined);
})().catch(e=>{console.error(e);process.exit(1)});
""", encoding="utf-8")
    r = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, r.stdout + r.stderr


def test_cross_tab_pointer_cannot_relabel_old_visible_attachments(tmp_path):
    run_node(tmp_path, r"""
const input=$("fileInput"), up=deferred();
uploadResults.push(up);beginAttachmentPick(input);input.files=[{name:"a.txt",size:1}];
const p=pickFiles(input);await turn();up.resolve(item("owner-A-private"));await p;
const scopeA=composerScope();assert(attachmentDraftReady(scopeA));
owner="owner-B";epoch++;
const scopeB=composerScope();assert(!attachmentDraftReady(scopeB));
updateSendEnabled();assert($("sendBtn").disabled);
stashAttachmentDraft(scopeB);restoreAttachmentDraft(scopeB);
assert.equal(state.pending.length,0);assert.deepEqual(revoked,["blob:owner-A-private"]);
owner="owner-A";epoch++;restoreAttachmentDraft(composerScope());assert.equal(state.pending.length,0);
""")

def test_hidden_page_stops_camera_and_pagehide_aborts_attachment_without_erasing_confirmed(tmp_path):
    run_node(tmp_path, r"""
const input=$("fileInput"), committed=deferred();
uploadResults.push(committed);beginAttachmentPick(input);input.files=[{name:"confirmed.txt",size:1}];
let p=pickFiles(input);await turn();committed.resolve(item("confirmed"));await p;
const permission=deferred();permissionResults.push(permission);const camera=openCamera();
document.visibilityState="hidden";events.visibilitychange();
assert(cam.closing);const stream=fakeStream();permission.resolve(stream);await camera;
assert.equal(stream.track.stops,1);finishClose();document.visibilityState="visible";
const later=deferred();uploadResults.push(later);beginAttachmentPick(input);input.files=[{name:"inflight",size:1}];
p=pickFiles(input);await turn();events.pagehide();
assert(calls[1].opts.signal.aborted);later.resolve(item("late"));await p;
assert.deepEqual(state.pending.map(x=>x.id),["confirmed"]);
events.pageshow({persisted:true});assert(!$("sendBtn").disabled);
""")


def test_picker_click_closes_attach_layer_once_even_before_popstate(tmp_path):
    """The hidden picker input click bubbles synchronously before history.go settles."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    app = (STATIC / "app.js").read_text()
    layers = (STATIC / "layers.js").read_text()
    menus = app[app.index("function setAttachMenu(open)"):app.index("/* ---------------- 网页内拍照")]
    picker = app[app.index("function beginAttachmentPick(input)"):app.index("async function pickFiles(input)")]
    start = app.index('$("attachBtn").onclick =')
    binding = app[start:app.index("  // 模型快切芯片", start)]
    source = r"""
const assert=require("node:assert/strict");
const nodes={}, traversals=[], outsideListeners=[];
const history={replaceState(){},pushState(){},go(delta){traversals.push(delta)}};
function el(id){
 const classes=new Set(id==="attachMenu"?["hidden"]:[]);
 return {id,value:"",classList:{add(k){classes.add(k)},remove(k){classes.delete(k)},contains(k){return classes.has(k)}},
   contains(target){return target===nodes.pickFile||target===nodes.pickImage||target===nodes.pickCamera},
   click(){outsideListeners.forEach(f=>f({target:this}))}};
}
const $=id=>nodes[id]||(nodes[id]=el(id));
const document={addEventListener(type,listener){assert.equal(type,"click");outsideListeners.push(listener)}};
const attachmentPickers=new WeakMap(), scope={owner:"synthetic-owner",sid:"synthetic-session",attachmentEpoch:1};
const captureAttachmentScope=()=>scope;
""" + layers + """
const Layers=makeLayerStack(history);
""" + menus + picker + binding + """
for(const [button,input] of [["pickFile","fileInput"],["pickImage","imageInput"]]){
  toggleAttachMenu();
  assert.equal(Layers.top(),"attachMenu");
  assert.equal($("attachMenu").classList.contains("hidden"),false);
  traversals.length=0;
  // Browser dispatches the menu action first, then input.click() bubbles,
  // then the original button click bubbles; popstate remains asynchronous.
  $(button).onclick({target:$(button)});
  outsideListeners.forEach(f=>f({target:$(button)}));
  assert.deepEqual(traversals,[-1],"one user choice must request exactly one back traversal");
  assert.equal(attachmentPickers.get($(input)),scope);
  assert.equal($("attachMenu").classList.contains("hidden"),false);
  Layers.reconcile({layers:[]});
  assert.equal($("attachMenu").classList.contains("hidden"),true);
}
toggleAttachMenu();
traversals.length=0;
outsideListeners.forEach(f=>f({target:$("outside")}));
assert.deepEqual(traversals,[-1],"ordinary outside click must still close the layer");
Layers.reconcile({layers:[]});
assert.equal($("attachMenu").classList.contains("hidden"),true);
"""
    script = tmp_path / "picker-layer.cjs"
    script.write_text(source, encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_picker_preview_feedback_failure_and_detached_thumbnail(tmp_path):
    run_node(tmp_path, r"""
const input=$("imageInput"), row=$("attRow"), result=deferred();
uploadResults.push(result);
beginAttachmentPick(input);
input.files=[{name:"pixel.png",type:"image/png",size:1}];
const pending=pickFiles(input);
const chip=row.children[0];
assert.equal(chip.children[0].textContent,"🖼");
assert.equal(chip.children[2].textContent,"上传中");
await turn();
result.reject(Error("synthetic failure"));await pending;
assert(chip.classList.contains("failed"));
assert(!chip.classList.contains("busy"));
chip.children[2].onclick();
assert.equal(row.children.length,0);
const rec={...item("pixel"),kind:"image"};
assert(adoptAttachmentDraft(composerScope(),[rec]));
const img=row.children[0].children[0];
img.onerror();
assert.equal(row.children[0].children[0].textContent,"🖼");
assert.deepEqual(state.pending,[rec]);
switchToRoute("session-B");
img.onerror();
assert.equal(row.children.length,0);
switchToRoute("session-A");
assert.equal(row.children[0].children[0].src,rec.url);
row.children[0].children[3].onclick();
assert.deepEqual(revoked,[rec.url]);
""")
