"""Exercise the shipped Web API, never a live service or ordinary-chat fallback."""
from pathlib import Path
import shutil
import subprocess

import pytest


API = Path(__file__).resolve().parents[1] / "app/web/static/api.js"


def run(tmp_path, js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    script = tmp_path / "regeneration-transport.js"
    script.write_text(API.read_text(encoding="utf-8") + """
const assert=require('node:assert/strict');
const sessionId='11111111-1111-4111-8111-111111111111';
const operationId='22222222-2222-4222-8222-222222222222';
const userMessageRef='33333333-3333-4333-8333-333333333333';
const runId='44444444-4444-4444-8444-444444444444';
const messageId='55555555-5555-4555-8555-555555555555';
const otherRun='66666666-6666-4666-8666-666666666666';
let active=true;
const opts={sessionId,operationId,userMessageRef,baseRevision:'a'.repeat(64),
 expectedOwner:'owner-a',scopeCurrent:(owner,sid)=>active&&owner==='owner-a'&&sid===sessionId};
const target='/v1/sessions/'+sessionId+'/regeneration/plain-text-v1/stream';
const expectedBody={operation_id:operationId,user_message_ref:userMessageRef,base_revision:'a'.repeat(64)};
const calls=[];
const sse=(seq,evt,r=runId)=>'id: '+r+':'+seq+'\\n'+'data: '+JSON.stringify({...evt,run_id:r,seq})+'\\n\\n';
const start=sse(1,{type:'start',user_message_ref:userMessageRef,message_id:messageId,model:'test'});
const content=sse(2,{type:'content',text:'中文'});
const done=sse(3,{type:'done',status:'completed',full_text:'中文',message_id:messageId});
const response=data=>new Response(data,{headers:{'Content-Type':'text/event-stream'}});
const bad=status=>new Response(JSON.stringify({detail:'safe error'}),{status,headers:{'Content-Type':'application/json'}});
const install=fn=>{global.fetch=async(path,init)=>{calls.push({path,init});return fn(path,init);};};
function check(call,path=target) {
 assert.equal(call.path,path);const i=call.init;
 assert.equal(i.method,'POST');assert.equal(i.credentials,'same-origin');
 assert.equal(i.redirect,'error');assert.equal(i.cache,'no-store');
 assert.equal(i.headers['X-CSRF'],'1');assert.equal(i.headers['X-Fenver-Expected-Owner'],'owner-a');
 assert.equal(i.headers.Authorization,undefined);
 assert.deepEqual(JSON.parse(i.body),expectedBody);
}
const rejected=e=>e.retryable===false&&e.needHistory===true;
""" + js, encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_exact_contract_owner_and_dedicated_cancel(tmp_path):
    run(tmp_path, """
(async()=>{
 let cursors=[],chunks=[],events=[],runs=[];
 install((path)=>path.endsWith('/cancel')
   ?new Response(JSON.stringify({status:'cancelled',run_id:runId}),{headers:{'Content-Type':'application/json'}})
   :response(start+content+done));
 const out=await API.streamRegeneration({...opts, messages:[{role:'user',content:'never send'}],
   provider:'never send',attachments:['never send'],onCursor:x=>cursors.push(x),onRun:x=>runs.push(x)},
   x=>chunks.push(x),x=>events.push(x.type));
 assert.equal(out.full_text,'中文');
 assert.deepEqual(chunks,['中文']);assert.deepEqual(events,['start','done']);assert.deepEqual(runs,[runId]);
 assert.deepEqual(cursors,[runId+':1',runId+':2',runId+':3']);
 assert.equal(calls.length,1);check(calls[0]);assert.equal(calls[0].init.headers['Last-Event-ID'],undefined);
 const cancelled=await API.cancelRegeneration({...opts,lastEventId:runId+':2'});
 assert.equal(cancelled.status,'cancelled');assert.equal(calls.length,2);check(calls[1],target+'/cancel');
 assert.equal(calls[1].init.headers['Last-Event-ID'],undefined);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_partial_disconnect_reuses_captured_body_and_confirmed_cursor(tmp_path):
    run(tmp_path, """
(async()=>{
 const mutable={...opts};let chunks=[];
 install(()=>calls.length===1?response(start+content):response(done));
 // A UI edit to the opts object cannot mutate the in-flight operation identity.
 const result=await API.streamRegeneration(mutable,x=>{chunks.push(x);mutable.operationId=otherRun;
   mutable.expectedOwner='owner-b';mutable.baseRevision='b'.repeat(64);});
 assert.equal(result.status,'completed');assert.equal(calls.length,2);
 calls.forEach(c=>check(c));assert.equal(calls[1].init.headers['Last-Event-ID'],runId+':2');
 assert.deepEqual(chunks,['中文']);
})().catch(e=>{console.error(e);process.exit(1)});
""")


@pytest.mark.parametrize("status", [401, 404, 409, 410, 428])
def test_http_rejection_never_reopens_or_falls_back_even_with_cursor(tmp_path, status):
    run(tmp_path, f"""
(async()=>{{
 install(()=>bad({status}));
 await assert.rejects(API.streamRegeneration({{...opts,lastEventId:runId+':2'}}),e=>rejected(e)&&e.status==={status});
 assert.equal(calls.length,1);check(calls[0]);assert.equal(calls[0].init.headers['Last-Event-ID'],runId+':2');
 await assert.rejects(API.cancelRegeneration(opts),e=>rejected(e)&&e.status==={status});
 assert.equal(calls.length,2);check(calls[1],target+'/cancel');
}})().catch(e=>{{console.error(e);process.exit(1)}});
""")


def test_scope_switch_after_response_or_mid_buffer_never_delivers_stale_frames(tmp_path):
    run(tmp_path, """
(async()=>{
 let seen=[];
 install(()=>{active=false;return response(start+content+done)});
 await assert.rejects(API.streamRegeneration(opts,x=>seen.push(x)),rejected);
 assert.equal(calls.length,1);assert.deepEqual(seen,[]);
 active=true;install(()=>response(start+content+done));
 await assert.rejects(API.streamRegeneration(opts,x=>{seen.push(x);active=false;},evt=>seen.push(evt.type)),rejected);
 assert.deepEqual(seen,['start','中文']);assert.equal(calls.length,2);
 await assert.rejects(API.cancelRegeneration(opts),rejected);
 assert.equal(calls.length,2,'stale scope cannot even send cancel');
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_malformed_and_unbound_frames_fail_closed(tmp_path):
    run(tmp_path, """
(async()=>{
 const scenarios=[
   response(sse(1,{type:'start',user_message_ref:otherRun,message_id:messageId})+content+done),
   response(content+done),
   response(start+sse(2,{type:'content',text:'wrong run'},otherRun)+done),
   response(start+sse(2,{type:'content',text:'first'})+sse(2,{type:'content',text:'duplicate'})+done),
   response(start+'data: {"type":"cannot_resume","resumable":false}\\n\\n'),
   response(start+sse(2,{type:'done',status:'unknown',message_id:messageId,full_text:''})),
   new Response(JSON.stringify({status:'completed'}),{headers:{'Content-Type':'application/json'}}),
 ];
 for(const res of scenarios) {
   let chunks=[];
   install(()=>res);
   await assert.rejects(API.streamRegeneration(opts,x=>chunks.push(x)),rejected);
   assert(!chunks.includes('wrong run'));assert(!chunks.includes('duplicate'));
 }
 assert.equal(calls.length,scenarios.length);calls.forEach(c=>check(c));
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_unconfirmed_first_attempt_and_bad_inputs_never_dispatch_again(tmp_path):
    run(tmp_path, """
(async()=>{
 for(const invalid of [{operationId:'x'},{baseRevision:'aa'},{expectedOwner:''},{sessionId:'..'},
   {scopeCurrent:undefined},{lastEventId:'bad'},{lastEventId:0},{baseRevision:'a'.repeat(64)+'\\n'}]) {
   await assert.rejects(API.streamRegeneration({...opts,...invalid}),rejected);
 }
 assert.equal(calls.length,0);
 install(()=>{throw new TypeError('synthetic network failure')});
 await assert.rejects(API.streamRegeneration(opts),rejected);
 assert.equal(calls.length,1);check(calls[0]);
 install(()=>response(''));
 await assert.rejects(API.streamRegeneration(opts),rejected);
 assert.equal(calls.length,2);check(calls[1]);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_explicit_resume_and_unknown_terminal(tmp_path):
    run(tmp_path, """
(async()=>{
 install(()=>response(done));
 const result=await API.streamRegeneration({...opts,lastEventId:runId+':2'});
 assert.equal(result.full_text,'中文');assert.equal(calls.length,1);check(calls[0]);
 assert.equal(calls[0].init.headers['Last-Event-ID'],runId+':2');
 install(()=>response(start+sse(2,{type:'error',status:'unknown',retryable:false,message:'unknown'})));
 await assert.rejects(API.streamRegeneration(opts),rejected);
 assert.equal(calls.length,2);check(calls[1]);
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_read_error_after_valid_cursor_reopens_only_same_operation(tmp_path):
    run(tmp_path, """
(async()=>{
 let pulled=0,chunks=[];
 const broken=new Response(new ReadableStream({pull(controller){
   if(pulled++===0) controller.enqueue(new TextEncoder().encode(start+content));
   else controller.error(new Error('synthetic read failure'));
 }}),{headers:{'Content-Type':'text/event-stream'}});
 install(()=>calls.length===1?broken:response(done));
 const result=await API.streamRegeneration(opts,x=>chunks.push(x));
 assert.equal(result.status,'completed');assert.deepEqual(chunks,['中文']);
 assert.equal(calls.length,2);calls.forEach(c=>check(c));
 assert.equal(calls[1].init.headers['Last-Event-ID'],runId+':2');
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_cancel_reply_is_bound_to_captured_run_and_owner(tmp_path):
    run(tmp_path, """
(async()=>{
 const mutable={...opts,lastEventId:runId+':2'};
 install(()=>{mutable.lastEventId=otherRun+':2';
   return new Response(JSON.stringify({status:'cancelled',run_id:runId}));});
 assert.equal((await API.cancelRegeneration(mutable)).run_id,runId);
 check(calls[0],target+'/cancel');
 install(()=>new Response(JSON.stringify({status:'cancelled',run_id:otherRun})));
 await assert.rejects(API.cancelRegeneration({...opts,lastEventId:runId+':2'}),rejected);
 await assert.rejects(API.cancelRegeneration({...opts,lastEventId:'bad'}),rejected);
 assert.equal(calls.length,2);check(calls[1],target+'/cancel');
 install(()=>{active=false;return new Response(JSON.stringify({status:'cancelled',run_id:runId}));});
 await assert.rejects(API.cancelRegeneration(opts),rejected);
 assert.equal(calls.length,3);check(calls[2],target+'/cancel');
})().catch(e=>{console.error(e);process.exit(1)});
""")


def test_content_validation_and_unknown_dispatch_before_cursor_ack(tmp_path):
    run(tmp_path, """
(async()=>{
 for(const text of [undefined,null,0,{},[]]) {
   const seen=[];
   install(()=>response(start+sse(2,{type:'content',text})+done));
   await assert.rejects(API.streamRegeneration({...opts,onCursor:id=>seen.push(id)},
     x=>seen.push(x),evt=>seen.push(evt.type)),rejected);
   assert.deepEqual(seen,['start',runId+':1']);
 }
 const seen=[];
 install(()=>response(start+sse(2,{type:'future_frame',text:42})+sse(3,{type:'content',text:'中文'})
   +sse(4,{type:'done',status:'completed',message_id:messageId,full_text:'中文'})));
 await API.streamRegeneration({...opts,onCursor:id=>seen.push(id),onUnknown:e=>seen.push('unknown:'+e.type)},
   x=>seen.push(x),evt=>seen.push(evt.type));
 assert.deepEqual(seen,['start',runId+':1','future_frame','unknown:future_frame',runId+':2',
   '中文',runId+':3','done',runId+':4']);
})().catch(e=>{console.error(e);process.exit(1)});
""")
