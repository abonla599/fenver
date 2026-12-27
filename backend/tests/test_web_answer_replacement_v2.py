"""Actual Node Web UI/transport against the authoritative v2 wire contract."""
from tests.test_web_regeneration_ui import run

V2 = r"""
const v2=path+"/regeneration/plain-text-sse-v2";
const streamPath=v2+"/stream", eligibilityPath=v2+"/eligibility?base_revision=";
const old={role:"assistant",content:"old answer",message_ref:id(),message_id:id(),reaction:null};
const fresh={role:"assistant",content:"hello",message_ref:id(),message_id:mid,reaction:null};
const initial=[user,task,old];rows=initial.slice();
let advertised=true, eligible=true, invalidEligibility=null, postV2;
let eligibilityDeferred=null, responseTransform=x=>x;
const standard=()=>({version:"plain-text-sse-v2",eligible,base_revision:revision,
  ...(eligible?{user_message_ref:user.message_ref,assistant_message_ref:old.message_ref}:{})});
global.fetch=async(url,init)=>{
 calls.push({url,...init});
 if(url===path && init.method==="GET")return Response.json({session_id:serverSid,messages:rows,
   answerReplacementStream:true,historyRevision:revision},
   {headers:{"X-Fenver-History-Revision":revision,"X-Fenver-Regeneration-Stream":"plain-text-v1",
    ...(advertised?{"X-Fenver-Answer-Replacement-Stream":"plain-text-sse-v2"}:{})}});
 if(url.startsWith(eligibilityPath) && init.method==="GET"){
  if(eligibilityDeferred)await eligibilityDeferred;
  return responseTransform(Response.json(invalidEligibility??standard(),{headers:{"Cache-Control":"no-store"}}));
 }
 if(postV2)return postV2(url,init);
 throw Error("unexpected POST: "+url);
};
async function openV2(){await load();await tick();await tick();}
const v2Complete=()=>{rows=[user,task,fresh];revision="b".repeat(64);};
function assertBinding(c){
 assert.equal(c.headers["X-Fenver-Expected-Owner"],"owner");
 assert.equal(c.redirect,"error");assert.equal(c.cache,"no-store");
 assert.equal(c.credentials,"same-origin");
 const body=JSON.parse(c.body);
 assert.deepEqual(body,{operation_id:body.operation_id,user_message_ref:user.message_ref,
    assistant_message_ref:old.message_ref,base_revision:"a".repeat(64)});
}
"""


def test_authoritative_grant_only_and_revision_bound(tmp_path):
    run(tmp_path, V2 + """
advertised=false;await openV2();assert(!canReplaceAnswer(2));assert.equal(calls.length,1);
advertised=true;eligible=false;await openV2();assert(!canReplaceAnswer(2));
eligible=true;
for(const wrong of [{...standard(),base_revision:"b".repeat(64)},{...standard(),assistant_message_ref:id()},
 {...standard(),user_message_ref:task.message_ref},{...standard(),extra:true},{...standard(),eligible:false}]){
 invalidEligibility=wrong;await openV2();assert(!canReplaceAnswer(2));await click(2);
}
invalidEligibility=null;await openV2();assert(canReplaceAnswer(2));assert.equal(button(2).textContent,"重新生成");
assert(button(0).hidden.has("hidden"));assert(button(1).hidden.has("hidden"));
assert.equal(calls.at(-1).url,eligibilityPath+revision);
assert.equal(calls.at(-1).headers["X-Fenver-Expected-Owner"],"owner");
state.messages[2].content="edited";await click(2);assert(!canReplaceAnswer(2));
await openV2();pref.userId="another";await click(2);
assert(calls.every(c=>c.method==="GET"));
""")


def test_old_answer_preserved_until_exact_canonical_readback(tmp_path):
    run(tmp_path, V2 + """
await openV2();let controller;
postV2=(url,init)=>{
 assert.equal(url,streamPath);
 return sse(new ReadableStream({start(c){controller=c;c.enqueue(new TextEncoder().encode(start+chunk));}}));
};
const pending=click(2);await tick();assert.equal(state.messages[2].content,"old answer");
assert.equal(state.regeneration.node.querySelector(".msg-body").textContent,"hello");
await click(2);assert.equal(calls.filter(c=>c.method==="POST").length,1);
assertBinding(calls.find(c=>c.method==="POST"));
v2Complete();controller.enqueue(new TextEncoder().encode(end()));await pending;
assert.equal(state.messages[2].content,"hello");assert.equal(state.messages[2].message_ref,fresh.message_ref);
assert.equal(state.messages[1].task_result_id,task.task_result_id);
assert.equal($("input").value,"unsent");assert.equal(state.pending[0].name,"draft.png");
assert(!state.streaming);
assert(calls.every(c=>c.method!=="PUT" && c.url.indexOf("/v1/chat")===-1));
""")


def test_cancelled_partial_and_unknown_keep_old_answer(tmp_path):
    run(tmp_path, V2 + """
await openV2();let controller;
postV2=(url,init)=>{
 if(url===streamPath+"/cancel")return Response.json({status:"cancelled",run_id:run});
 return sse(new ReadableStream({start(c){controller=c;c.enqueue(new TextEncoder().encode(start+chunk));}}));
};
const pending=click(2);await tick();await stop();
const posts=calls.filter(c=>c.method==="POST");
assert.deepEqual(posts.map(c=>c.url),[streamPath,streamPath+"/cancel"]);
assert.equal(posts[0].body,posts[1].body);posts.forEach(assertBinding);
controller.enqueue(new TextEncoder().encode(end("cancelled")));await pending;
assert.equal(state.messages[2].content,"old answer");assert.equal(statuses.at(-1),"已停止重新生成");
await openV2();postV2=()=>new Response("",{status:410});
await click(2);assert.equal(state.messages[2].content,"old answer");assert(hasUnsafeHistory());
assert(!canReplaceAnswer(2));assert.match(statuses.at(-1),/刷新/);
assert(calls.every(c=>c.method!=="PUT" && !c.url.includes("/v1/chat")));
""")


def test_other_row_mutation_or_unproven_new_ref_rejected(tmp_path):
    run(tmp_path, V2 + """
for(const mode of ["event","oldref","wrongid","unchanged","differentSid"]){
 rows=initial.slice();revision="a".repeat(64);serverSid=sid;await openV2();
 postV2=()=>{
   v2Complete();
   if(mode==="event")rows[1]={...task,content:"different"};
   if(mode==="oldref")rows[2]={...fresh,message_ref:old.message_ref};
   if(mode==="wrongid")rows[2]={...fresh,message_id:id()};
   if(mode==="unchanged")rows=initial.slice();
   if(mode==="differentSid")serverSid=id();
   return sse(start+chunk+end());
 };
 await click(2);assert.equal(state.messages[2].content,"old answer");
 assert(hasUnsafeHistory());assert.match(statuses.at(-1),/刷新/);
}
""")


def test_scope_switch_while_eligibility_and_readback_pending(tmp_path):
    run(tmp_path, V2 + """
let release;
eligibilityDeferred=new Promise(r=>release=r);
await load();pref.userId="other";release();await tick();assert(!canReplaceAnswer(2));
pref.userId="owner";eligibilityDeferred=null;await openV2();
let readRelease;
const basic=global.fetch;
postV2=()=>sse(start+chunk+end());
global.fetch=(url,init)=>url===path && init.method==="GET"
 ? new Promise(resolve=>{readRelease=async()=>resolve(await basic(url,init))})
 : basic(url,init);
const pending=click(2);
for(let i=0;i<5&&!readRelease;i++)await tick();
assert(readRelease);pref.userId="other";v2Complete();await readRelease();await pending;
assert.equal(state.messages[2].content,"old answer");assert(!canReplaceAnswer(2));
""")


def test_v2_strict_frames_reject_unknown_and_mismatch(tmp_path):
    run(tmp_path, V2 + """
for(const bad of [start+frame(2,{type:"thinking",text:"hidden"})+end(),
 start+frame(3,{type:"content",text:"hello"})+frame(4,{type:"done",status:"completed",full_text:"hello",message_id:mid}),
 start+chunk+end("completed","different"), start+frame(2,{type:"cancelled"})+end()]){
 rows=initial.slice();revision="a".repeat(64);await openV2();postV2=()=>sse(bad);
 await click(2);assert.equal(state.messages[2].content,"old answer");assert(hasUnsafeHistory());
}
assert(calls.every(c=>c.method!=="PUT" && !c.url.includes("/v1/chat")));
""")


# TestClient produces frames using the actual registered backend and synthetic
# provider. Node replays those bytes without any external or localhost socket.
def test_real_backend_frames_are_accepted_by_web_transport(
        tmp_path, client, registered, sessions, upstream, clean_usage):
    import json
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from tests.test_answer_replacement_http import (
        seed, stop, HEADERS, body_for, path, _chunk, _usage_chunk,
    )

    node = shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    sid, calls, _ = seed(client, sessions, upstream,
                         [_chunk("new actual"), stop(), _usage_chunk()])
    body = body_for(client, sid, sessions)
    eligibility = client.get(path(sid).removesuffix("/stream") + "/eligibility",
                             headers=HEADERS,
                             params={"base_revision": body["base_revision"]})
    assert eligibility.status_code == 200 and eligibility.json()["eligible"] is True
    result = client.post(path(sid), headers=HEADERS, json=body)
    assert result.status_code == 200
    full = client.get(f"/v1/sessions/{sid}", headers=HEADERS)
    assert full.json()["messages"][-1]["content"] == "new actual"
    payload = dict(sid=sid, body=body, eligibility=eligibility.json(),
                   frames=result.text, full=full.json(),
                   newRevision=full.headers["X-Fenver-History-Revision"],
                   route=path(sid))
    api = Path(__file__).resolve().parents[1] / "app/web/static/api.js"
    script = tmp_path / "backend-web-v2.cjs"
    script.write_text(api.read_text(encoding="utf-8") +
        "\nconst input="+json.dumps(payload, ensure_ascii=False)+";\n" + r"""
const assert=require("node:assert/strict");
const opts={sessionId:input.sid,expectedOwner:"default_user",scopeCurrent:()=>true,
  userMessageRef:input.body.user_message_ref,assistantMessageRef:input.body.assistant_message_ref,
  operationId:input.body.operation_id,baseRevision:input.body.base_revision};
let calls=0;
global.fetch=async(url,init)=>{
 calls++;
 assert.equal(init.headers["X-Fenver-Expected-Owner"],opts.expectedOwner);
 if(url.includes("/eligibility?"))return Response.json(input.eligibility,{headers:{"Cache-Control":"no-store"}});
 if(url===input.route) {
  assert.deepEqual(JSON.parse(init.body),input.body);
  return new Response(input.frames,{headers:{"Content-Type":"text/event-stream"}});
 }
 assert.equal(url,"/v1/sessions/"+input.sid);
 return Response.json(input.full,{headers:{"X-Fenver-History-Revision":input.newRevision}});
};
(async()=>{
 const grant=await API.answerReplacementEligibility(opts);assert(grant.eligible===true);
 let text="";
 const done=await API.streamAnswerReplacement(opts,chunk=>text+=chunk);
 assert.equal(text,"new actual");assert.equal(done.status,"completed");
 const current=await API.getAnswerReplacementHistory(opts);
 assert.equal(current.messages.at(-1).message_id,done.message_id);
 assert.notEqual(current.messages.at(-1).message_ref,opts.assistantMessageRef);
 assert.equal(calls,3);
})().catch(e=>{console.error(e);process.exit(1)});
""", encoding="utf-8")
    completed = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert completed.returncode == 0, completed.stderr + completed.stdout

from tests.test_answer_replacement_http import registered, upstream, sessions, clean_usage  # noqa: E402,F401


def test_resume_only_same_operation_after_confirmed_cursor(tmp_path):
    run(tmp_path, V2 + """
await openV2();let sends=0;
postV2=(url,init)=>{
 assert.equal(url,streamPath);sends++;
 if(sends===1)return sse(start+chunk);
 assert.equal(init.headers["Last-Event-ID"],run+":2");
 v2Complete();return sse(end());
};
await click(2);
const posts=calls.filter(c=>c.method==="POST");
assert.equal(posts.length,2);assert.equal(posts[0].body,posts[1].body);
assertBinding(posts[0]);assert.equal(state.messages[2].content,"hello");

rows=initial.slice();revision="a".repeat(64);await openV2();sends=0;
postV2=()=>{sends++;throw Error("unknown delivery");};
await click(2);assert.equal(sends,1);assert.equal(state.messages[2].content,"old answer");
assert(hasUnsafeHistory());
""")


def test_eligibility_cache_and_flag_absence_never_offer(tmp_path):
    run(tmp_path, V2 + """
responseTransform=()=>Response.json(standard());
await openV2();assert(!canReplaceAnswer(2));
responseTransform=()=>Response.json(standard(),{headers:{"Cache-Control":"private"}});
await openV2();assert(!canReplaceAnswer(2));
responseTransform=x=>x;await openV2();assert(canReplaceAnswer(2));
advertised=false;await openV2();assert(!canReplaceAnswer(2));
assert(calls.every(c=>c.method==="GET"));
""")
