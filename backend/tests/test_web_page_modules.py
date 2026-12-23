"""按 index.html 的脚本顺序运行第一方模块。无网络、不读本机浏览器状态。"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app" / "web" / "static"


def _page(driver, mode="normal"):
    node = shutil.which("node")
    if not node:
        pytest.skip("需要 Node 运行页面模块")
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    scripts = [name for name in re.findall(r'<script src="([^"]+\.js)"', html)
               if not name.startswith("vendor/")]
    assert scripts[-1] == "app.js"
    for name in ("api.js", "task-center.js", "settings-feedback.js", "chat-trace.js"):
        assert scripts.count(name) == 1
    payload = {"scripts": scripts, "ids": re.findall(r'\bid="([^"]+)"', html), "driver": driver, "mode": mode}
    result = subprocess.run(
        [node, "-e", _PAGE], input=json.dumps(payload), text=True, encoding="utf-8",
        cwd=STATIC, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


_PAGE = r"""
const fs = require("node:fs"), vm = require("node:vm");
const {scripts, ids, driver, mode} = JSON.parse(fs.readFileSync(0, "utf8"));
function element() {
  const names = new Set();
  return {
    value:"", textContent:"", style:{}, dataset:{}, children:[], events:{},
    classList:{
      add(...keys) { keys.forEach(k => names.add(k)); },
      remove(...keys) { keys.forEach(k => names.delete(k)); },
      contains(key) { return names.has(key); },
      toggle(key, force) { force ? names.add(key) : names.delete(key); },
    },
    setAttribute() {}, removeAttribute() {}, getAttribute() { return null; },
    addEventListener(type, fn) { this.events[type] = fn; },
    appendChild(child) { this.children.push(child); return child; },
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
    querySelector() { return null; }, querySelectorAll() { return []; },
  };
}
const nodes = new Map(ids.map(id => [id, element()]));
const document = Object.assign(element(), {
  visibilityState:"hidden", body:element(), documentElement:element(),
  getElementById(id) { return nodes.get(id) || null; }, createElement:element,
});
const timers = new Set(), revoked = [], inserted = [];
const modules = ["task-center.js", "chat-trace.js", "settings-feedback.js"];
const missing = mode === "stale" ? modules : mode === "partial" || mode === "unavailable" ? ["chat-trace.js"] : [];
document.head = {appendChild(script) {
  inserted.push(script.src);
  const name = script.src.split("?")[0];
  if (mode === "unavailable") { script.onerror(); return; }
  if (mode !== "incompatible") vm.runInContext(fs.readFileSync(name,"utf8"), page, {filename:name});
  script.onload();
}};
const page = vm.createContext({
  document, window:{__ASSETS__:"1234",history:{replaceState(){}}, addEventListener(){}},
  navigator:{}, localStorage:{getItem:()=>null}, location:{protocol:"https:"},
  URL:{createObjectURL:file => "blob:" + file.name, revokeObjectURL:url => revoked.push(url)},
  timers, revoked, inserted,
  setInterval(fn) { timers.add(fn); return fn; }, clearInterval(fn) { timers.delete(fn); },
  setTimeout() { return 1; }, clearTimeout() {},
});
for (const name of scripts) {
  if (!missing.includes(name)) vm.runInContext(fs.readFileSync(name,"utf8"), page, {filename:name});
}
if (mode === "incompatible") vm.runInContext("createChatTrace.pageModuleVersion=0",page);
if (mode === "normal") vm.runInContext("bind()", page);
vm.runInContext("(async () => {" + driver + "})()", page)
  .then(value => process.stdout.write(JSON.stringify(value)))
  .catch(error => { console.error(error); process.exitCode = 1; });
"""


def test_actual_bindings_and_per_view_trace_clock():
    result = _page(r"""
      const other = createChatTrace($);
      const holder = {};
      accumulateTrace(holder, {type:"thinking", text:"验证"});
      traceTickStart();
      traceTickStart();
      other.traceTickStart();
      const both = timers.size;
      traceTickStop();
      const one = timers.size;
      other.traceTickStop();
      return [both, one, timers.size, holder.trace[0].text,
              typeof $("taskCreate").onsubmit, typeof $("fbSubmitBtn").onclick,
              typeof $("input").events.input];
    """)
    assert result == [2, 1, 0, "验证", "function", "function", "function"]


def test_switching_accounts_stops_old_screenshots_and_final_submission():
    result = _page(r"""
      const uploads = [], sent = [];
      let release;
      API.upload = file => new Promise(done => { uploads.push(file.name); release = done; });
      API.submitUserFeedback = async (...args) => { sent.push(args); return {id: "old"}; };
      $("fbText").value = "旧正文";
      $("fbEmail").value = "a@example.test";
      $("fbImageInput").events.change({target:{files:[
        {name:"1",type:"image/png"}, {name:"2",type:"image/png"}]}});
      const pending = $("fbSubmitBtn").onclick();
      await $("fbSubmitBtn").onclick();
      resetViewForIdentity();
      const reset = [$("fbText").value, $("fbEmail").value, $("fbImageInput").disabled];
      $("fbText").value = "新正文";
      release({id:"old-image"});
      await pending;
      return {uploads, sent, revoked, reset, text:$("fbText").value, status:$("fbStatus").textContent};
    """)
    assert result == {"uploads": ["1"], "sent": [], "revoked": ["blob:1", "blob:2"],
                      "reset": ["", "", False], "text": "新正文", "status": ""}


def test_feedback_retry_preserves_draft_and_discards_previous_account_receipt():
    result = _page(r"""
      let resolve;
      $("fbText").value = "草稿";
      API.submitUserFeedback = async () => { throw new Error("offline"); };
      await $("fbSubmitBtn").onclick();
      const failed = [$("fbText").value, $("fbText").disabled, $("fbSubmitBtn").disabled];
      API.submitUserFeedback = () => new Promise(done => { resolve = done; });
      const pending = $("fbSubmitBtn").onclick();
      resetViewForIdentity();
      $("fbText").value = "下一位";
      resolve({id:"old"});
      await pending;
      const switched = [$("fbText").value, $("fbStatus").textContent];
      API.submitUserFeedback = async (text) => ({id: text === "下一位" ? "FB-2" : "wrong"});
      await $("fbSubmitBtn").onclick();
      return {failed, switched, text:$("fbText").value, status:$("fbStatus").textContent};
    """)
    assert result["failed"] == ["草稿", False, False]
    assert result["switched"] == ["下一位", ""]
    assert result["text"] == "" and "FB-2" in result["status"]


@pytest.mark.parametrize("mode,count", [("normal", 0), ("stale", 3), ("partial", 1)])
def test_page_module_recovery_before_binding(mode, count):
    result = _page(r"""
      await ensurePageModules();
      if (!taskCenter) bind();
      await ensurePageModules();
      return {
        loads: inserted,
        task: typeof $("taskCreate").onsubmit,
        feedback: typeof $("fbSubmitBtn").onclick,
        trace: typeof paintTrace,
      };
    """, mode)
    expected = ["task-center.js?v=1234", "chat-trace.js?v=1234", "settings-feedback.js?v=1234"]
    assert result["loads"] == ([] if count == 0 else expected if count == 3 else [expected[1]])
    assert (result["task"], result["feedback"], result["trace"]) == ("function",) * 3


@pytest.mark.parametrize("mode", ["unavailable", "incompatible"])
def test_module_failure_does_not_migrate_auth_or_bind_partial_ui(mode):
    result = _page(r"""
      const calls = [];
      upgradeIdentitiesToCookie = async () => { calls.push("migrate"); };
      bind = () => { calls.push("bind"); };
      checkBuild = token => { calls.push("check:" + token); };
      $("input").value = "keep this";
      await boot();
      return {calls, text:$("authPending").textContent, pending:$("authModal").classList.contains("pending"),
              draft:$("input").value, task:typeof $("taskCreate").onsubmit, inserted};
    """, mode)
    assert result["calls"] == ["check:1234"]
    assert "无需重新登录" in result["text"] and result["pending"]
    assert result["draft"] == "keep this" and result["task"] == "undefined"
    assert result["inserted"] == ["chat-trace.js?v=1234"]
