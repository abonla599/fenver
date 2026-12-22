"""Network-free execution of the actual diagnostic inline script under Node.

No external fetch, local storage, real credentials or backend startup.
"""
from pathlib import Path
import re
import shutil
import subprocess

import pytest


NODE = shutil.which("node")
PROBE = Path(__file__).resolve().parents[1] / "app/web/site/probe.html"


@pytest.mark.skipif(NODE is None, reason="Node is required for the offline JS fixture")
def test_probe_bad_key_timeout_abort_and_report_redaction():
    source = re.search(r"<script>(.*?)</script>", PROBE.read_text(encoding="utf-8"), re.S).group(1)
    fixture = r"""
const vm = require("node:vm");
const assert = require("node:assert/strict");
const elements = {};
const element = id => elements[id] || (elements[id] = {value:"", disabled:false, textContent:"", innerHTML:""});
const fake = "fixture-not-real";
element("base").value = "https://provider.invalid";
element("model").value = "fixture";
element("key").value = fake;
const requests = [];
let mode = "normal";
const packet = new TextEncoder().encode('data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"fixture-not-real"}],"usage":{"prompt_tokens":1,"unknown":"fixture-not-real"}}\n\n');
function mockFetch(url, options) {
  assert.equal(url, "https://provider.invalid/chat/completions");
  const auth = options.headers.authorization;
  const req = JSON.parse(options.body);
  requests.push({auth, req});
  if (auth === "Bearer invalid-probe-fixture") {
    return Promise.resolve({ok:false,status:401,text:()=>{throw Error("MUST NOT READ " + fake)}});
  }
  assert.equal(auth, "Bearer " + fake);
  if (!req.stream) {
    if (mode === "timeout") return new Promise(() => {});
    return Promise.resolve({ok:true,json:async()=>({usage:{prompt_tokens:1,unknown:fake}})});
  }
  const slow = req.messages[0].content.startsWith("从 1");
  let first = true;
  return Promise.resolve({ok:true,body:{getReader:()=>({read:()=>{
    if(first) {first=false;return Promise.resolve({value:packet,done:false});}
    if(!slow) return Promise.resolve({done:true});
    return new Promise((_,reject)=>options.signal.addEventListener("abort",()=>reject(Object.assign(new Error(fake),{name:"AbortError"})),{once:true}));
  }})}});
}
const context = vm.createContext({
  document:{getElementById:element}, navigator:{userAgent:"fixture"},
  AbortController, TextDecoder, Date, performance,
  fetch:mockFetch, setTimeout:(fn,ms)=>setTimeout(fn,ms===20000?100:5), clearTimeout
});
vm.runInContext(require("node:fs").readFileSync(0,"utf8"),context);
(async()=>{
  await element("run").onclick();
  assert.equal(element("key").value,fake);
  const report=element("report").textContent;
  assert.match(report,/OK\s+4\. .*HTTP 401/);
  assert.match(report,/OK\s+5\./);
  assert.equal(report.includes(fake),false);
  assert.equal(element("run").disabled,false);
  assert.ok(requests.some(r=>r.req.stream_options?.include_usage===true));
  mode="timeout";
  await element("run").onclick();
  assert.match(element("report").textContent,/FAIL 3\. .*请求超时/);
  assert.match(element("report").textContent,/OK\s+4\./);
  assert.equal(element("key").value,fake);
  assert.equal(element("one").disabled,false);
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    result = subprocess.run([NODE, "-e", fixture], input=source, text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
