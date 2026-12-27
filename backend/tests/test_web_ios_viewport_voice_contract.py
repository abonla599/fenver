"""Run the actual mobile viewport and browser speech bindings under Node.

No real microphone, accounts, network, or iOS/WebKit device is involved. The
fixture models Safari's asynchronous viewport, pointer and recognizer events.
"""
from pathlib import Path
import shutil
import subprocess

import pytest

APP = Path(__file__).resolve().parents[1] / "app/web/static/app.js"
JS = APP.read_text(encoding="utf-8")

# Include the actual production functions (not copied versions) in a small,
# deterministic DOM/EventTarget fixture. Prior implementations can run against
# the same fixture and fail observable behavior assertions.
START = ("function mobileVisualHeight()" if "function mobileVisualHeight()" in JS
         else "function autosize(el)")
VOICE_VIEWPORT = JS[JS.index(START):JS.index("/* ---------------- 事件绑定 ---------------- */")]
KEYBOARD = JS[JS.index("function setupKeyboardAware()"):JS.index("/* ---------------- 启动 ---------------- */")]

HARNESS = r"""
const assert = require("node:assert/strict");
function element() {
  const listeners = new Map(), classes = new Set();
  return {
    handlers:listeners, value:"", style:{}, children:[], textContent:"",
    addEventListener(k,fn){if(!listeners.has(k)) listeners.set(k,[]); listeners.get(k).push(fn)},
    dispatch(k,event={}){for(const fn of listeners.get(k)||[])fn(event)},
    classList:{
      add(k){classes.add(k)}, remove(k){classes.delete(k)},
      toggle(k,x){if(x)classes.add(k);else classes.delete(k)}, contains(k){return classes.has(k)}
    },
    appendChild(el){this.children.push(el)}, setPointerCapture(){},
    focus(){document.activeElement=this; this.focusCount=(this.focusCount||0)+1;}
  };
}
const els=new Map();
const $ = k => {if(!els.has(k))els.set(k,element()); return els.get(k)};
const env=element(), doc=element(), vv=element(), body=element(), root=element();
const props=new Map();
root.style.setProperty=(k,v)=>props.set(k,v);
root.style.removeProperty=k=>props.delete(k);
doc.documentElement=root;doc.body=body;doc.createElement=element;doc.visibilityState="visible";
doc.activeElement=null;
global.document=doc;global.window=env;
window.visualViewport=vv;window.innerHeight=844;window.innerWidth=390;
window.matchMedia=()=>({matches:false});window.isSecureContext=true;
vv.height=760;vv.scale=1;
let timerId=1, timeouts=new Map(), frames=[];
global.setTimeout=(fn)=>{let id=timerId++;timeouts.set(id,fn);return id};
global.clearTimeout=id=>timeouts.delete(id);
window.requestAnimationFrame=fn=>{frames.push(fn);return frames.length};
function runTimers(){for(const [id,fn] of [...timeouts]){if(timeouts.delete(id))fn();}}
function runFrame(){const list=frames.splice(0);for(const fn of list)fn();}
let scope={owner:"synthetic-a",sid:"one",epoch:1};
const messageScope=()=>({...scope});
const state={switching:false,pending:[],authGen:1,ready:true,uploading:false};let replyDraft=null;
const sameMessageScope=s=>!!s&&s.owner===scope.owner&&s.sid===scope.sid&&s.epoch===scope.epoch;
const composerScope=()=>({...messageScope(),origin:"https://fixture.invalid",authGen:state.authGen});
const sameComposerScope=s=>sameMessageScope(s)&&s.origin==="https://fixture.invalid"&&s.authGen===state.authGen&&!state.switching&&state.ready;
const attachmentOperationsBusy=()=>state.uploading, attachmentDraftReady=s=>sameComposerScope(s);
const sends=[], statuses=[];const send=t=>sends.push(t), setStatus=t=>statuses.push(t);
let scrolls=0;function scrollBottom(){scrolls++;}
const input=$("input"), host=$("messages");
host.scrollHeight=1000;host.clientHeight=500;host.scrollTop=500;
input.scrollHeight=300;
const recs=[];
class Speech {
  constructor(){recs.push(this);this.stopped=0;this.aborted=0;}
  start(){this.started=true;}
  stop(){this.stopped++;}
  abort(){this.aborted++;this.onend?.();}
  results(...texts){this.onresult?.({resultIndex:Math.max(0,texts.length-1),results:texts.map(t=>[{transcript:t}])});}
}
function pointer(type,overrides={},target=input){
 const event={pointerType:"touch",isPrimary:true,pointerId:7,button:0,clientX:100,clientY:200,
   prevented:false,preventDefault(){this.prevented=true},...overrides};
 target.dispatch(type,event);return event;
}
const height=()=>props.get("--fv-visual-viewport-height");
"""


def run(tmp_path, setup, action):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not available")
    path = tmp_path / "mobile_contract.cjs"
    path.write_text(HARNESS + setup + "\n" + VOICE_VIEWPORT + "\n" + KEYBOARD + "\n" + action,
                    encoding="utf-8")
    result = subprocess.run([node, str(path)], capture_output=True, text=True, timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


def test_iphone_keyboard_height_coalesces_and_never_clears_on_rapid_refocus(tmp_path):
    run(tmp_path, "", r"""
setupKeyboardAware();
runFrame();assert.equal(height(),"760px");
doc.activeElement=input;input.value="existing multiline draft";autosize(input);assert.equal(input.style.height,"300px");
vv.height=440;vv.dispatch("resize");vv.dispatch("scroll");doc.dispatch("focusin");
assert.equal(frames.length,1);runFrame();
assert.equal(height(),"440px");assert.equal(body.style.height,"440px");assert.equal(scrolls,1);
assert.equal(input.style.height,"176px");
// Safari quickly changes focus within the app but keyboard remains present.
doc.dispatch("focusout");doc.activeElement=element();doc.dispatch("focusin");
vv.height=430;vv.dispatch("resize");runFrame();assert.equal(height(),"430px");
runTimers();runFrame();assert.equal(height(),"430px");assert.equal(body.style.height,"430px");
assert.equal(scrolls,1);
""")


def test_zoom_rotation_and_reading_history_preserved(tmp_path):
    run(tmp_path, "", r"""
setupKeyboardAware();runFrame();
doc.activeElement=input;host.scrollTop=400;
vv.height=440;vv.dispatch("resize");runFrame();assert.equal(height(),"440px");assert.equal(scrolls,0);
vv.scale=2;vv.dispatch("resize");runFrame();assert.equal(height(),undefined);assert.equal(body.style.height,"");
vv.scale=1;vv.height=420;vv.dispatch("resize");runFrame();assert.equal(height(),"420px");
window.innerWidth=1024;window.dispatch("resize");runFrame();assert.equal(height(),undefined);
window.innerWidth=390;vv.height=780;window.dispatch("pageshow");runFrame();assert.equal(height(),"780px");
vv.height=NaN;vv.dispatch("resize");runFrame();assert.equal(height(),undefined);
""")


@pytest.mark.parametrize("setup", ["", "window.webkitSpeechRecognition=Speech;window.isSecureContext=false;"])
def test_missing_or_insecure_speech_does_not_intercept_native_taps(tmp_path, setup):
    run(tmp_path, setup, r"""
bindVoiceHold();
assert.equal(pointer("pointerdown").prevented,false);
assert.equal(input.handlers.has("pointerdown"),false);
assert.equal($("voiceComposeBtn").handlers.has("pointerdown"),false);
runTimers();assert.equal(recs.length,0);
assert.deepEqual(sends,[]);
""")


def test_touch_cancel_never_starts_recognizer_and_tap_focuses_synchronously(tmp_path):
    run(tmp_path, "window.webkitSpeechRecognition=Speech;", r"""
bindVoiceHold();
assert.equal(pointer("pointerdown",{pointerType:"mouse"}).prevented,false);
assert.equal(pointer("pointerdown",{isPrimary:false}).prevented,false);
assert.equal(pointer("pointerdown").prevented,true);
pointer("pointerup");runTimers();assert.equal(input.focusCount,1);assert.equal(recs.length,0);
pointer("pointerdown");pointer("pointercancel");runTimers();assert.equal(recs.length,0);
pointer("pointerdown");pointer("lostpointercapture");runTimers();assert.equal(recs.length,0);
pointer("pointerdown");doc.visibilityState="hidden";doc.dispatch("visibilitychange");
runTimers();assert.equal(recs.length,0);
doc.visibilityState="visible";pointer("pointerdown");window.dispatch("pagehide");runTimers();
assert.equal(recs.length,0);assert.deepEqual(sends,[]);
""")


def test_safari_early_onend_waits_for_release_and_joins_latest_results(tmp_path):
    run(tmp_path, "window.webkitSpeechRecognition=Speech;", r"""
bindVoiceHold();pointer("pointerdown");runTimers();assert.equal(recs.length,1);
const rec=recs[0];
rec.results("early");
rec.results("first ","latest");
assert.equal($("voiceHeard").textContent,"first latest");
rec.onend();assert.deepEqual(sends,[]);assert(voice.active);
pointer("pointerup");assert.deepEqual(sends,["first latest"]);
pointer("lostpointercapture");rec.onend();assert.deepEqual(sends,["first latest"]);
""")


def test_release_then_lost_capture_keeps_result_but_cancelled_or_old_instance_never_sends(tmp_path):
    run(tmp_path, "window.webkitSpeechRecognition=Speech;", r"""
bindVoiceHold();pointer("pointerdown");runTimers();const one=recs[0];
one.results("release");pointer("pointerup");assert.equal(one.stopped,1);
pointer("lostpointercapture");assert.equal(one.aborted,0);
one.onend();assert.deepEqual(sends,["release"]);
pointer("pointerdown");runTimers();const two=recs[1];two.results("discard");
pointer("pointercancel");assert.equal(two.aborted,1);
pointer("pointerdown");runTimers();const three=recs[2];three.results("new");
two.results("old stale");two.onend();two.onerror({error:"not-allowed"});
assert.equal($("voiceHeard").textContent,"new");assert.equal(three.aborted,0);
pointer("pointermove",{clientY:80});pointer("pointerup");assert.equal(three.aborted,1);
three.onend();assert.deepEqual(sends,["release"]);
""")


@pytest.mark.parametrize("change", [
    'scope={owner:"synthetic-b",sid:"one",epoch:2};',
    'scope={...scope,sid:"two",epoch:2};',
    'input.value="typed draft";',
    'state.pending.push({id:"late-file"});',
    'replyDraft={ref:"new-quote"};',
    'state.switching=true;',
    'state.authGen++;',
    'state.ready=false;',
    'state.uploading=true;',
])
def test_late_result_cannot_send_in_changed_account_session_or_draft(tmp_path, change):
    run(tmp_path, "window.webkitSpeechRecognition=Speech;", r"""
bindVoiceHold();pointer("pointerdown");runTimers();const rec=recs[0];
rec.results("private original");pointer("pointerup");
""" + change + r"""
rec.onend();assert.deepEqual(sends,[]);
assert.equal(voice.rec,null);assert.equal(rec.aborted,1);
""")


def test_route_invalidation_hook_cancels_armed_timer_and_aborts_active_engine(tmp_path):
    run(tmp_path, "window.webkitSpeechRecognition=Speech;", r"""
bindVoiceHold();pointer("pointerdown");retireVoiceOperations();runTimers();
assert.equal(recs.length,0);
pointer("pointerdown");runTimers();const rec=recs[0];rec.results("private");
retireVoiceOperations();assert.equal(rec.aborted,1);
rec.onend();pointer("pointerup");assert.deepEqual(sends,[]);
""")


def test_real_microphone_button_reuses_same_confirmed_touch_lease(tmp_path):
    run(tmp_path, "window.webkitSpeechRecognition=Speech;", r"""
const microphone=$("voiceComposeBtn");
microphone.classList.add("hidden");
bindVoiceHold();assert(!microphone.classList.contains("hidden"));
assert(pointer("pointerdown",{},microphone).prevented);
runTimers();assert.equal(recs.length,1);
recs[0].results("从麦克风");
recs[0].onend();assert.deepEqual(sends,[]);
pointer("pointerup",{},microphone);
assert.deepEqual(sends,["从麦克风"]);
pointer("pointerdown",{},microphone);
pointer("pointercancel",{},microphone);
runTimers();assert.equal(recs.length,1);
assert.deepEqual(sends,["从麦克风"]);
""")
