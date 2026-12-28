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
const hint={hidden:true,isConnected:true,getClientRects(){return this.hidden?[]:[{}]},
 getBoundingClientRect(){return {width:100,height:32,left:0,right:100,top:50,bottom:82}},
 setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]}};
const tail={textContent:""};
let menuHidden=true, layerDepth=0, openMessageMenu=null;
const menu={classList:{contains:()=>menuHidden}};
const Layers={depth:()=>layerDepth};
const $=n=>({input,composerCompletion:hint,composerCompletionTail:tail,settings:menu,attachMenu:menu,modelMenu:menu}[n]||null);
const document={activeElement:input,visibilityState:"visible"};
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
    input_box.dispatch_event("compositionstart")
    expect(proposal).to_be_hidden()
    input_box.dispatch_event("compositionend")
    expect(proposal).to_be_visible()
    input_box.press("Escape")
    expect(proposal).to_be_hidden()
    expect(input_box).to_have_value("帮我制定")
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
        proposal.tap()
    else:
        expect(proposal.locator("kbd")).to_be_visible()
        input_box.press("Tab")
    expect(input_box).to_have_value("帮我制定一个轻松的学习计划")
    expect(input_box).to_be_focused()
    expect(proposal).to_be_hidden()
    expect(page.locator("#sendBtn")).to_be_enabled()
    assert input_box.evaluate("el=>el.selectionStart===el.value.length&&el.selectionEnd===el.value.length")
    assert writes == before, "Prediction accepted only as draft, never as a chat or model request"
    input_box.fill("")
    input_box.blur()
    expect(proposal).to_be_hidden()
