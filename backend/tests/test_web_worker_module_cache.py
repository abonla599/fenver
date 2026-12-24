"""Run the actual PWA worker with simulated CacheStorage and network generations."""
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"

HARNESS = r"""
const fs=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const source=fs.readFileSync(process.argv[2],"utf8").replaceAll("__ASSET_TOKEN__","1234");
const origin="https://example.test", base=origin+"/app/sw.js";
const handlers={}, data=new Map(), network=[];
let generation="1234", online=true, skipped=0, putCount=0;
let mismatchNav=false, mismatchAsset=false;
const key=x=>new URL(typeof x==="string"?x:x.url,base).href;
const make=(text,cache)=>new Response(text,{headers:{"cache-control":cache}});
async function get(req) {
  network.push(req.url);
  if (!online) throw Error("offline");
  const u=new URL(req.url);
  if (u.pathname==="/app/" || u.pathname==="/app/index.html") {
    return make('window.__ASSETS__ = "'+(mismatchNav?"wrong":generation)+'";',"public, max-age=30");
  }
  const cache=u.search==="?v="+generation && !mismatchAsset ? "public, max-age=31536000, immutable" : "no-cache";
  return make(u.pathname+" version "+generation,cache);
}
const cache={
  async addAll(reqs){
    for(const req of reqs){
      assert.equal(req.cache,"reload");
      data.set(key(req),(await get(req)).clone());
    }
  },
  async match(req){return data.get(key(req))?.clone();},
  async put(req,res){putCount++; data.set(key(req),res.clone());},
};
const context=vm.createContext({
  Request, Response, URL, fetch:get,
  caches:{open:async()=>cache},
  self:{location:{href:base,origin},addEventListener:(name,fn)=>handlers[name]=fn,
        skipWaiting:async()=>{skipped++;}},
});
vm.runInContext(source,context);
function event(type, request){
  let result;
  handlers[type]({request,waitUntil:p=>{result=p;},respondWith:p=>{result=p;}});
  return result;
}
function req(path,mode="same-origin",method="GET"){return {url:origin+path,method,mode};}
(async()=>{
  mismatchNav=true;
  await assert.rejects(event("install"),/page version mismatch/);
  mismatchNav=false;
  mismatchAsset=true;
  await assert.rejects(event("install"),/asset version mismatch/);
  mismatchAsset=false;
  assert.equal(skipped,0);
  await event("install");
  assert.equal(skipped,1);
  const modules=["task-center.js","chat-trace.js","settings-feedback.js","schedule-page.js","device-context-page.js","app.js","vendor/highlight.min.js"];
  for(const p of modules) assert.ok(data.has(key(p+"?v=1234")),p);

  generation="5678"; // online HTML advances but old worker's offline bundle must not change.
  assert.match(await (await event("fetch",req("/app/","navigate"))).text(),/5678/);
  online=false;
  assert.match(await (await event("fetch",req("/app/?b=5678","navigate"))).text(),/1234/);
  for(const p of modules) {
    const response=await event("fetch",req("/app/"+p+"?v=1234"));
    assert.match(await response.text(),/1234/);
  }
  assert.equal(putCount,0);
  assert.equal(event("fetch",req("/app/chat-trace.js?v=5678")),undefined);
  assert.equal(event("fetch",req("/app/sw.js?build-check=1")),undefined);
  assert.equal(event("fetch",req("/v1/tasks")),undefined);
  assert.equal(event("fetch",req("/v1/device/context")),undefined);
  assert.equal(event("fetch",req("/v1/device/context","same-origin","DELETE")),undefined);
  assert.equal(event("fetch",req("/app/admin/export")),undefined);
  assert.equal(event("fetch",req("/app/task-center.js?v=1234","same-origin","POST")),undefined);

  data.delete(key("chat-trace.js?v=1234"));
  assert.equal((await event("fetch",req("/app/chat-trace.js?v=1234"))).type,"error");
  online=true;
  assert.match(await (await event("fetch",req("/app/chat-trace.js?v=1234"))).text(),/5678/);
  assert.ok(!data.has(key("chat-trace.js?v=1234")),"new script must not poison old version cache");
})().catch(e=>{console.error(e);process.exitCode=1});
"""


def test_worker_activates_only_consistent_shell_and_keeps_offline_bundle(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("需要 Node 运行 worker")
    script = tmp_path / "worker.cjs"
    script.write_text(HARNESS, encoding="utf-8")
    result = subprocess.run([node, str(script), str(STATIC / "sw.js")],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
