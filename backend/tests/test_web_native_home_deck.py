"""Web home templates and actual event wiring against the native source of truth."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "backend/app/web/static"
NATIVE = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/HomeRecommendationCatalog.kt"
SOURCE = (STATIC / "home-deck.js").read_text()
APP = (STATIC / "app.js").read_text()
CSS = (STATIC / "home-deck.css").read_text()


def run_node(body):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    program = SOURCE + "\n" + body
    result = subprocess.run(["node", "-e", program], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout or "null")


def test_catalog_and_native_local_rotation_exact():
    native_rows = re.findall(
        r'HomeRecommendation\("([^"]+)",\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)",\s*HomeRecommendationKind\.([A-Z]+)\)',
        NATIVE.read_text(),
    )
    assert len(native_rows) == 48
    web = run_node("""
const variants = [];
for (let i = 0; i < 16; i++) variants.push(FenverHomeDeck.recommendations(14, 5, 212, i));
console.log(JSON.stringify(variants));
""")
    assert all(len(deck) == 3 for deck in web)
    flat = [row for deck in web for row in deck]
    assert set(map(tuple, flat)) == set(native_rows)
    # Same day, 16 visits cover all 48 cards exactly; adjacent banks are disjoint.
    assert len({row[0] for row in flat}) == 48
    for a, b in zip(web, web[1:]):
        assert {x[5] for x in a}.isdisjoint(x[5] for x in b)
    kinds = ["PLAN", "DOCUMENT", "PROJECT", "COMMUNICATION", "DECISION", "ADMIN"]
    for i, deck in enumerate(web):
        bank = ["PLAN", "DOCUMENT", "COMMUNICATION"] if not i % 2 else ["PROJECT", "DECISION", "ADMIN"]
        visit = i // 2
        order = (visit + 212 + 5 + 14 // 6) % len(bank)
        expected = []
        for step in range(3):
            kind = bank[(order + step) % len(bank)]
            group = [row for row in native_rows if row[5] == kind]
            expected.append(list(group[(visit + 212 + kinds.index(kind) * 3) % len(group)]))
        assert deck == expected


HARNESS = r"""
const assert = require("node:assert/strict");
const doc = {};
function el(name) {
 const names = new Set();
 return {
  ownerDocument:doc, tagName:name, children:[], attrs:{}, dataset:{}, events:{}, hidden:false, isConnected:true,
  textContent:"", className:"", value:"", classList:{
    add(...v){v.forEach(x=>names.add(x));}, remove(...v){v.forEach(x=>names.delete(x));},
    toggle(k, v){v ? names.add(k) : names.delete(k);}, contains(k){return names.has(k);}
  },
  setAttribute(k,v){this.attrs[k]=String(v);},
  append(...children){this.children.push(...children);},
  addEventListener(k,v){this.events[k]=v;},
  focus(){this.focused=true;},
  dispatchEvent(e){this.event=e;},
  setSelectionRange(a,b){this.selection=[a,b];}
 };
}
doc.createElement=el; doc.createElementNS=(_,name)=>el(name);
doc.querySelector=name=>name==="svg"?{namespaceURI:"http://www.w3.org/2000/svg"}:null;
globalThis.document=doc;
const main=el("main"), host=el("section"); host.parentElement=main; host.scrollTop=0;
const input=el("textarea"), suggestionBox=el("div");
const $=name=>({messages:host,input,suggestions:suggestionBox}[name]);
let owner="A", sid="one", epoch=1, authGen=1;
let ready=true, uploading=false, draftReady=true;
const state={pending:[],messages:[],streaming:false,composerPreparing:false};
let replyDraft=null;
const composerScope=()=>({owner,sid,epoch,authGen,origin:"https://fixture.invalid"});
const sameComposerScope=s=>ready && JSON.stringify(s)===JSON.stringify(composerScope());
const pendingChatRows=()=>[];
const attachmentDraftReady=()=>draftReady;
const attachmentOperationsBusy=()=>uploading;
const requireConfirmedHistory=()=>true;
globalThis.Event=class{constructor(type,options){this.type=type;this.bubbles=options.bubbles;}};
function find(root,name){
 if(root.className===name) return root;
 for(const child of root.children){const found=find(child,name);if(found)return found;}
 return null;
}
const date=new Date(2026,11,27,8);
"""


def test_actual_app_home_selection_is_scoped_and_never_replaces_draft_or_attachment():
    # Execute actual emptyState callback from app.js, not a duplicate test mock.
    fn = APP[APP.index("function emptyState() {"):APP.index("// Local curated prompts:", APP.index("function emptyState() {"))]
    run_node(HARNESS + fn + r"""
// A cached shell without the deck module still renders the original empty state.
const moduleRef=globalThis.FenverHomeDeck;
delete globalThis.FenverHomeDeck;
assert.equal(emptyState().children.length,3);
globalThis.FenverHomeDeck=moduleRef;
const root=emptyState();
const compact=find(root,"home-deck-compact"), collapse=find(root,"home-deck-collapse"),
 action=find(root,"home-deck-action"), notice=find(root,"home-deck-notice");
assert(compact && collapse && action);
assert.equal(root.dataset.expanded,"false");
compact.onclick();
assert.equal(root.dataset.expanded,"true");
assert.equal(compact.hidden,true);
const body=find(root,"home-deck-preview");
body.onclick();
assert.equal(body.attrs["aria-pressed"],"true");
assert.equal(input.value,""); assert.equal(input.event,undefined);
assert.equal(find(root,"home-deck-description").textContent,find(root,"home-deck-prompt").textContent);
assert.equal(main.classList.contains("native-home-expanded"),true);
for(const condition of ["text","attachment","upload","reply","unready"]){
  input.value=condition==="text"?"draft":"";
  state.pending=condition==="attachment"?[{id:"a-file"}]:[];
  uploading=condition==="upload"; replyDraft=condition==="reply"?{id:"quoted"}:null;
  draftReady=condition!=="unready";
  const prior=input.value, count=state.pending.length;
  action.onclick();
  assert.equal(input.value,prior);assert.equal(state.pending.length,count);
  assert.equal(input.event,undefined);
  assert.match(notice.textContent,/请先处理/);
}
input.value=""; state.pending=[]; uploading=false; replyDraft=null;draftReady=true;
action.onclick();
assert(input.value.length>20);
assert.equal(input.event.type,"input");assert(input.event.bubbles);assert(input.focused);
assert.deepEqual(input.selection,[input.value.length,input.value.length]);
assert.equal(root.dataset.expanded,"false");
assert.equal(main.classList.contains("native-home-expanded"),false);
// Stale old account/session controls do nothing, even if the stale DOM remains attached.
input.value=""; compact.onclick();
sid="two";body.onclick();assert.equal(body.attrs["aria-pressed"],"false");
sid="one";owner="B"; authGen++;
body.onclick();assert.equal(body.attrs["aria-pressed"],"false");
action.onclick(); assert.equal(input.value,"");
const newer=emptyState(); assert.equal(newer.dataset.expanded,"false");
const newCompact=find(newer,"home-deck-compact"),newAction=find(newer,"home-deck-action");
newCompact.onclick(); root.isConnected=false;
action.onclick();assert.equal(input.value,"");
newAction.onclick(); assert(input.value.length>20);
console.log("null");
""")


def test_blank_space_vertical_gesture_expands_and_only_top_scroll_collapses():
    run_node(HARNESS + r"""
const root=el("div"), heading=el("h2"), greeting=el("p");
FenverHomeDeck.mount(root,heading,greeting,host,composerScope(),()=>true,()=>true,date);
function swipe(dx,dy){
 const t={identifier:1,clientX:0,clientY:100};
 root.events.touchstart({touches:[t]});
 root.events.touchend({touches:[],changedTouches:[{...t,clientX:dx,clientY:100+dy}]});
}
assert.equal(greeting.textContent,"星期日愉快");
swipe(80,-20);assert.equal(root.dataset.expanded,"false");
swipe(0,-80);assert.equal(root.dataset.expanded,"true");
host.scrollTop=80;swipe(0,80);assert.equal(root.dataset.expanded,"true");
host.scrollTop=0;swipe(0,80);assert.equal(root.dataset.expanded,"false");
console.log("null");
""")


def test_native_home_assets_layout_and_offline_cache_are_real():
    html = (STATIC / "index.html").read_text()
    sw = (STATIC / "sw.js").read_text()
    assert '<link rel="stylesheet" href="home-deck.css">' in html
    assert html.index('<script src="home-deck.js">') < html.index('<script src="app.js">')
    assert '"home-deck.css"' in sw and '"home-deck.js"' in sw
    assert "max-width: 440px" in CSS and "min-height: max(72px, 4.5rem)" in CSS
    assert "grid-auto-rows: 1fr" in CSS and "prefers-reduced-motion: reduce" in CSS
    assert "native-home-expanded #suggestions" in CSS
    assert "globalThis.FenverHomeDeck?.mount" in APP
    assert not re.search(r"\b(?:fetch|localStorage|sessionStorage|XMLHttpRequest|requestSubmit)\s*[.(]", SOURCE)


def test_touch_threshold_withdrawal_cancel_scroll_and_stale_scope():
    run_node(HARNESS + r"""
const root=el("div"), scope=composerScope();
let choices=0;
FenverHomeDeck.mount(root,el("h2"),el("p"),host,scope,()=>sameComposerScope(scope),()=>++choices,date);
const ev=root.events;
const point=(dy,x=0)=>({identifier:3,clientX:x,clientY:200+dy});
const begin=()=>ev.touchstart({touches:[point(0)]});
function move(dy,x=0){
 let claimed=false;
 ev.touchmove({touches:[point(dy,x)],cancelable:true,preventDefault(){claimed=true;}});
 return claimed;
}
const end=dy=>ev.touchend({touches:[],changedTouches:[point(dy)]});
const check=v=>assert.equal(root.dataset.expanded,String(v));
begin();assert(!move(-12,20));end(-90);check(false);
begin();assert(move(-41));end(-41);check(false);
begin();move(-100);move(-45);end(-45);check(false);
begin();move(-70);ev.touchcancel();end(-70);check(false);
begin();move(-70);ev.touchstart({touches:[point(0),point(10)]});end(-70);check(false);
begin();move(-70);sid="two";end(-70);check(false);sid="one";
begin();move(-70);owner="B";end(-70);check(false);owner="A";
host.scrollHeight=500;host.clientHeight=300;
begin();assert(!move(-100));end(-100);check(false);
host.clientHeight=500;
begin();move(-42);end(-42);check(true);
begin();assert(!move(-60));end(60);check(true);
host.scrollTop=50;begin();host.scrollTop=0;assert(!move(60));end(60);check(true);
begin();move(42);end(42);check(false);
assert.equal(choices,0);
console.log("null");
""")
