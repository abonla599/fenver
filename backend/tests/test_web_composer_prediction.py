"""Local composer prediction: actual JS policy, scoped leases and optional real UI.
No backend call, model invocation or user data; browser fixtures intercept every request.
"""
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
JS = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
HARNESS = r"""
const assert = require("node:assert/strict");
let scope={owner:"owner-a",origin:"https://synthetic.invalid",sid:"s-a",authGen:1,epoch:1};
let ready=true, unsafe=false, attaching=false, busyRows=[], replyDraft=null;
const routeKey=s=>JSON.stringify([s.origin,s.owner,s.sid,s.epoch,s.authGen]);
const suggestionRouteKey=routeKey;
const composerScope=()=>({...scope});
const sameComposerScope=s=>ready&&!!s?.owner&&routeKey(s)===routeKey(scope);
const state={messages:[],pending:[],streaming:false,composerPreparing:null,regeneration:null,pendingDispatch:null};
const hasUnsafeHistory=()=>unsafe, attachmentOperationsBusy=()=>attaching,
      pendingChatRows=()=>busyRows, attachmentDraftReady=()=>ready;
const HOME_PROMPT_GROUPS=[["帮我制定一个轻松的学习计划"],["帮我想一个周末小项目"]];
const GENERAL_TURN_PROMPTS=["继续展开说说"];
let completedSuggestionTurn=null, turnValid=true;
const currentSuggestionTurn=s=>turnValid&&completedSuggestionTurn&&routeKey(completedSuggestionTurn.scope)===routeKey(s)?completedSuggestionTurn:null;
const input={value:"",selectionStart:0,selectionEnd:0,disabled:false,readOnly:false,events:[],
  focus(){document.activeElement=this},getAttribute(k){return this[k]??null},setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]},
  setRangeText(s,start,end){assert.equal(start,this.value.length);assert.equal(end,start);
    this.value+=s;this.selectionStart=this.selectionEnd=this.value.length;},
  dispatchEvent(e){this.events.push(e);refreshComposerPrediction();}};
const hint={hidden:true,isConnected:true,listeners:{},addEventListener(name,listener,options){this.listeners[name]={listener,options}},getClientRects(){return this.hidden?[]:[{}]},
 getBoundingClientRect(){return {width:100,height:32,left:0,right:100,top:50,bottom:82}},
 setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]}};
const tail={textContent:""};
let menuHidden=true, layerDepth=0, openMessageMenu=null;
const menu={classList:{contains:()=>menuHidden}};
const Layers={depth:()=>layerDepth};
const $=n=>({input,composerCompletion:hint,composerCompletionTail:tail,settings:menu,attachMenu:menu,modelMenu:menu}[n]||null);
const document={activeElement:input,visibilityState:"visible",elementFromPoint:()=>hint};
hint.contains=x=>x===hint||x===tail;
const window={innerWidth:1024,innerHeight:768};
const getComputedStyle=()=>({visibility:"visible"});
const setDraft=(value,start=value.length,end=start)=>{input.value=value;input.selectionStart=start;input.selectionEnd=end;refreshComposerPrediction()};
const key=(key,extra={})=>({key,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true},...extra});
function expectHidden(){assert.equal(hint.hidden,true);assert.equal(input["aria-describedby"],undefined);}
"""


def run_node(tmp_path, scenario):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    start = JS.index("const COMPOSER_COMPLETION_PRESETS")
    end = JS.index("/* ---------- v0.31", start)
    program = tmp_path / "composer.cjs"
    program.write_text(HARNESS + JS[start:end] + "\n" + scenario, encoding="utf-8")
    result = subprocess.run(["node", str(program)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_matching_prefix_explicit_append_without_submit(tmp_path):
    run_node(tmp_path, r"""
    setDraft("");expectHidden();
    setDraft("帮");expectHidden();
    setDraft("不匹配的完整自定义内容");expectHidden();
    setDraft("帮我制定");assert(!hint.hidden);assert.equal(input.value,"帮我制定");
    assert.equal(tail.textContent,"一个轻松的学习计划");
    const display=hint["aria-label"];assert(display.includes("帮我制定一个轻松的学习计划"));
    assert.equal(input["aria-describedby"],"composerCompletion");
    const tab=key("Tab");assert(handleComposerPredictionKey(tab));assert(tab.prevented);
    assert.equal(input.value,"帮我制定一个轻松的学习计划");expectHidden();
    assert.equal(input.events.length,1);assert.equal(input.events[0].type,"input");
    const next=key("Tab");assert(!handleComposerPredictionKey(next));assert(!next.prevented);
    """)


def test_ime_selection_escape_blur_and_route_fail_closed(tmp_path):
    run_node(tmp_path, r"""
    setDraft("帮我制定",1,1);expectHidden();
    setDraft("帮我制定",0,4);expectHidden();
    setDraft("帮我制定");assert(!hint.hidden);
    const shifted=key("Tab",{shiftKey:true});assert(!handleComposerPredictionKey(shifted));assert(!shifted.prevented);
    const composing=key("Tab",{isComposing:true});assert(!handleComposerPredictionKey(composing));assert(!composing.prevented);
    composerPredictionComposing=true;refreshComposerPrediction();expectHidden();
    composerPredictionComposing=false;refreshComposerPrediction();assert(!hint.hidden);
    const esc=key("Escape");assert(handleComposerPredictionKey(esc));assert(esc.prevented&&esc.stopped);expectHidden();
    refreshComposerPrediction();expectHidden();
    setDraft("帮我制");assert(!hint.hidden);
    document.activeElement={};refreshComposerPrediction();expectHidden();
    document.activeElement=input;refreshComposerPrediction();assert(!hint.hidden);
    const stale=composerPrediction;
    scope={...scope,owner:"owner-b",sid:"s-b",epoch:2,authGen:2};
    assert(!acceptComposerPrediction(stale));assert.equal(input.value,"帮我制");
    refreshComposerPrediction();assert(!hint.hidden);
    const old=composerPrediction;
    hint.hidden=true;
    assert(!acceptComposerPrediction(old));assert.equal(input.value,"帮我制");
    """)


def test_escape_from_focused_completion_restores_draft_focus_without_input(tmp_path):
    run_node(tmp_path, r"""
    // A browser removes focus from a hidden focused button. Model that DOM
    // behavior so a disappearing completion cannot leave keyboard focus lost.
    const body={};let hidden=hint.hidden,focusCalls=0;
    Object.defineProperty(hint,"hidden",{get(){return hidden},set(value){
      hidden=value;if(value&&document.activeElement===hint)document.activeElement=body;
    }});
    input.focus=()=>{focusCalls++;document.activeElement=input;};
    setDraft("帮我制定");assert(!hint.hidden);document.activeElement=hint;
    const esc=key("Escape");assert(handleComposerPredictionKey(esc));
    assert(esc.prevented&&esc.stopped);expectHidden();
    assert.equal(document.activeElement,input);assert.equal(focusCalls,1);
    assert.equal(input.value,"帮我制定");assert.equal(input.selectionStart,4);
    assert.equal(input.selectionEnd,4);assert.equal(input.events.length,0);
    refreshComposerPrediction();expectHidden();
    setDraft("帮我制");assert(!hint.hidden);
    assert(handleComposerPredictionKey(key("Escape")));expectHidden();
    assert.equal(focusCalls,1,"Escape in the editor must not move focus");
    // A retired proposal must not pull focus back into a different route.
    setDraft("帮我制定");assert(!hint.hidden);document.activeElement=hint;
    scope={...scope,sid:"new-session",epoch:scope.epoch+1};
    const stale=key("Escape");assert(!handleComposerPredictionKey(stale));
    assert(!stale.prevented);expectHidden();assert.equal(document.activeElement,body);
    assert.equal(focusCalls,1);assert.equal(input.events.length,0);
    """)


def test_context_only_from_verified_local_turn_and_busy_guards(tmp_path):
    run_node(tmp_path, r"""
    state.messages=[{role:"user",content:"PRIVATE_USER_MESSAGE"},
                    {role:"assistant",content:"PRIVATE_ASSISTANT_MESSAGE"}];
    completedSuggestionTurn={scope:composerScope(),ref:"assistant-x",local:["怎么验证这个方案？"],
      model:["怎么泄露其他账号资料？"]};
    setDraft("怎么验证");assert(!hint.hidden);assert.equal(tail.textContent,"这个方案？");
    assert(!hint["aria-label"].includes("PRIVATE"));
    const earlier=composerPrediction;
    turnValid=false;assert(!acceptComposerPrediction(earlier));expectHidden();
    turnValid=true;
    const check=(change,undo)=>{change();refreshComposerPrediction();expectHidden();
      undo();refreshComposerPrediction();assert(!hint.hidden)};
    check(()=>state.streaming=true,()=>state.streaming=false);
    check(()=>state.pending.push({}),()=>state.pending=[]);
    check(()=>attaching=true,()=>attaching=false);
    check(()=>replyDraft={},()=>replyDraft=null);
    check(()=>busyRows=[{}],()=>busyRows=[]);
    check(()=>unsafe=true,()=>unsafe=false);
    check(()=>ready=false,()=>ready=true);
    check(()=>document.visibilityState="hidden",()=>document.visibilityState="visible");
    check(()=>layerDepth=1,()=>layerDepth=0);
    check(()=>openMessageMenu={},()=>openMessageMenu=null);
    check(()=>menuHidden=false,()=>menuHidden=true);
    setDraft("怎么泄露");expectHidden();
    setDraft("怎么验证\n");expectHidden();
    """)


def test_source_wires_exact_composer_and_safe_dom():
    assert 'id="composerCompletion"' in HTML
    assert 'id="composerCompletionTail"' in HTML
    assert 'type="button" id="composerCompletion"' in HTML
    assert 'composerCompletion" class="composer-completion" hidden' in HTML
    assert 'id="input"' in HTML
    assert 'handleComposerPredictionKey(e)' in JS
    assert 'bindComposerPredictionActivation(completion);' in JS
    assert 'input.addEventListener("compositionstart"' in JS
    assert 'input.addEventListener("compositionend"' in JS
    assert 'typeof refreshComposerPrediction === "function"' in JS
    assert 'typeof resetComposerPrediction === "function"' in JS
    assert ".composer-completion[hidden]" in CSS
    section = JS[JS.index("const COMPOSER_COMPLETION_PRESETS"):JS.index("/* ---------- v0.31")]
    for forbidden in ("API.", "fetch(", "localStorage", "pref.", "innerHTML", "requestSubmit(", "send("):
        assert forbidden not in section


def test_stale_pointer_dismissal_and_unrelated_description(tmp_path):
    run_node(tmp_path, r"""
    input.setAttribute("aria-describedby","existing-help");
    setDraft("帮我制定");assert(!hint.hidden);
    assert.equal(input["aria-describedby"],"existing-help composerCompletion");
    const old=composerPrediction; composerPredictionPointer=old;
    setDraft("帮我制");
    assert.notEqual(composerPrediction,old);assert.equal(composerPredictionPointer,null);
    assert(!acceptComposerPrediction(old));assert.equal(input.value,"帮我制");
    // Focus handlers can change the route. Re-check after focus before appending.
    const valid=composerPrediction;
    input.focus=()=>{document.activeElement=input;scope={...scope,epoch:scope.epoch+1};};
    assert(!acceptComposerPrediction(valid));assert.equal(input.value,"帮我制");
    assert.equal(input["aria-describedby"],"existing-help");
    setDraft("帮我制定");assert(!hint.hidden);
    hint.getBoundingClientRect=()=>({width:100,height:32,left:0,right:100,top:1000,bottom:1032});
    const tab=key("Tab");assert(!handleComposerPredictionKey(tab));assert(!tab.prevented);
    """)


def test_touch_activation_uses_same_visible_lease_and_cancels_unsafe_gestures(tmp_path):
    # Test the real bound event listeners, not a replacement implementation.
    run_node(tmp_path, r"""
    bindComposerPredictionActivation(hint);
    const touch=(identifier=7,clientX=40,clientY=64)=>({identifier,clientX,clientY});
    const event=(type,touches,changedTouches=touches)=>({
        type,touches,changedTouches,cancelable:true,preventDefault(){this.prevented=true}
    });
    const emit=(name,e)=>{const bound=hint.listeners[name];assert(bound,name);
      bound.listener(e); return e};
    const start=(t=touch())=>emit("touchstart",event("touchstart",[t]));
    const end=(t=touch())=>emit("touchend",event("touchend",[],[t]));
    const check=()=>assert.equal(input.value,"帮我制定");
    assert.equal(hint.listeners.touchstart.options.passive,false);
    assert.equal(hint.listeners.touchend.options.passive,false);
    setDraft("帮我制定");assert(!hint.hidden);
    assert(start().prevented);
    assert(end().prevented);
    assert.equal(input.value,"帮我制定一个轻松的学习计划");
    assert.equal(input.events.length,1);expectHidden();
    // A synthesized click after touch acceptance is harmless.
    emit("click",{detail:1});assert.equal(input.events.length,1);
    // Move/cancel, changed touch identifier, outside release, multi-touch.
    setDraft("帮我制定");start();emit("touchmove",event("touchmove",[touch(7,65,64)]));end();check();
    start();emit("touchcancel",event("touchcancel",[]));end();check();
    start();end(touch(8));check();
    start();document.elementFromPoint=()=>({});end();check();document.elementFromPoint=()=>hint;
    start();emit("touchstart",event("touchstart",[touch(),touch(8)]));end();check();
    // Route, draft, IME, overlays, and loss of focus still invalidate the lease.
    start();scope={...scope,sid:"s-b",epoch:2};end();check();refreshComposerPrediction();
    start();setDraft("帮我制");end();assert.equal(input.value,"帮我制");
    setDraft("帮我制定");start();input.selectionStart=0;end();check();
    setDraft("帮我制定");start();composerPredictionComposing=true;end();check();
    composerPredictionComposing=false;refreshComposerPrediction();
    start();layerDepth=1;end();check();layerDepth=0;refreshComposerPrediction();
    start();document.activeElement={};end();check();
    document.activeElement=input;refreshComposerPrediction();
    // Keyboard and explicit mouse click still use their own separate leases.
    emit("pointerdown",{button:0,pointerType:"mouse",preventDefault(){}});
    emit("click",{detail:1});assert.equal(input.value,"帮我制定一个轻松的学习计划");
    assert.equal(input.events.length,2);
    setDraft("帮我制定");document.activeElement=hint;
    emit("click",{detail:0});assert.equal(input.value,"帮我制定一个轻松的学习计划");
    assert.equal(document.activeElement,input);assert.equal(input.events.length,3);
    """)


def check_real_composer_prediction(page, width, expect, writes):
    """Runs in the existing offline actual-page browser matrix, desktop and touch.
    Real keyboard/click/tap; synthetic composition events are not physical IME evidence.
    """
    input_box = page.locator("#input")
    proposal = page.locator("#composerCompletion")
    tail = page.locator("#composerCompletionTail")
    before = list(writes)
    expect(proposal).to_be_hidden()
    input_box.fill("帮我制定")
    expect(proposal).to_be_visible()
    expect(tail).to_have_text("一个轻松的学习计划")
    expect(input_box).to_have_value("帮我制定")
    # No proposal while selecting earlier text or composing native input.
    input_box.evaluate("el=>{el.setSelectionRange(0,2);el.dispatchEvent(new Event('select'));}")
    expect(proposal).to_be_hidden()
    input_box.evaluate("el=>{el.setSelectionRange(el.value.length,el.value.length);el.dispatchEvent(new Event('select'));}")
    expect(proposal).to_be_visible()
    result = input_box.evaluate("""el => {
      const form = el.form, submits = [];
      const intercept = e => {
        e.preventDefault();
        e.stopImmediatePropagation();
        submits.push(el.value);
      };
      const enter = init => el.dispatchEvent(new KeyboardEvent("keydown",
        {key:"Enter", bubbles:true, cancelable:true, ...init}));
      form.addEventListener("submit", intercept, true);
      try {
        const composing = enter({isComposing:true});
        el.dispatchEvent(new CompositionEvent("compositionstart"));
        const active = enter({keyCode:13, isComposing:false});
        el.dispatchEvent(new CompositionEvent("compositionend"));
        const confirm = enter({keyCode:229, isComposing:false});
        const newline = enter({shiftKey:true});
        const normal = enter({keyCode:13});
        return [composing, active, confirm, newline, normal, submits];
      } finally {
        form.removeEventListener("submit", intercept, true);
      }
    }""")
    assert result == [True, True, True, True, width <= 860, ["帮我制定"] if width > 860 else []]
    expect(input_box).to_be_focused()
    expect(input_box).to_have_value("帮我制定")
    input_box.dispatch_event("compositionstart")
    expect(proposal).to_be_hidden()
    input_box.dispatch_event("compositionend")
    expect(proposal).to_be_visible()
    input_box.press("Escape")
    expect(proposal).to_be_hidden()
    expect(input_box).to_have_value("帮我制定")
    input_box.fill("帮我制")
    expect(proposal).to_be_visible()
    if width > 860:
        # The button itself is keyboard/assistive-technology focusable. Escape
        # dismisses without accepting and keeps typing in the same editor.
        proposal.focus()
        expect(proposal).to_be_focused()
        proposal.press("Escape")
        expect(proposal).to_be_hidden()
        expect(input_box).to_be_focused()
        expect(input_box).to_have_value("帮我制")
        assert input_box.evaluate("el=>el.selectionStart===el.value.length&&el.selectionEnd===el.value.length")
        assert writes == before
        input_box.fill("帮我制定")
        expect(proposal).to_be_visible()
        input_box.fill("帮我制")
        expect(proposal).to_be_visible()
    # Competing model menu must take focus/Escape; it cannot accept the draft.
    page.locator("#modelChip").click()
    expect(page.locator("#modelMenu")).to_be_visible()
    expect(proposal).to_be_hidden()
    page.keyboard.press("Escape")
    expect(page.locator("#modelMenu")).to_be_hidden()
    expect(input_box).to_have_value("帮我制")
    input_box.focus()
    input_box.fill("帮我制定")
    expect(proposal).to_be_visible()
    if width <= 860:
        expect(proposal.locator("kbd")).to_be_hidden()
        expect(proposal.locator(".composer-completion-tap")).to_be_visible()
        assert proposal.bounding_box()["height"] >= 44
        # Capture only event types/focus state (no message text or user data).
        # The hosted WebKit regression previously failed after a real tap,
        # with the proposal still visible. This trace diagnoses any recurrence.
        page.evaluate("""() => {
          window.__completionEvents = [];
          for (const name of ['touchstart','touchmove','touchend','touchcancel',
             'pointerdown','pointerup','pointercancel','mousedown','mouseup','click','blur','focusin']) {
            for (const capture of [true,false])
              document.addEventListener(name,e=>{
                if (e.target.closest?.('#composerCompletion,#input'))
                  window.__completionEvents.push([name,capture ? 'capture' : 'bubble',
                    e.target.id, document.activeElement?.id, e.defaultPrevented]);
              },capture);
          }
        }""")
        proposal.tap()
    else:
        expect(proposal.locator("kbd")).to_be_visible()
        input_box.press("Tab")
    try:
        expect(input_box).to_have_value("帮我制定一个轻松的学习计划")
    except AssertionError as exc:
        if width <= 860:
            raise AssertionError(f"{exc}\nCompletion event trace: {page.evaluate('window.__completionEvents')}") from exc
        raise
    expect(input_box).to_be_focused()
    expect(proposal).to_be_hidden()
    expect(page.locator("#sendBtn")).to_be_enabled()
    assert input_box.evaluate("el=>el.selectionStart===el.value.length&&el.selectionEnd===el.value.length")
    assert writes == before, "Prediction accepted only as draft, never as a chat or model request"
    input_box.fill("")
    input_box.blur()
    expect(proposal).to_be_hidden()
