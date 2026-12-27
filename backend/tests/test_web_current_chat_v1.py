"""Current transcript preview exposes its distinct policy; no silent fallback."""
from tests.test_web_regeneration_ui import run
CURRENT = r"""
const policy="current-transcript-no-tools-no-memory";
let consent=false,prompts=[];
global.window={confirm:t=>{prompts.push(t);return consent;}};
const editPath=path+"/regeneration/current-chat-edit-text-sse-v1";
const streamPath=editPath+"/stream",eligibilityPath=editPath+"/eligibility?base_revision=";
const old={role:"assistant",content:"old",message_ref:id(),message_id:id(),reaction:null};
const prior={role:"assistant",content:"prior",message_ref:id(),message_id:id(),reaction:null};
const newUser={...user,content:"edited question",message_ref:id()};
const newAnswer={role:"assistant",content:"hello",message_ref:id(),message_id:mid,reaction:null};
const initial=[prior,user,old];rows=initial.slice();
let advertised=true,eligible=true,invalidEligibility=null,postEdit;
const grant=(version="current-chat-edit-text-sse-v1")=>({version,eligible,base_revision:revision,
 context_policy:policy,...(eligible?{user_message_ref:user.message_ref,assistant_message_ref:old.message_ref}:{})});
global.fetch=async(url,init)=>{
 calls.push({url,...init});
 if(url===path&&init.method==="GET")return Response.json({session_id:serverSid,messages:rows,
 currentChatStream:true},{headers:{"X-Fenver-History-Revision":revision,
 ...(advertised?{"X-Fenver-Current-Chat-Text-Stream":"current-chat-text-sse-v1"}:{})}});
 if(url.includes("/regeneration/current-chat-text-sse-v1/eligibility")&&init.method==="GET")
   return Response.json(grant("current-chat-text-sse-v1"),{headers:{"Cache-Control":"no-store"}});
 if(url.startsWith(eligibilityPath)&&init.method==="GET")return Response.json(invalidEligibility??grant(),
  {headers:{"Cache-Control":"no-store"}});
 if(postEdit)return postEdit(url,init);
 throw Error("unexpected POST:"+url);
};
async function openEdit(){await load();await tick();await tick();}
const editButton=i=>menu(i).querySelector('[data-act="edit"]');
async function draftEdit(text="edited question"){
 assert(canEditAnsweredUser(1));await onTool("edit",1,editButton(1),state.messages[1],messageScope());
 const draft=answeredEditDrafts.get(answeredEditKey(messageScope(),user.message_ref));
 assert(draft);draft.text=text;return draft;
}
const completeEdit=()=>{rows=[prior,newUser,newAnswer];revision="b".repeat(64);};
function assertEditBinding(c){
 assert.equal(c.headers["X-Fenver-Expected-Owner"],"owner");assert.equal(c.redirect,"error");
 assert.equal(c.cache,"no-store");assert.equal(c.credentials,"same-origin");
 const b=JSON.parse(c.body);assert.deepEqual(b,{operation_id:b.operation_id,user_message_ref:user.message_ref,
   assistant_message_ref:old.message_ref,base_revision:"a".repeat(64),content:"edited question",
   context_policy:policy});
}
"""


def test_current_offer_and_explicit_consent(tmp_path):
    run(tmp_path, CURRENT + r"""
advertised=false;await openEdit();assert(!canEditAnsweredUser(1));assert(!canReplaceAnswer(2));
advertised=true;await openEdit();assert(canEditAnsweredUser(1));assert(canReplaceAnswer(2));
assert.equal(button(2).textContent,"按当前对话重新生成");
let draft=await draftEdit();await regenerateAnswered(2,draft);
assert.equal(prompts.length,1);assert.match(prompts[0],/不读取长期记忆和个人偏好，也不调用工具/);
assert.equal(calls.filter(c=>c.method==="POST").length,0);
assert.equal(answeredEditDrafts.get(draft.key).text,"edited question");
consent=true;postEdit=(url,init)=>{assert.equal(url,streamPath);assertEditBinding(init);
 completeEdit();return sse(start+chunk+end());};
await regenerateAnswered(2,draft);
assert.equal(prompts.length,2);assert.equal(calls.filter(c=>c.method==="POST").length,1);
assert.equal(state.messages[1].content,"edited question");
assert(!answeredEditDrafts.has(draft.key));
assert(calls.every(c=>c.method!=="PUT"&&!c.url.includes("/v1/chat")));
""")


def test_current_replacement_cancel_and_no_mode_fallback(tmp_path):
    run(tmp_path, CURRENT + r"""
await openEdit();assert(canReplaceAnswer(2));
await click(2);assert.equal(calls.filter(c=>c.method==="POST").length,0);
consent=true;let controller;
const currentRoute=path+"/regeneration/current-chat-text-sse-v1/stream";
postEdit=(url,init)=>{
 assert.equal(JSON.parse(init.body).context_policy,policy);
 if(url===currentRoute+"/cancel")return Response.json({status:"cancelled",run_id:run});
 assert.equal(url,currentRoute);return sse(new ReadableStream({start(c){controller=c;c.enqueue(new TextEncoder().encode(start+chunk));}}));
};
const pending=click(2);await tick();assert.equal(state.messages[2].content,"old");await stop();
const posts=calls.filter(c=>c.method==="POST");
assert.deepEqual(posts.map(c=>c.url),[currentRoute,currentRoute+"/cancel"]);
assert.equal(posts[0].body,posts[1].body);
controller.enqueue(new TextEncoder().encode(end("cancelled")));await pending;
assert.equal(state.messages[2].content,"old");
await openEdit();postEdit=()=>new Response("",{status:410});await click(2);
assert.equal(calls.filter(c=>c.method==="POST").length,3);
assert.equal(state.messages[2].content,"old");assert(hasUnsafeHistory());
assert(calls.every(c=>c.method!=="PUT"&&!c.url.includes("/v1/chat")));
""")


def test_invalid_policy_stale_scope_and_refused_consent_do_not_dispatch(tmp_path):
    run(tmp_path, CURRENT + r"""
for(const wrong of [{...grant(),context_policy:"exact"}, {...grant(),context_policy:null}, {...grant(),extra:1}]){
 invalidEligibility=wrong;await openEdit();assert(!canEditAnsweredUser(1));
}
invalidEligibility=null;await openEdit();const draft=await draftEdit();
window.confirm=()=>{pref.userId="changed";return true;};
await regenerateAnswered(2,draft);assert(calls.every(c=>c.method==="GET"));
pref.userId="owner";await openEdit();
const opts={sessionId:sid,expectedOwner:pref.userId,scopeCurrent:()=>true,
 userMessageRef:user.message_ref,assistantMessageRef:old.message_ref,operationId:id(),baseRevision:revision,
 content:"edited question"};
await assert.rejects(API.streamCurrentChatEdit(opts,()=>{}));
await assert.rejects(API.streamUserEdit({...opts,contextPolicy:policy},()=>{}));
assert(calls.every(c=>c.method==="GET"));
""")


from tests.test_current_chat_stream import current  # noqa: E402,F401
from tests.test_answer_replacement_http import upstream,sessions,clean_usage  # noqa: E402,F401


def test_real_pipeline_backend_sse_eligibility_and_history_consumed_by_web(
        tmp_path,client,current,sessions,upstream,clean_usage):
    import json
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from tests.test_current_chat_stream import path,req
    from tests.test_answer_replacement_http import seed,stop,HEADERS,_chunk,_usage_chunk

    node=shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    sid,calls,_=seed(client,sessions,upstream,[_chunk("new actual"),stop(),_usage_chunk()])
    body=req(client,sid,sessions,True)
    route=path(sid,True)
    eligibility=client.get(route+"/eligibility",headers=HEADERS,params={"base_revision":body["base_revision"]})
    assert eligibility.status_code==200 and eligibility.json()["eligible"] is True
    response=client.post(route+"/stream",headers=HEADERS,json=body)
    assert response.status_code==200
    full=client.get(f"/v1/sessions/{sid}",headers=HEADERS)
    assert full.json()["messages"][-2]["content"]=="edited question"
    assert len(calls.calls)==2 and calls.calls[-1]["messages"]==[{"role":"user","content":"edited question"}]
    payload=dict(sid=sid,body=body,eligibility=eligibility.json(),frames=response.text,full=full.json(),
                 revision=full.headers["X-Fenver-History-Revision"],route=route+"/stream")
    api=Path(__file__).resolve().parents[1]/"app/web/static/api.js"
    script=tmp_path/"current-backend-web.cjs"
    script.write_text(api.read_text(encoding="utf-8")+"\nconst input="+json.dumps(payload,ensure_ascii=False)+";\n"+r"""
const assert=require("node:assert/strict");
const opts={sessionId:input.sid,expectedOwner:"default_user",scopeCurrent:()=>true,
 userMessageRef:input.body.user_message_ref,assistantMessageRef:input.body.assistant_message_ref,
 operationId:input.body.operation_id,baseRevision:input.body.base_revision,content:input.body.content,
 contextPolicy:input.body.context_policy};
let calls=0;
global.fetch=async(url,init)=>{
 calls++;assert.equal(init.headers["X-Fenver-Expected-Owner"],opts.expectedOwner);
 if(url.includes("/eligibility?"))return Response.json(input.eligibility,{headers:{"Cache-Control":"no-store"}});
 if(url===input.route){assert.deepEqual(JSON.parse(init.body),input.body);
 return new Response(input.frames,{headers:{"Content-Type":"text/event-stream"}});
 }
 assert.equal(url,"/v1/sessions/"+input.sid);
 return Response.json(input.full,{headers:{"X-Fenver-History-Revision":input.revision,
 "X-Fenver-Current-Chat-Text-Stream":"current-chat-text-sse-v1"}});
};
(async()=>{
 const offer=await API.currentChatEditEligibility(opts);assert(offer.eligible&&offer.context_policy===opts.contextPolicy);
 let text="";const done=await API.streamCurrentChatEdit(opts,v=>text+=v);
 assert.equal(text,"new actual");assert.equal(done.status,"completed");
 const history=await API.getAnswerReplacementHistory(opts);
 assert(history.currentChatStream);
 assert.equal(history.messages.at(-2).content,opts.content);
 assert.notEqual(history.messages.at(-2).message_ref,opts.userMessageRef);
 assert.equal(history.messages.at(-1).message_id,done.message_id);
 assert.notEqual(history.messages.at(-1).message_ref,opts.assistantMessageRef);
 assert.equal(calls,3);
})().catch(e=>{console.error(e);process.exit(1)});
""",encoding="utf-8")
    completed=subprocess.run([node,str(script)],capture_output=True,text=True,timeout=10)
    assert completed.returncode==0,completed.stderr+completed.stdout
