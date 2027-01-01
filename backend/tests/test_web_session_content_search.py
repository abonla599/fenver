"""Actual Web request and drawer code, synthetic account and network boundaries."""
import re
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
UI = (STATIC / "app.js").read_text(encoding="utf-8")
API = (STATIC / "api.js").read_text(encoding="utf-8")


def extract(name, source=UI):
    found = re.search(r"(?m)^( *)(?:async )?function " + name + r"\(", source)
    assert found, name
    end = source.index("\n" + found.group(1) + "}", found.start()) + len(found.group(1)) + 2
    return source[found.start():end]


def run_node(tmp_path, script):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    target = tmp_path / "search.cjs"
    target.write_text(script, encoding="utf-8")
    r = subprocess.run(["node", str(target)], capture_output=True, text=True, timeout=15)
    assert r.returncode == 0, r.stderr


def test_private_search_request_rejects_unconfirmed_identity_and_response(tmp_path):
    script = r"""
const assert = require('node:assert/strict');
let received=[], response;
const fetch=async (path,init)=>{received.push({path,init});return response};
const authHeaders=()=>({});const csrfHeaders=()=>({});
const NetMinder={ok(){},note(){}};
const parseError=async r=>Object.assign(new Error('error'),{status:r.status});
const answer=(data,header='private, no-store')=>({ok:true,status:200,
 headers:{get:k=>k==='Cache-Control'?header:null},json:async()=>data});
""" + extract("request", API) + r"""
(async()=>{
  response=answer({sessions:[{session_id:'s'}],complete:false});
  await assert.rejects(()=>request('/v1/session-search',{method:'POST',body:{query:'a'}}));
  assert.equal(received.length,0);
  const got=await request('/v1/session-search',{method:'POST',body:{query:'图书馆'},expectedOwner:'owner-a'});
  assert.equal(got.complete,false);
  const {path,init}=received[0];
  assert.equal(path,'/v1/session-search');assert.equal(init.method,'POST');
  assert.equal(init.headers['X-Fenver-Expected-Owner'],'owner-a');
  assert.equal(init.cache,'no-store');assert.equal(init.redirect,'error');
  assert.deepEqual(JSON.parse(init.body),{query:'图书馆'});
  for(const bad of [answer({sessions:[]}),answer({sessions:[{}],complete:true}),
    answer({sessions:[{session_id:'s'},{session_id:'s'}],complete:true}),
    answer({sessions:[],complete:true},'public, max-age=60')]){
    response=bad;await assert.rejects(()=>request('/v1/session-search',{method:'POST',body:{query:'x'},expectedOwner:'owner-a'}));
  }
  const before=received.length;response={ok:false,status:401};
  await assert.rejects(()=>request('/v1/session-search',{method:'POST',body:{query:'x'},expectedOwner:'owner-a'}));
  assert.equal(received.length,before+1);
})().catch(e=>{console.error(e);process.exit(1)})
"""
    run_node(tmp_path, script)


def test_drawer_debounce_partial_fallback_and_late_owner_isolation(tmp_path):
    harness = r"""
const assert=require('node:assert/strict');
const pref={userId:'a'};
const state={me:{user_id:'a'},composerAuthGeneration:1,filter:'',sessions:[
 {session_id:'a1',title:'标题中有甲'},{session_id:'a2',title:'历史'}],
 sessionContentSearch:null};
const location={origin:'https://fixture.invalid'};
let timers=new Map(),n=0;
const setTimeout=(f)=>{timers.set(++n,f);return n};
const clearTimeout=i=>timers.delete(i);
const flush=()=>{for(const f of [...timers.values()])f();timers.clear()};
const tick=()=>new Promise(r=>setImmediate(r));
function node(){return {value:'',textContent:'',children:[],attrs:{},
 set innerHTML(v){this.children=[]},appendChild(x){this.children.push(x)},setAttribute(k,v){this.attrs[k]=v}}}
const nodes={sessionGroups:node(),sessionSearch:node()};
const $=id=>nodes[id],document={createElement:node};
const groupLabel=()=> '今天';
const sessionItem=s=>({textContent:s.session_id});
const calls=[],API={searchSessionContent:(q,o,signal)=>new Promise((resolve,reject)=>calls.push({q,o,signal,resolve,reject}))};
const texts=()=>nodes.sessionGroups.children.map(x=>x.textContent);
"""
    actual = "\n".join(extract(name) for name in ("retireSessionContentSearch",
        "currentSessionContentSearch","setSessionContentQuery","fetchSessionContentSearch","currentSessionArchive","renderSessions"))
    run_node(tmp_path, harness + actual + r"""
(async()=>{
  setSessionContentQuery('甲'); assert(texts().includes('a1')); assert.equal(calls.length,0);
  setSessionContentQuery('正文');flush();assert.equal(calls.length,1);
  calls[0].resolve({sessions:[{session_id:'a2'}],complete:true});await tick();
  assert(texts().includes('a2'));assert(!texts().includes('a1'));
  setSessionContentQuery('旧');flush();const old=calls[1];
  setSessionContentQuery('甲');flush();assert(old.signal.aborted);
  calls[2].resolve({sessions:[],complete:false});await tick();
  old.resolve({sessions:[{session_id:'a2'}],complete:true});await tick();
  assert(texts().includes('a1'));assert(!texts().includes('a2'));assert(texts().includes('仅显示部分匹配结果'));
  setSessionContentQuery('甲');flush();calls[3].reject(new Error('old server'));await tick();
  assert(texts().includes('正文搜索暂不可用，仅显示标题匹配'));assert(texts().includes('a1'));
  setSessionContentQuery('正文');flush();calls[4].resolve({sessions:[{session_id:'unknown'}],complete:true});
  await tick();assert(texts().includes('部分匹配会话尚未载入，请重新打开会话列表'));
  setSessionContentQuery('late');flush();const late=calls[5];
  retireSessionContentSearch(true);state.composerAuthGeneration++;pref.userId='b';
  state.me={user_id:'b'};state.sessions=[{session_id:'b1',title:'B'}];renderSessions();
  late.resolve({sessions:[{session_id:'a2'}],complete:true});await tick();
  assert.equal(state.filter,'');assert(texts().includes('b1'));assert(!texts().includes('a2'));
  setSessionContentQuery('x'.repeat(129));flush();assert.equal(calls.length,6);
  assert(texts().includes('正文关键词最多128字，仅显示标题匹配'));
})().catch(e=>{console.error(e);process.exit(1)})
""")


def test_archive_owner_bound_read_write_and_strict_response(tmp_path):
    harness = r"""
const assert=require('node:assert/strict');
let calls=[], response;
const fetch=async(path,init)=>{calls.push({path,init});return response};
const authHeaders=()=>({});const csrfHeaders=()=>({});const NetMinder={ok(){},note(){}};
const parseError=async r=>Object.assign(new Error('error'),{status:r.status});
const answer=(data,cc='private, no-store')=>({ok:true,status:200,headers:{get:k=>cc},json:async()=>data});
"""
    run_node(tmp_path, harness + extract("request", API) + r"""
(async()=>{
 const get=owner=>request('/v1/session-archive',{expectedOwner:owner});
 const put=owner=>request('/v1/session-archive',{method:'PUT',expectedOwner:owner,body:{session_id:'s',archived:true}});
 await assert.rejects(()=>get(undefined));await assert.rejects(()=>put(''));assert.equal(calls.length,0);
 response=answer({archived_session_ids:['s']});assert.deepEqual(await get('owner-a'),['s']);
 response=answer({session_id:'s',archived:true});assert.deepEqual(await put('owner-a'),{session_id:'s',archived:true});
 for(const {path,init} of calls){ assert.equal(path,'/v1/session-archive');assert.equal(init.headers['X-Fenver-Expected-Owner'],'owner-a');assert.equal(init.redirect,'error');assert.equal(init.cache,'no-store');}
 assert.deepEqual(JSON.parse(calls[1].init.body),{session_id:'s',archived:true});
 for(const bad of [answer({archived_session_ids:['s','s']}),answer({archived_session_ids:[null]}),
 answer({archived_session_ids:[]},'no-store'),answer({archived_session_ids:[]},'private')]){
 response=bad;await assert.rejects(()=>get('owner-a'));
 }
 for(const bad of [answer({session_id:'other',archived:true}),answer({session_id:'s',archived:false}),answer({session_id:'s',archived:'true'}),answer({archived_session_ids:['s']})]){
 response=bad;await assert.rejects(()=>put('owner-a'));
 }
 const n=calls.length;response={ok:false,status:401};await assert.rejects(()=>put('owner-a'));assert.equal(calls.length,n+1);
})().catch(e=>{console.error(e);process.exit(1)})
""")


def test_archive_catalogue_filters_fallback_stale_and_no_write_replay(tmp_path):
    harness = r"""
const assert=require('node:assert/strict');
const pref={userId:'a',sessionId:'a1'};
const state={me:{user_id:'a'},composerAuthGeneration:1,filter:'',sessions:[
{session_id:'a1',title:'甲'},{session_id:'a2',title:'乙'}],sessionArchive:null,sessionArchiveView:false,sessionArchiveMutation:null};
const location={origin:'https://fixture.invalid'};
const tick=()=>new Promise(r=>setImmediate(r));
const get=[],put=[],notices=[];
const API={listSessionArchive:(o,signal)=>new Promise((resolve,reject)=>get.push({o,signal,resolve,reject})),
setSessionArchive:(s,a,o,signal)=>new Promise((resolve,reject)=>put.push({s,a,o,signal,resolve,reject}))};
function node(){return {textContent:'',children:[],attrs:{},classList:{toggle(){}},
set innerHTML(v){this.children=[]},appendChild(x){this.children.push(x)},setAttribute(k,v){this.attrs[k]=v}}}
const nodes={sessionGroups:node(),sessionArchiveToggle:node()};
const $=id=>nodes[id],document={createElement:node};
const groupLabel=()=> '今天',sessionItem=s=>({textContent:s.session_id});
const currentSessionContentSearch=()=>false,setStatus=m=>notices.push(m);
const texts=()=>nodes.sessionGroups.children.map(x=>x.textContent);
"""
    actual = "\n".join(extract(name) for name in ("sessionArchiveScope","currentSessionArchive",
        "retireSessionArchive","refreshSessionArchive","changeSessionArchive","renderSessions"))
    run_node(tmp_path, harness + actual + r"""
(async()=>{
 renderSessions();assert(texts().includes('a1')&&texts().includes('a2'));
 refreshSessionArchive();get[0].resolve(['a2']);await tick();
 assert(texts().includes('a1')&&!texts().includes('a2'));
 state.sessionArchiveView=true;renderSessions();assert(!texts().includes('a1')&&texts().includes('a2'));
 state.filter='甲';renderSessions();assert(texts().includes('a1'));state.filter='';
 state.sessionArchiveView=false;
 const pending=refreshSessionArchive();const old=get[1];
 const mutation=changeSessionArchive('a1',true,state.sessionArchive);
 assert(old.signal.aborted);assert.equal(put[0].o,'a');assert.equal(put[0].s,'a1');
 await changeSessionArchive('a2',false,state.sessionArchive);assert.equal(put.length,1);
 old.resolve([]);await pending;put[0].resolve({session_id:'a1',archived:true});await tick();
 assert.equal(pref.sessionId,'a1');assert(!texts().includes('a1'));get[2].resolve(['a1','a2']);await mutation;
 state.sessionArchiveView=true;
 const unknown=changeSessionArchive('a1',false,state.sessionArchive);
 put[1].reject(new Error('offline'));await tick();assert.equal(put.length,2);assert(notices.length);
 assert(texts().includes('a1')&&texts().includes('a2'));
 get[3].reject(new Error('legacy'));await unknown;
 assert(texts().includes('归档状态暂不可用，显示全部会话'));
 refreshSessionArchive();const late=get[4];retireSessionArchive();state.composerAuthGeneration++;
 pref.userId='b';state.me={user_id:'b'};state.sessions=[{session_id:'b1',title:'新账号'}];renderSessions();
 assert(late.signal.aborted);late.resolve(['b1']);await tick();assert(texts().includes('b1'));
})().catch(e=>{console.error(e);process.exit(1)})
""")


def test_archive_cold_boot_waits_for_confirmed_auth_and_loads_once(tmp_path):
    boot = extract("boot")
    auth_ready = boot.index("if (state.me) hideAuth()")
    assert auth_ready < boot.index("refreshSessionArchiveAfterAuthReady()")
    harness = r"""
const assert=require('node:assert/strict');
const pref={userId:'a'};
const state={me:{user_id:'a'},composerAuthGeneration:1,composerAuthBlocked:true,
 sessionArchive:null,sessionArchiveMutation:null,sessionArchiveView:false,sessions:[]};
const location={origin:'https://fixture.invalid'};
const list=[],reads=[];
const API={listSessions:async o=>{list.push(o);return {sessions:[{session_id:'s'}]}},
listSessionArchive:(o,s)=>new Promise(resolve=>reads.push({o,s,resolve}))};
const renderSessions=()=>{};
const tick=()=>new Promise(r=>setImmediate(r));
"""
    actual = "\n".join(extract(name) for name in ("loadSessions","sessionArchiveScope",
        "currentSessionArchive","refreshSessionArchive","refreshSessionArchiveAfterAuthReady"))
    run_node(tmp_path, harness + actual + r"""
(async()=>{
 // Cold boot reads the owner catalog during the neutral auth overlay,
 // but cannot paint archive metadata until the overlay is retired.
 await loadSessions();assert.deepEqual(list,['a']);assert.equal(reads.length,0);
 refreshSessionArchiveAfterAuthReady();assert.equal(reads.length,0);
 state.composerAuthBlocked=false;
 refreshSessionArchiveAfterAuthReady();refreshSessionArchiveAfterAuthReady();
 assert.equal(reads.length,1);assert.equal(reads[0].o,'a');
 reads[0].resolve(['s']);await tick();assert(state.sessionArchive.ids.has('s'));
 refreshSessionArchiveAfterAuthReady();assert.equal(reads.length,1);
 state.me=null;refreshSessionArchiveAfterAuthReady();assert.equal(reads.length,1);
})().catch(e=>{console.error(e);process.exit(1)})
""")


def test_session_catalogue_latest_request_wins_and_old_failures_are_ignored(tmp_path):
    harness = r"""
const assert=require('node:assert/strict');
const pref={userId:'a'};
const location={origin:'https://fixture.invalid'};
const state={me:{user_id:'a'},composerAuthGeneration:1,sessions:[{session_id:'previous'}]};
const reads=[], paints=[];
let archiveReads=0;
const API={listSessions:owner=>new Promise((resolve,reject)=>reads.push({owner,resolve,reject}))};
const renderSessions=()=>paints.push(state.sessions.map(s=>s.session_id));
const refreshSessionArchive=async()=>{archiveReads++};
"""
    run_node(tmp_path, harness + extract("loadSessions") + r"""
(async()=>{
  const older=loadSessions(), newer=loadSessions();
  reads[1].resolve({sessions:[{session_id:'fresh'}]});await newer;
  reads[0].resolve({sessions:[{session_id:'deleted'}]});await older;
  assert.deepEqual(state.sessions,[{session_id:'fresh'}]);
  assert.deepEqual(paints,[['fresh']]);assert.equal(archiveReads,1);
  const staleFailure=loadSessions(), latest=loadSessions();
  reads[3].resolve({sessions:[{session_id:'latest'}]});await latest;
  reads[2].reject(new Error('obsolete failure'));await staleFailure;
  const currentFailure=loadSessions();reads[4].reject(new Error('current failure'));
  await assert.rejects(currentFailure,/current failure/);
  assert.deepEqual(state.sessions,[{session_id:'latest'}]);
  assert.equal(archiveReads,2);
  const oldAuth=loadSessions();state.composerAuthGeneration++;
  reads[5].reject(new Error('old auth failure'));await oldAuth;
  const oldOwner=loadSessions();
  pref.userId='b';state.me={user_id:'b'};state.composerAuthGeneration++;
  const newOwner=loadSessions();
  reads[7].resolve({sessions:[{session_id:'b1'}]});await newOwner;
  reads[6].resolve({sessions:[{session_id:'a1'}]});await oldOwner;
  assert.deepEqual(state.sessions,[{session_id:'b1'}]);
  assert.deepEqual(paints,[['fresh'],['latest'],['b1']]);
  assert.deepEqual(reads.map(r=>r.owner),['a','a','a','a','a','a','a','b']);
})().catch(e=>{console.error(e);process.exit(1)})
""")
