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
        "currentSessionContentSearch","setSessionContentQuery","fetchSessionContentSearch","renderSessions"))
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
