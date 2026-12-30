"""Run the actual Web memory UI and transport in a synthetic Node DOM.

No production network, real accounts, or model calls. The delayed-read test
also runs against the old source (its reset cleared only visible nodes), so it
is a behavioral negative control rather than a missing-function assertion.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
JS = (STATIC / "app.js").read_text(encoding="utf-8")
API = (STATIC / "api.js").read_text(encoding="utf-8")
UI = JS[JS.index("function emptyItem("):JS.index('/** 设置一级列表顶上的身份卡。')]
HARNESS = r"""
const assert = require('node:assert/strict');
const state={me:{user_id:'owner-a'},composerAuthGeneration:1,composerAuthBlocked:false,
 switching:false,memoryQuery:''};
const pref={userId:'owner-a'}, location={origin:'https://fixture.invalid'};
function node(){return {value:'',textContent:'',children:[],attrs:{},
 set innerHTML(v){this.children=[]}, appendChild(x){this.children.push(x)}, append(...xs){this.children.push(...xs)},
 setAttribute(k,v){this.attrs[k]=v}}}
const elems=Object.fromEntries(['memoryList','memoryVal','memoryInput','memoryQuery'].map(k=>[k,node()]));
const $=k=>elems[k], document={createElement:node};
const notes=[], setStatus=(...args)=>notes.push(args);
const calls=[];
function issue(kind,args){const call={kind,args};calls.push(call);return new Promise((resolve,reject)=>Object.assign(call,{resolve,reject}))}
const API={listMemory:(...args)=>issue('list',args), searchMemory:(...args)=>issue('search',args),
 addMemory:(...args)=>issue('add',args),deleteMemory:(...args)=>issue('delete',args)};
function switchTo(owner){state.composerAuthGeneration++;state.me={user_id:owner};pref.userId=owner;
 if(typeof resetMemoryView==='function')resetMemoryView();
 else {state.memoryQuery=''; $('memoryList').innerHTML=''; $('memoryQuery').value=''} }
const row=(id,content)=>({id,content,weight:1});
const texts=()=>$('memoryList').children.map(li=>li.children[1]?.textContent||li.textContent);
const tick=()=>new Promise(r=>setImmediate(r));
"""


def run_node(tmp_path, scenario, source=HARNESS + UI):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    p = tmp_path / "memory.cjs"
    p.write_text(source + "\n(async()=>{\n" + scenario + "\n})().catch(e=>{console.error(e);process.exit(1)})", encoding="utf-8")
    result = subprocess.run(["node", str(p)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_old_list_cannot_paint_other_owner_even_after_reset(tmp_path):
    run_node(tmp_path, r"""
    const a=loadMemories();
    switchTo('owner-b');const b=loadMemories();
    calls[1].resolve({memories:[row('b','B synthetic private')]});await b;
    calls[0].resolve({memories:[row('a','A synthetic private')]});await a;
    assert.deepEqual(texts(),['B synthetic private']);
    assert.equal($('memoryVal').textContent,'1 条');
    assert.equal(calls[0].args[1],'owner-a');assert.equal(calls[1].args[1],'owner-b');
    """)


def test_query_ticket_and_a_b_a_reject_late_success_and_error(tmp_path):
    run_node(tmp_path,r"""
    const initial=loadMemories();calls[0].resolve({memories:[row('a','all')]});await initial;
    const oldDelete=$('memoryList').children[0].children[2].onclick;
    state.memoryQuery='needle';const q1=loadMemories();
    state.memoryQuery='';const q2=loadMemories();
    calls[2].resolve({memories:[row('a','latest-all'),row('a2','latest-two')]});await q2;
    calls[1].resolve({results:[row('q','old-search')]});await q1;
    assert.deepEqual(texts(),['latest-all','latest-two']);assert.equal($('memoryVal').textContent,'2 条');
    await oldDelete();assert.equal(calls.length,3);
    const late=loadMemories();switchTo('owner-b');switchTo('owner-a');
    $('memoryInput').value='fresh draft';const latest=loadMemories();
    calls[4].resolve({memories:[row('z','fresh')]});await latest;
    calls[3].reject(new Error('obsolete private error'));await late;
    assert.deepEqual(texts(),['fresh']);assert.equal($('memoryInput').value,'fresh draft');
    """)


def test_old_mutation_receipt_cannot_clear_new_draft_or_refresh_new_identity(tmp_path):
    run_node(tmp_path,r"""
    const read=loadMemories();calls[0].resolve({memories:[row('a','A')]});await read;
    const oldDelete=$('memoryList').children[0].children[2].onclick;
    $('memoryInput').value='A draft';const add=submitMemoryAdd();
    assert.deepEqual(calls[1].args,['A draft','owner-a']);
    // Its in-flight mutation must have revoked the stale button.
    await oldDelete();assert.equal(calls.length,2);
    switchTo('owner-b');assert.equal($('memoryInput').value,'');assert.equal($('memoryVal').textContent,'');
    $('memoryInput').value='B draft';const b=loadMemories();calls[2].resolve({memories:[row('b','B')]});await b;
    calls[1].resolve({status:'success',memory_id:'a-new'});await add;
    assert.equal(calls.length,3);assert.equal($('memoryInput').value,'B draft');assert.deepEqual(texts(),['B']);
    await oldDelete();assert.equal(calls.length,3);
    """)


def test_zero_delete_receipt_refreshes_without_claiming_success(tmp_path):
    run_node(tmp_path,r"""
    const read=loadMemories();calls[0].resolve({memories:[row('selected','A')]});await read;
    const click=$('memoryList').children[0].children[2].onclick;
    const deleting=click();await click();assert.equal(calls.length,2);
    assert.deepEqual(calls[1].args,[['selected'],'owner-a']);
    calls[1].resolve({status:'success',deleted_count:0});await deleting;
    assert.match(notes.at(-1)[0],/未确认删除/);assert.equal(calls.length,3);
    calls[2].resolve({memories:[]});await tick();assert.deepEqual(texts(),['还没有记忆']);
    """)


def test_real_api_owner_bound_four_routes_refuse_reauth_retry_or_legacy_receipt(tmp_path):
    run_node(tmp_path, r"""
    const assert=require('node:assert/strict');const calls=[];
    let status=200, protocol=true;
    global.fetch=async(path,init)=>{calls.push([path,init]);
      const headers={'Content-Type':'application/json','Cache-Control':'no-store'};
      if(protocol)headers['X-Fenver-Memory-Scope']='owner-bound-v1';
      return new Response(JSON.stringify({status:'success',memories:[],results:[],memory_id:'id',deleted_count:1}),{status,headers});};
    const ops=[owner=>API.listMemory(50,owner),owner=>API.searchMemory('q',20,owner),
      owner=>API.addMemory('private',owner),owner=>API.deleteMemory(['selected'],owner)];
    for(const op of ops){
      const n=calls.length;await assert.rejects(op(undefined));assert.equal(calls.length,n);
      status=200;protocol=true;await op('owner-a');let init=calls.at(-1)[1];
      assert.equal(init.headers['X-Fenver-Expected-Owner'],'owner-a');
      assert.equal(init.redirect,'error');assert.equal(init.cache,'no-store');
      if(init.body){const body=JSON.parse(init.body);assert(!('user_id' in body));assert(!('owner' in body));assert.equal(init.headers['X-CSRF'],'1')}
      for(const bad of [401,409,428]){status=bad;const prior=calls.length;await assert.rejects(op('owner-a'));assert.equal(calls.length,prior+1)}
      status=200;protocol=false;await assert.rejects(op('owner-a'),/未核对/);
    }
    """, source=API)


def test_confirmed_identity_probe_preserves_same_owner_draft_and_clears_changed_or_failed_owner(tmp_path):
    who = JS[JS.index("async function loadWho("):JS.index("function applyRole()")]
    source = HARNESS + UI + who + r"""
    API.me=()=>issue('me',[]);
    const ensureIdentityFromMe=me=>{pref.userId=me.user_id};
    const touchIdentity=()=>{}, applyRole=()=>{}, SHELL={setOwner:()=>{}};
    """
    run_node(tmp_path,r"""
    const first=loadMemories();calls[0].resolve({memories:[row('a','A private')]});await first;
    $('memoryInput').value='same owner draft';$('memoryQuery').value='same query';
    const same=loadWho();calls[1].resolve({user_id:'owner-a'});await same;
    assert.equal($('memoryInput').value,'same owner draft');assert.equal($('memoryQuery').value,'same query');
    assert.deepEqual(texts(),['A private']);assert.equal(notes.at(-1)[0],'');
    const changed=loadWho();calls[2].resolve({user_id:'owner-b'});await changed;
    assert.equal(pref.userId,'owner-b');assert.equal($('memoryInput').value,'');
    assert.deepEqual(texts(),[]);assert.equal($('memoryVal').textContent,'');
    const stale=loadWho();switchTo('owner-a');switchTo('owner-b');$('memoryInput').value='fresh B draft';
    calls[3].resolve({user_id:'owner-b'});assert.equal(await stale,null);
    assert.equal($('memoryInput').value,'fresh B draft');
    const failed=loadWho();calls[4].reject(Object.assign(new Error('signed out'),{status:401}));await failed;
    assert.equal(state.me,null);assert.equal($('memoryInput').value,'');assert.deepEqual(texts(),[]);
    """,source=source)
