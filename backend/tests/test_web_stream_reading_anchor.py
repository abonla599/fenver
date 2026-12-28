"""Actual ordinary-stream settlement with deterministic, synthetic layout geometry.

No live account, provider, browser or filesystem attachment is used.
"""
import pytest

from test_web_canonical_stream_settlement import STATIC, run_node


@pytest.mark.parametrize("scenario", ["reading", "inserting", "removed", "following", "stale"])
def test_stream_terminal_respects_viewport_policy(tmp_path, scenario):
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    helpers = app[app.index("const MESSAGE_REACTIONS ="):app.index("function closeMessageMenu(")]
    render = app[app.index("function renderMessages("):app.index("function emptyState(")]
    stream = app[app.index("const STREAM_PAINT_MS ="):app.index("/* 停止是一个")]
    run_node(tmp_path, """
const assert=require('node:assert/strict');
const pref={sessionId:'s',userId:'owner'};
global.location={origin:"https://fixture.invalid"};
const state={messages:[],lastUsageBySession:{},providers:[],streaming:false};
let top=0, inner=null, host, settlement, requested=0;
const classList={add(){},remove(){},contains(name){return name==='msg'}};
const body={classList,setAttribute(){},removeAttribute(){},textContent:''};
const rowHeight=m=>m.content==='old first expanded' ? 170 : m.content==='final answer' ? 260 : 100;
function makeInner(){
 const node={children:[],className:'',
  appendChild(n){this.children.push(n);},querySelectorAll(){return this.children},
  querySelector(sel){const i=sel.match(/data-index="(\\d+)"/);return i?this.children.find(n=>n.dataset.index===i[1]):null}};
 return node;
}
host={clientHeight:300,parentElement:{classList},
 get scrollHeight(){return inner?.children.reduce((n,r)=>n+r.height,0)||0},
 get scrollTop(){return top},
 set scrollTop(v){top=Math.max(0,Math.min(v,Math.max(0,this.scrollHeight-this.clientHeight)))},
 set innerHTML(v){inner=null;top=0},
 appendChild(n){inner=n},querySelector(){return inner},
 querySelectorAll(){return inner?.children||[]},
 getBoundingClientRect(){return {top:20,bottom:320}}
};
const document={createElement:makeInner};
function messageNode(m,i){
 const node={dataset:{index:String(i)},height:rowHeight(m),classList,querySelector(){return body},
 getBoundingClientRect(){const y=20+inner.children.slice(0,inner.children.indexOf(node)).reduce((n,r)=>n+r.height,0)-top;
  return {top:y,bottom:y+node.height}}};
 return node;
}
const element={classList,focus(){}};
const $=id=>id==='messages'?host:element;
const closeMessageMenu=()=>{},syncTopTitle=()=>{},
 pendingChatRows=()=>[],mountOrphanedAnsweredEditDrafts=()=>{},renderSuggestions=()=>{},
 renderPendingChatRows=()=>{},renderContextRing=()=>{};
const traceTickStart=()=>{},traceTickStop=()=>{},stashKeyboardAfterSend=()=>{},
 closePendingTrace=()=>{},paintTrace=()=>{},loadSessions=async()=>{};
const budgetProviderId=()=>'p',currentProvider=()=>({id:'p'}),clientContextK=()=>({known:1});
const outbound=()=>[],thinkingLevelForSend=()=>'',accumulateTrace=()=>false,updateSendEnabled=()=>{};
const isTouchPrimary=()=>true,needsAuth=()=>false,setStatus=()=>{},hydrateImageUrls=async()=>{};
const history=Array.from({length:5},(_,i)=>({role:i%2?'assistant':'user',message_ref:'old-'+i,content:'old '+i}));
const local={role:'user',content:'question'},holder={role:'assistant',content:'',trace:[]};
state.messages=[...history,local,holder];
const remote=[{...history[0],content:'old first expanded'},...history.slice(1),
 {role:'user',content:'question',message_ref:'user-ref'},
 {role:'assistant',content:'final answer',message_id:'answer-id',message_ref:'answer-ref'}];
const API={
 streamChat:async(opts,chunk)=>{
  opts.onEvent({type:'start',message_id:'answer-id',user_message_ref:'user-ref'});
  chunk('final answer');return {message_id:'answer-id',status:'completed',full_text:'final answer'};
 },
 getSession:()=>{requested++;return new Promise(r=>settlement=r)}
};
""" + helpers + render + stream + """
(async()=>{
 renderMessages();
 assert.equal(host.scrollTop,400,'ordinary navigation still opens at the bottom');
 const promise=runStream(holder);
 while(!requested) await new Promise(r=>setImmediate(r));
 const scenario=""" + repr(scenario) + """;
 if(['reading','inserting','removed'].includes(scenario)) {
  host.scrollTop=260; // old-2 visible 60px above the viewport top
  const previousY=inner.children[2].getBoundingClientRect().top;
  if(scenario==='inserting') remote.splice(2,0,{role:'assistant',content:'task notice',message_ref:'result-ref',
   message_id:'result-ref',task_result_id:'task'});
  if(scenario==='removed') remote.splice(2,1);
  settlement({session_id:'s',messages:remote});assert.equal((await promise).normal,true);
  if(scenario==='removed') {
   assert.equal(host.scrollTop,260,'an absent canonical anchor falls back to the prior scroll offset');
  } else {
   const index=scenario==='inserting'?3:2;
   assert.equal(state.messages[index].message_ref,'old-2');
   assert.equal(inner.children[index].getBoundingClientRect().top,previousY,
      'completion must retain the visible old row even if authoritative history changes above it');
   assert.equal(host.scrollTop,scenario==='inserting'?430:330);
  }
 } else if(scenario==='following') {
  assert.equal(host.scrollTop,400);
  settlement({session_id:'s',messages:remote});assert.equal((await promise).normal,true);
  assert.equal(host.scrollTop,host.scrollHeight-host.clientHeight,'a bottom-following reader still sees final Markdown');
 } else {
  pref.sessionId='other';messageViewEpoch++;state.messages=history.slice(0,4);
  renderMessages();host.scrollTop=30;const view=inner;
  settlement({session_id:'s',messages:remote});assert.equal((await promise).normal,false);
  assert.equal(inner,view);assert.equal(host.scrollTop,30,'stale completion cannot move another session');
 }
})().catch(e=>{console.error(e);process.exit(1)});
""")
