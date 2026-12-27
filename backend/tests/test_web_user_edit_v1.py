"""Actual Web edit eligibility, transport and atomic two-row readback."""
from tests.test_web_regeneration_ui import run

EDIT = r"""
const editPath=path+"/regeneration/plain-text-edit-sse-v1";
const streamPath=editPath+"/stream", eligibilityPath=editPath+"/eligibility?base_revision=";
const old={role:"assistant",content:"old",message_ref:id(),message_id:id(),reaction:null};
const prior={role:"assistant",content:"prior",message_ref:id(),message_id:id(),reaction:null};
const newUser={...user,content:"edited question",message_ref:id()};
const newAnswer={role:"assistant",content:"hello",message_ref:id(),message_id:mid,reaction:null};
const initial=[prior,user,old]; rows=initial.slice();
let advertised=true,eligible=true, invalidEligibility=null, postEdit, cache=true;
const grant=()=>({version:"plain-text-edit-sse-v1",eligible,base_revision:revision,
  ...(eligible?{user_message_ref:user.message_ref,assistant_message_ref:old.message_ref}:{})});
global.fetch=async(url,init)=>{
 calls.push({url,...init});
 if(url===path&&init.method==="GET")return Response.json({session_id:serverSid,messages:rows,userEditStream:true},
  {headers:{"X-Fenver-History-Revision":revision,"X-Fenver-Regeneration-Stream":"plain-text-v1",
  ...(advertised?{"X-Fenver-User-Edit-Stream":"plain-text-edit-sse-v1"}:{})}});
 if(url.startsWith(eligibilityPath)&&init.method==="GET")return Response.json(invalidEligibility??grant(),
  {headers:cache?{"Cache-Control":"no-store"}:{}});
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
   assistant_message_ref:old.message_ref,base_revision:"a".repeat(64),content:"edited question"});
}
"""


def test_edit_offer_is_authoritative_and_not_inferred(tmp_path):
    run(tmp_path, EDIT + """
advertised=false;await openEdit();assert(!canEditAnsweredUser(1));assert.equal(calls.length,1);
advertised=true;eligible=false;await openEdit();assert(!canEditAnsweredUser(1));eligible=true;
for(const wrong of [{...grant(),base_revision:"b".repeat(64)},{...grant(),user_message_ref:id()},
 {...grant(),assistant_message_ref:prior.message_ref},{...grant(),eligible:false},{...grant(),content:"leak"}]){
 invalidEligibility=wrong;await openEdit();assert(!canEditAnsweredUser(1));
}
invalidEligibility=null;cache=false;await openEdit();assert(!canEditAnsweredUser(1));cache=true;
await openEdit();assert(canEditAnsweredUser(1));assert(!canEditAnsweredUser(0));assert(!canEditAnsweredUser(2));
assert(!editButton(1).hidden.has("hidden"));
state.messages[1].content="changed";assert(!canEditAnsweredUser(1));
await openEdit();pref.userId="another";assert(!canEditAnsweredUser(1));
assert(calls.every(c=>c.method==="GET"));
""")


def test_edit_keeps_old_pair_until_exact_new_pair(tmp_path):
    run(tmp_path, EDIT + """
await openEdit();const draft=await draftEdit();let controller;
postEdit=(url,init)=>{
 assert.equal(url,streamPath);return sse(new ReadableStream({start(c){
 controller=c;c.enqueue(new TextEncoder().encode(start+chunk));}}));
};
const pending=regenerateAnswered(2,draft);await tick();
assert.deepEqual(state.messages.map(m=>m.content),["prior","original","old"]);
assert.equal(draft.text,"edited question");
await regenerateAnswered(2,draft);assert.equal(calls.filter(c=>c.method==="POST").length,1);
assertEditBinding(calls.find(c=>c.method==="POST"));
completeEdit();controller.enqueue(new TextEncoder().encode(end()));await pending;
assert.deepEqual(state.messages.map(m=>m.content),["prior","edited question","hello"]);
assert.equal(state.messages[1].message_ref,newUser.message_ref);
assert.equal(state.messages[2].message_ref,newAnswer.message_ref);
assert(!answeredEditDrafts.has(draft.key));assert.equal($("input").value,"unsent");
assert(calls.every(c=>c.method!=="PUT"&&!c.url.includes("/v1/chat")));
""")


def test_edit_cancel_and_unknown_keep_pair_and_draft(tmp_path):
    run(tmp_path, EDIT + """
await openEdit();const draft=await draftEdit();let controller;
postEdit=(url,init)=>{
 if(url===streamPath+"/cancel")return Response.json({status:"cancelled",run_id:run});
 return sse(new ReadableStream({start(c){controller=c;c.enqueue(new TextEncoder().encode(start+chunk));}}));
};
const pending=regenerateAnswered(2,draft);await tick();await stop();
const posts=calls.filter(c=>c.method==="POST");
assert.deepEqual(posts.map(c=>c.url),[streamPath,streamPath+"/cancel"]);
assert.equal(posts[0].body,posts[1].body);posts.forEach(assertEditBinding);
controller.enqueue(new TextEncoder().encode(end("cancelled")));await pending;
assert.deepEqual(state.messages.map(m=>m.content),["prior","original","old"]);
assert.equal(answeredEditDrafts.get(draft.key).text,"edited question");
await openEdit();assert(canEditAnsweredUser(1));
postEdit=()=>new Response("",{status:410});
await regenerateAnswered(2,draft);assert(hasUnsafeHistory());assert(!canEditAnsweredUser(1));
assert.equal(answeredEditDrafts.get(draft.key).text,"edited question");
assert.deepEqual(state.messages.map(m=>m.content),["prior","original","old"]);
assert(calls.every(c=>c.method!=="PUT"&&!c.url.includes("/v1/chat")));
""")


def test_edit_rejects_wrong_pair_or_concurrent_context(tmp_path):
    run(tmp_path, EDIT + """
for(const mode of ["earlier","olduser","text","wronganswer","crossref","provider","oldrev","session"]){
 rows=initial.slice();revision="a".repeat(64);serverSid=sid;await openEdit();const draft=await draftEdit();
 postEdit=()=>{completeEdit();
  if(mode==="earlier")rows[0]={...prior,content:"unexpected"};
  if(mode==="olduser")rows[1]={...newUser,message_ref:user.message_ref};
  if(mode==="text")rows[1]={...newUser,content:"not edited"};
  if(mode==="wronganswer")rows[2]={...newAnswer,message_id:id()};
  if(mode==="crossref")rows[2]={...newAnswer,message_ref:newUser.message_ref};
  if(mode==="provider")rows[1]={...newUser,source_provider_id:"other"};
  if(mode==="oldrev")revision="a".repeat(64);
  if(mode==="session")serverSid=id();
  return sse(start+chunk+end());};
 await regenerateAnswered(2,draft);
 assert.deepEqual(state.messages.map(m=>m.content),["prior","original","old"]);
 assert.equal(answeredEditDrafts.get(draft.key).text,"edited question");assert(hasUnsafeHistory());
}
""")


def test_edit_invalid_text_and_scope_never_post(tmp_path):
    run(tmp_path, EDIT + """
await openEdit();const draft=await draftEdit();
for(const text of ["","original","x".repeat(32001),"[附件]","\\ud800"]){
 draft.text=text;await regenerateAnswered(2,draft);
}
draft.text="edited question";pref.userId="another";await regenerateAnswered(2,draft);
assert(calls.every(c=>c.method==="GET"));
""")


def test_edit_editor_explicit_save_and_orphan_draft_scope(tmp_path):
    run(tmp_path, EDIT + """
await openEdit();const draft=await draftEdit();
const node=element(), made=[];document.createElement=()=>{const e=element();made.push(e);return e;};
const box=mountAnsweredEditDraft(node,1,state.messages[1],draft);
box.value="edited question";box.oninput();
assert.equal(draft.text,"edited question");assert(calls.every(c=>c.method==="GET"));
postEdit=()=>new Response("",{status:410});
await made[2].onclick();
assert.equal(state.messages[1].content,"original");assert.equal(state.messages[2].content,"old");
assert.equal(answeredEditDrafts.get(draft.key).text,"edited question");
assert.equal(calls.filter(c=>c.method==="POST").length,1);
// Refresh may have changed the original ref; the retained draft is never auto-sent
// or exposed in a different owner/session.
state.messages=[newUser,newAnswer];made.length=0;
const host=element();mountOrphanedAnsweredEditDrafts(host);
assert.equal(made[1].value,"edited question");assert.equal(made[1].readOnly,true);
made.length=0;pref.userId="other";mountOrphanedAnsweredEditDrafts(host);assert.equal(made.length,0);
pref.userId="owner";pref.sessionId=id();mountOrphanedAnsweredEditDrafts(host);assert.equal(made.length,0);
assert(calls.every(c=>c.method!=="PUT"&&!c.url.includes("/v1/chat")));
""")


def test_edit_resume_uses_same_explicit_content_and_operation(tmp_path):
    run(tmp_path, EDIT + """
await openEdit();const draft=await draftEdit();let sends=0;
postEdit=(url,init)=>{
 assert.equal(url,streamPath);sends++;
 if(sends===1)return sse(start+chunk);
 assert.equal(init.headers["Last-Event-ID"],run+":2");completeEdit();return sse(end());
};
await regenerateAnswered(2,draft);
const posts=calls.filter(c=>c.method==="POST");
assert.equal(posts.length,2);assert.equal(posts[0].body,posts[1].body);assertEditBinding(posts[0]);
assert.equal(state.messages[1].content,"edited question");
rows=initial.slice();revision="a".repeat(64);await openEdit();const second=await draftEdit();sends=0;
postEdit=()=>{sends++;throw Error("unknown delivery");};
await regenerateAnswered(2,second);assert.equal(sends,1);assert(hasUnsafeHistory());
assert.equal(answeredEditDrafts.get(second.key).text,"edited question");
""")


from tests.test_user_edit_http import registered_edit  # noqa: E402,F401
from tests.test_answer_replacement_http import upstream, sessions, clean_usage  # noqa: E402,F401


def test_real_backend_edit_frames_and_canonical_get_are_consumed_by_web(
        tmp_path, client, registered_edit, sessions, upstream, clean_usage):
    import json
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from tests.test_user_edit_http import path, req
    from tests.test_answer_replacement_http import seed, stop, HEADERS, _chunk, _usage_chunk

    node = shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    sid, _, _ = seed(client, sessions, upstream, [_chunk("new actual"), stop(), _usage_chunk()])
    body = req(client, sid, sessions)
    eligibility = client.get(path(sid)+"/eligibility", headers=HEADERS,
                             params={"base_revision": body["base_revision"]})
    assert eligibility.status_code == 200 and eligibility.json()["eligible"]
    result = client.post(path(sid)+"/stream", headers=HEADERS, json=body)
    assert result.status_code == 200
    full = client.get(f"/v1/sessions/{sid}", headers=HEADERS)
    assert [r["content"] for r in full.json()["messages"][-2:]] == ["edited question", "new actual"]
    payload = dict(sid=sid, body=body, eligibility=eligibility.json(), frames=result.text,
                   full=full.json(), newRevision=full.headers["X-Fenver-History-Revision"], route=path(sid)+"/stream")
    api = Path(__file__).resolve().parents[1] / "app/web/static/api.js"
    script = tmp_path / "backend-web-edit.cjs"
    script.write_text(api.read_text(encoding="utf-8") + "\nconst input="+json.dumps(payload, ensure_ascii=False)+";\n" + r"""
const assert=require("node:assert/strict");
const opts={sessionId:input.sid,expectedOwner:"default_user",scopeCurrent:()=>true,
  userMessageRef:input.body.user_message_ref,assistantMessageRef:input.body.assistant_message_ref,
  operationId:input.body.operation_id,baseRevision:input.body.base_revision,content:input.body.content};
let calls=0;
global.fetch=async(url,init)=>{
 calls++;assert.equal(init.headers["X-Fenver-Expected-Owner"],opts.expectedOwner);
 if(url.includes("/eligibility?"))return Response.json(input.eligibility,{headers:{"Cache-Control":"no-store"}});
 if(url===input.route){assert.deepEqual(JSON.parse(init.body),input.body);
  return new Response(input.frames,{headers:{"Content-Type":"text/event-stream"}});}
 assert.equal(url,"/v1/sessions/"+input.sid);
 return Response.json(input.full,{headers:{"X-Fenver-History-Revision":input.newRevision}});
};
(async()=>{
 assert((await API.userEditEligibility(opts)).eligible);let text="";
 const done=await API.streamUserEdit(opts,v=>text+=v);
 assert.equal(text,"new actual");assert.equal(done.status,"completed");
 const current=await API.getAnswerReplacementHistory(opts);
 assert.equal(current.messages.at(-2).content,opts.content);
 assert.notEqual(current.messages.at(-2).message_ref,opts.userMessageRef);
 assert.equal(current.messages.at(-1).message_id,done.message_id);
 assert.notEqual(current.messages.at(-1).message_ref,opts.assistantMessageRef);
 assert.equal(calls,3);
})().catch(e=>{console.error(e);process.exit(1)});
""", encoding="utf-8")
    completed = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert completed.returncode == 0, completed.stderr + completed.stdout
