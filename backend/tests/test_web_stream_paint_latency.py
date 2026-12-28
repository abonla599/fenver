"""Exercise ordinary Web stream painting with deterministic clock and viewport.

The real runStream and persistCurrent code receive synthetic frames. No browser
timings, network, model invocation or production data are claimed.
"""
from pathlib import Path
import os
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run_node(tmp_path, script):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    path = tmp_path / "paint-fixture.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run([node, str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def real_stream_source():
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    return (app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")] +
            app[app.index("const STREAM_PAINT_MS ="):app.index("/* 停止是一个")])


@pytest.mark.parametrize("scenario", [
    "terminal", "reading_terminal", "first_terminal", "trace_only", "cancelled", "failed",
    "stale_scope", "stale_controller", "detached_node",
])
def test_stream_paints_tail_before_history_and_ignores_stale_or_unchanged_frames(tmp_path, scenario):
    run_node(tmp_path, r"""
const assert = require('node:assert/strict');
const pref = {sessionId:'session-a',userId:'owner'};
global.location = {origin:'https://fixture.invalid'};
const classList = () => ({
  values:new Set(), add(v){this.values.add(v)}, remove(v){this.values.delete(v)},
  contains(v){return this.values.has(v)}
});
let text='', writes=0, writtenChars=0, scrollWrites=0, scrollTop=695, tracePaints=0, renders=0;
const body = {classList:classList(),attrs:new Map(),
  setAttribute(k,v){this.attrs.set(k,v)},removeAttribute(k){this.attrs.delete(k)},
  get textContent(){return text},set textContent(v){writes++;writtenChars+=v.length;text=v}};
const node = {classList:classList(),querySelector(){return body}};
node.classList.add('msg');
const host = {
  clientHeight:300, get scrollHeight(){return 1000+text.length},
  get scrollTop(){return scrollTop},
  set scrollTop(v){scrollWrites++;scrollTop=Math.min(v,this.scrollHeight-this.clientHeight)},
  querySelector(){return {children:[node]}}
};
const generic = {classList:classList(),focus(){}};
const $=id=>id==='messages'?host:generic;
const user={role:'user',content:'question'};
const holder={role:'assistant',content:'',trace:[]};
const state={messages:[user,holder],lastUsageBySession:{},providers:[],streaming:false};
let chunk, opts, finish, fail, settle, historyRequests=0;
const API={
  streamChat(o,c){opts=o;chunk=c;return new Promise((r,j)=>{finish=r;fail=j})},
  getSession(){historyRequests++;return new Promise(r=>settle=r)}
};
const closeMessageMenu=()=>{},traceTickStart=()=>{},traceTickStop=()=>{},stashKeyboardAfterSend=()=>{};
const closePendingTrace=()=>{},paintTrace=()=>{tracePaints++};
const budgetProviderId=()=>'p',currentProvider=()=>({id:'p'}),clientContextK=()=>({known:1});
const outbound=()=>[],thinkingLevelForSend=()=>'',accumulateTrace=(h,e)=>e.type==='thinking';
const updateSendEnabled=()=>{},renderContextRing=()=>{},isTouchPrimary=()=>true,needsAuth=()=>false;
const setStatus=()=>{},hydrateImageUrls=async()=>{},loadSessions=async()=>{};
const renderMessages=()=>{renders++};
// Manual fake clock proves an unpainted 50 ms window can exist at settlement.
let nextTimer=0;
const timers=new Map();
global.setTimeout=(fn,delay)=>{assert.equal(delay,50);timers.set(++nextTimer,fn);return nextTimer};
global.clearTimeout=id=>timers.delete(id);
const tick=()=>{const due=[...timers.values()];timers.clear();due.forEach(fn=>fn())};
""" + real_stream_source() + r"""
(async()=>{
 const run=runStream(holder);
 opts.onEvent({type:'start',message_id:'answer-id',user_message_ref:'user-ref'});
 const scenario=""" + repr(scenario) + r""";
 if(['stale_scope','stale_controller','detached_node'].includes(scenario)){
   chunk('old scoped text');
   assert.equal(timers.size,1);
   // The user switches before the scheduled paint. New session happens to be
   // near-bottom (but not exactly bottom); old frame cannot move its viewport.
   if(scenario==='stale_scope'){
     pref.sessionId='session-b';messageViewEpoch++;
     state.messages=[{role:'user',content:'other session'}];
   } else if(scenario==='stale_controller') state.controller=new AbortController();
   else body.isConnected=false;
   scrollTop=650;
   tick();
   assert.equal(writes,0,'old holder wrote into its detached body after scope switch');
   assert.equal(scrollWrites,0,'old stream moved the new viewport');
   assert.equal(scrollTop,650);
   finish({status:'completed',message_id:'answer-id'});
   if(scenario==='detached_node'){
     await Promise.resolve();
     assert.equal(writes,0,'detached terminal must not publish to old DOM');
     assert.equal(scrollWrites,0);
     assert.equal(historyRequests,1);
     settle({session_id:'session-a',messages:[
       {role:'user',content:'question',message_ref:'user-ref'},
       {role:'assistant',content:'old scoped text',message_ref:'answer-ref',message_id:'answer-id'}
     ]});
     assert.equal((await run).normal,true);
     assert.equal(renders,1);
   } else {
     assert.equal((await run).normal,false);
     assert.equal(historyRequests,0);
     assert.equal(renders,0);
   }
   return;
 }
 const initial=scenario==='first_terminal'?'':scenario==='trace_only'?'长答复\n'.repeat(5000):'首段\n';
 if(initial){
   chunk(initial);
   tick();
   assert.equal(text,initial);
 }
 if(scenario==='trace_only'){
   const before=writes, priorChars=writtenChars, priorTrace=tracePaints;
   for(let i=0;i<10;i++){
     opts.onEvent({type:'thinking',text:'工具进度'+i});
     tick();
   }
   assert.equal(tracePaints-priorTrace,10,'trace panels must remain responsive');
   assert.equal(writes-before,0,'trace-only windows must not rewrite unchanged long answer');
   assert.equal(writtenChars-priorChars,0,'no repeated 20,000-character DOM writes');
 }
 if(scenario==='reading_terminal'){
   scrollTop=210;
 }
 const prevTop=scrollTop, beforeTail=writes;
 chunk('最后一段');
 assert.equal(timers.size,1); // terminal arrives before next paint
 const canonical=initial+'最后一段';
 const cancelled=scenario==='cancelled', failed=scenario==='failed';
 if(failed) fail(Object.assign(Error('synthetic provider error'),{kind:'error'}));
 else finish({message_id:'answer-id',status:cancelled?'cancelled':'completed',full_text:canonical});
 const pendingText=canonical+(cancelled?'\n\n_（已停止生成）_':failed?'\n\n⚠️ synthetic provider error':'');
 await Promise.resolve();await Promise.resolve();
 assert.equal(historyRequests,1,'history reconciliation should still run');
 assert.equal(timers.size,0,'terminal must cancel pending timer');
 assert.equal(text,pendingText,'tail cannot disappear while waiting for canonical history');
 assert.equal(writes-beforeTail,1,'terminal flush should paint exactly once');
 assert.equal(body.classList.contains('is-streaming'),true,'literal line breaks retained while awaiting history');
 assert.equal(body.attrs.get('data-live'),'1','no highlight scan before final canonical markup');
 if(scenario==='reading_terminal') assert.equal(scrollTop,prevTop,'reading must not jump');
 else assert.equal(scrollTop,host.scrollHeight-host.clientHeight,'bottom following remains attached');
 assert.equal(renders,0,'no speculative full rerender before confirmed response');
 settle({session_id:'session-a',messages:[
  {role:'user',content:'question',message_ref:'user-ref'},
  ...(failed?[]:[{role:'assistant',content:canonical,message_ref:'answer-ref',message_id:'answer-id'}])
 ]});
 const result=await run;
 assert.equal(result.normal,!cancelled&&!failed);
 assert.equal(renders,1,'canonical final rendering must still happen');
 assert.equal(body.classList.contains('is-streaming'),false);
 assert.equal(body.attrs.has('data-live'),false);
 if(failed){
   assert.equal(state.messages[1].ref_unverified,true);
   assert.equal(state.messages[1].content,pendingText);
 } else {
   assert.equal(state.messages[1].message_ref,'answer-ref');
   assert.equal(state.messages[1].content,canonical);
 }
})().catch(e=>{console.error(e);process.exit(1)});
""")


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_real_browser_keeps_stream_tail_and_linebreaks_during_delayed_history(engine):
    """Real DOM/CSS with a controllable synthetic stream and history promise.

    Invokes the production ordinary stream function (not the API transport);
    history/trace/network are test fixtures. No external requests are allowed.
    """
    required = os.getenv("FENVER_REQUIRE_WEB_BROWSER") == "1"

    def unavailable(reason):
        if required:
            pytest.fail(f"Required {engine} paint validation unavailable: {reason}")
        pytest.skip(f"{engine} paint validation unavailable: {reason}")

    try:
        import playwright.sync_api as pw
    except ImportError:
        unavailable("Playwright missing")
    override = os.getenv(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
    if not override and not os.getenv("PLAYWRIGHT_BROWSERS_PATH") and not (
            Path.home() / ".cache/ms-playwright").is_dir():
        unavailable("browser cache missing")
    with pw.sync_playwright() as p:
        bt = getattr(p, engine)
        executable = Path(override or bt.executable_path)
        if not executable.is_file():
            unavailable("browser executable missing")
        browser = bt.launch(executable_path=str(executable), headless=True)
        try:
            context = browser.new_context(viewport={"width": 500, "height": 850},
                                          service_workers="block", reduced_motion="reduce")
            external, errors = [], []

            def block_request(route):
                external.append(route.request.url)
                route.abort()

            context.route("**/*", block_request)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_content("""<!DOCTYPE html><meta charset="utf-8">
                <div id="messages" class="messages" style="height:240px;overflow-y:auto">
                  <div class="messages-inner">
                    <div class="msg user" style="min-height:600px"><div class="msg-body">Question</div></div>
                    <div class="msg assistant"><div class="msg-body"></div></div>
                  </div>
                </div>
                <button id="stopBtn">Stop</button><button id="sendBtn">Send</button>
                <input id="input">""")
            page.add_style_tag(content=(STATIC / "style.css").read_text(encoding="utf-8"))
            page.evaluate(r"""() => {
const pref={sessionId:'s',userId:'owner'};
const user={role:'user',content:'Question'};
const holder={role:'assistant',content:'',trace:[]};
const state={messages:[user,holder],lastUsageBySession:{},providers:[],streaming:false};
const $=id=>document.getElementById(id);
const host=$('messages'), body=host.querySelector('.msg.assistant .msg-body');
let chunk, opts, finish, settle, requested=0, renders=0, tracePaints=0, mutations=0;
const API={
 streamChat(o,c){opts=o;chunk=c;return new Promise(r=>finish=r)},
 getSession(){requested++;return new Promise(r=>settle=r)}
};
const traceTickStart=()=>{},traceTickStop=()=>{},stashKeyboardAfterSend=()=>{},closePendingTrace=()=>{};
const paintTrace=()=>{tracePaints++},budgetProviderId=()=>'p',currentProvider=()=>({id:'p'});
const clientContextK=()=>({known:1}),outbound=()=>[],thinkingLevelForSend=()=>'';
const accumulateTrace=(h,e)=>e.type==='thinking',updateSendEnabled=()=>{},renderContextRing=()=>{};
const isTouchPrimary=()=>true,needsAuth=()=>false,setStatus=()=>{},hydrateImageUrls=async()=>{},loadSessions=async()=>{};
const renderMessages=()=>{renders++}; // final Markdown is covered by the existing full-render contracts
""" + real_stream_source() + r"""
const prefix='长答案中的一行\n'.repeat(20);
const answer=prefix+'最后一行';
const observer=new MutationObserver(items=>{mutations+=items.filter(x=>x.type==='childList'||x.type==='characterData').length});
observer.observe(body,{childList:true,characterData:true,subtree:true});
host.scrollTop=host.scrollHeight;
const run=runStream(holder);
opts.onEvent({type:'start',message_id:'answer-id',user_message_ref:'user-ref'});
chunk(prefix);
window.paintFixture={
 read(){return {text:body.textContent,whiteSpace:getComputedStyle(body).whiteSpace,requested,
  renders,tracePaints,mutations,top:host.scrollTop,max:host.scrollHeight-host.clientHeight,
  live:body.getAttribute('data-live'),ref:state.messages[1]?.message_ref}},
 prefix,answer,
 trace(){opts.onEvent({type:'thinking',text:'合成思考'})},
 readHistory(){host.scrollTop=60},
 finish(){chunk('最后一行');finish({message_id:'answer-id',status:'completed',full_text:answer})},
 settle(){settle({session_id:'s',messages:[
   {role:'user',content:'Question',message_ref:'user-ref'},
   {role:'assistant',content:answer,message_ref:'answer-ref',message_id:'answer-id'}
 ]});return run}
};
}""")
            page.wait_for_function("paintFixture.read().text===paintFixture.prefix")
            initial = page.evaluate("paintFixture.read()")
            assert abs(initial["top"] - initial["max"]) <= 1
            page.evaluate("paintFixture.trace()")
            page.wait_for_function("n=>paintFixture.read().tracePaints>n", arg=initial["tracePaints"])
            unchanged = page.evaluate("paintFixture.read()")
            assert unchanged["mutations"] == initial["mutations"], unchanged
            page.evaluate("paintFixture.readHistory()")
            old_top = page.evaluate("paintFixture.read().top")
            assert old_top == 60
            # Both last chunk and terminal use one JS task; the timer cannot
            # run before finally. Hold the history Promise open deterministically.
            page.evaluate("paintFixture.finish()")
            page.wait_for_function("paintFixture.read().requested===1")
            pending = page.evaluate("paintFixture.read()")
            assert pending["text"] == page.evaluate("paintFixture.answer")
            assert pending["whiteSpace"] == "pre-wrap" and pending["live"] == "1"
            assert pending["top"] == old_top and pending["renders"] == 0, pending
            result = page.evaluate("paintFixture.settle()")
            settled = page.evaluate("paintFixture.read()")
            assert result["normal"] and settled["ref"] == "answer-ref"
            assert settled["renders"] == 1 and settled["live"] is None
            assert not errors and not external, (errors, external)
            context.close()
        finally:
            browser.close()
