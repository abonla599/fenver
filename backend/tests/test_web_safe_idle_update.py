"""Execute the actual Web build watcher with deterministic network and idle state."""
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"

HARNESS = r"""
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const js = fs.readFileSync(process.argv[2], 'utf8');
const policy = js.slice(js.indexOf('function staleBuild('), js.indexOf('async function boot()'));
const flush = () => new Promise(resolve => setImmediate(resolve));
function fixture() {
  let now = 1000, seq = 0, live = '101', offline = false, hold = false;
  let focus = false, edits = false, uploads = false, layers = 0;
  let notice, timers = new Map(), listeners = {}, requests = [], jumps = [], waiting = [];
  const input = {value:''};
  const state = {pending: [], queues: {}, compactingBySession: {}};
  const doc = {hidden:false, activeElement:{matches:()=>focus},
    addEventListener:(name,fn)=>{listeners[name]=fn},
    createElement:()=>({setAttribute(){},remove(){notice=null}})};
  const schedule = (fn,ms,repeat=false) => { const id=++seq; timers.set(id,{fn,ms,repeat,at:now+ms}); return id; };
  const ctx = vm.createContext({
    Date:{now:()=>now}, URLSearchParams, encodeURIComponent,
    location:{pathname:'/app/',search:'',replace:url=>jumps.push(url)},
    fetch:(url,opts)=>{
      assert.match(url,/^sw\.js\?build-check=/); assert.equal(opts.cache,'no-store');
      requests.push(url); const version=live, fail=offline;
      const reply=()=>fail?Promise.reject(new Error('offline')):Promise.resolve({ok:true,text:async()=>`const V = "${version}";`});
      if(hold) return new Promise((resolve,reject)=>waiting.push(()=>reply().then(resolve,reject)));
      return reply();
    },
    document:doc, window:{addEventListener:(name,fn)=>{listeners[name]=fn}},
    SHELL:{present:false}, $:id=>id==='input'?input:id==='messages'?{querySelector:()=>edits}:{before:el=>notice=el},
    state, replyDraft:null, composerTextDrafts:new Map(), attachmentDrafts:new Map(),
    attachmentOperationsBusy:()=>uploads, answeredEditDrafts:new Map(),
    voice:{}, cam:{}, Layers:{depth:()=>layers},
    setTimeout:(fn,ms)=>schedule(fn,ms), clearTimeout:id=>timers.delete(id),
    setInterval:(fn,ms)=>schedule(fn,ms,true)
  });
  vm.runInContext(policy,ctx);
  const advance=async ms=>{
    const end=now+ms;
    while(true){
      const next=[...timers.entries()].filter(([,t])=>t.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];
      if(!next) break;
      const [id,t]=next; now=t.at;
      if(t.repeat) t.at+=t.ms; else timers.delete(id);
      t.fn(); await flush();
    }
    now=end; await flush();
  };
  return {ctx,state,input,doc,requests,jumps,waiting,advance,
    watch:async()=>{vm.runInContext("watchWebBuild('101')",ctx);await flush()},
    event:async name=>{listeners[name]?.({persisted:true});await flush()},
    version:v=>live=v, offline:v=>offline=v, hold:v=>hold=v,
    focus:v=>focus=v, edits:v=>edits=v, uploads:v=>uploads=v, layers:v=>layers=v,
    notice:()=>notice};
}
(async()=>{
  // A visible idle tab discovers updates on resume AND without a resume event.
  let f=fixture(); await f.watch(); assert.deepEqual(f.jumps,[]);
  f.version('202'); await f.event('online'); assert.deepEqual(f.jumps,['/app/?b=202']);
  f=fixture(); await f.watch(); f.version('202'); await f.advance(60000);
  assert.deepEqual(f.jumps,['/app/?b=202']);
  // Every protection must block refresh while work exists, then resume automatically.
  const blockers=[
    [f=>f.input.value='unsent',f=>f.input.value=''],
    [f=>f.state.pending.push({}),f=>f.state.pending=[]],
    [f=>f.ctx.replyDraft={},f=>f.ctx.replyDraft=null],
    [f=>f.ctx.composerTextDrafts.set('other','draft'),f=>f.ctx.composerTextDrafts.clear()],
    [f=>f.ctx.attachmentDrafts.set('other',[]),f=>f.ctx.attachmentDrafts.clear()],
    [f=>f.ctx.answeredEditDrafts.set('other','edit'),f=>f.ctx.answeredEditDrafts.clear()],
    [f=>f.edits(true),f=>f.edits(false)],
    [f=>f.uploads(true),f=>f.uploads(false)],
    [f=>f.state.streaming=true,f=>f.state.streaming=false],
    [f=>f.state.controller={},f=>f.state.controller=null],
    [f=>f.state.pendingDispatch={},f=>f.state.pendingDispatch=null],
    [f=>f.state.queues={other:{items:[{}]}},f=>f.state.queues={}],
    [f=>f.state.switching=true,f=>f.state.switching=false],
    [f=>f.state.registering=true,f=>f.state.registering=false],
    [f=>f.state.compactingBySession={other:true},f=>f.state.compactingBySession={other:false}],
    [f=>f.ctx.voice.armed=true,f=>f.ctx.voice.armed=false],
    [f=>f.ctx.cam.stream={},f=>f.ctx.cam.stream=null],
    [f=>f.layers(1),f=>f.layers(0)],
    [f=>f.focus(true),f=>f.focus(false)],
  ];
  for(const [block,release] of blockers){
    f=fixture();block(f);f.version('202');await f.watch();assert.ok(f.notice());
    await f.advance(4000);assert.deepEqual(f.jumps,[]);assert.equal(f.requests.length,1,'busy checks must not poll network');
    release(f);await f.advance(1000);assert.deepEqual(f.jumps,['/app/?b=202']);
  }
  // A rollback or another deployment invalidates the formerly pending jump.
  f=fixture();f.state.streaming=true;f.version('202');await f.watch();
  f.state.streaming=false;f.version('101');await f.advance(1000);assert.deepEqual(f.jumps,[]);assert.equal(f.notice(),null);
  f=fixture();f.state.streaming=true;f.version('202');await f.watch();
  f.state.streaming=false;f.version('303');await f.advance(1000);assert.deepEqual(f.jumps,['/app/?b=303']);
  // Offline re-confirmation never jumps from stale evidence. Recover and re-check.
  f=fixture();f.input.value='draft';f.version('202');await f.watch();f.input.value='';f.offline(true);
  await f.advance(1000);assert.deepEqual(f.jumps,[]);assert.ok(f.notice());
  f.offline(false);await f.event('online');assert.deepEqual(f.jumps,['/app/?b=202']);
  // Hidden page is never reloaded; delayed response re-checks current activity.
  f=fixture(); f.doc.hidden=true; f.version('202'); await f.watch();assert.equal(f.requests.length,0);
  await f.advance(60000);assert.deepEqual(f.jumps,[]);f.doc.hidden=false;await f.event('visibilitychange');assert.deepEqual(f.jumps,['/app/?b=202']);
  f=fixture();f.hold(true);f.version('202');await f.watch();f.input.value='new draft';f.waiting.shift()();await flush();
  assert.deepEqual(f.jumps,[]);assert.ok(f.notice());f.hold(false);f.input.value='';await f.advance(1000);assert.deepEqual(f.jumps,['/app/?b=202']);
  f=fixture();f.version('202');f.hold(true);await f.watch();f.version('303');await f.event('online');
  f.waiting.pop()();await flush();f.waiting.shift()();await flush();assert.deepEqual(f.jumps,['/app/?b=303']);
  // Recent typing, even if it removes the last character, defers refresh until idle.
  f=fixture();await f.watch();f.version('202');await f.event('input');await f.event('online');
  await f.advance(1000);assert.deepEqual(f.jumps,[]);await f.advance(1000);assert.deepEqual(f.jumps,['/app/?b=202']);
  console.log('safe-idle build watcher: 28 behavioral scenarios passed');
})().catch(e=>{console.error(e);process.exit(1)});
"""


def test_actual_web_build_watcher_safely_auto_updates(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = tmp_path / "safe-idle-update.cjs"
    script.write_text(HARNESS, encoding="utf-8")
    result = subprocess.run([node, str(script), str(STATIC / "app.js")],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
