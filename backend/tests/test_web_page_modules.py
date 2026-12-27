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
    for name in ("api.js", "task-center.js", "settings-feedback.js", "chat-trace.js", "schedule-page.js", "device-context-page.js"):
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
  let markup = "";
  return {
    value:"", textContent:"", style:{}, dataset:{}, children:[], events:{}, firstChild:{nodeValue:""},
    classList:{
      add(...keys) { keys.forEach(k => names.add(k)); },
      remove(...keys) { keys.forEach(k => names.delete(k)); },
      contains(key) { return names.has(key); },
      toggle(key, force) { force ? names.add(key) : names.delete(key); },
    },
    setAttribute() {}, removeAttribute() {}, getAttribute() { return null; },
    get innerHTML(){return markup;}, set innerHTML(v){markup=v;if(v==="")this.children=[];},
    get lastElementChild(){return this.children.at(-1)||null;}, focus(){},
    addEventListener(type, fn) { this.events[type] = fn; },
    appendChild(child) { this.children.push(child); return child; },
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
    querySelector() { return null; }, querySelectorAll() { return []; },
  };
}
const nodes = new Map(ids.map(id => [id, element()]));
if (mode === "old-device-markup") {
  for (const id of ids.filter(id=>id.startsWith("deviceContext") || id==="rowDeviceContext" || id==="paneDeviceContext")) nodes.delete(id);
}
const document = Object.assign(element(), {
  visibilityState:"hidden", body:element(), documentElement:element(),
  getElementById(id) { return nodes.get(id) || null; }, createElement:element,
});
const timers = new Set(), revoked = [], inserted = [];
const modules = ["task-center.js", "chat-trace.js", "settings-feedback.js", "schedule-page.js"];
const missing = mode === "stale" ? modules : mode === "partial" || mode === "unavailable" ? ["schedule-page.js"] : mode === "missing-device-module" ? ["device-context-page.js"] : [];
document.head = {appendChild(script) {
  inserted.push(script.src);
  const name = script.src.split("?")[0];
  if (mode === "unavailable") { script.onerror(); return; }
  if (mode !== "incompatible") vm.runInContext(fs.readFileSync(name,"utf8"), page, {filename:name});
  script.onload();
}};
const local = new Map();
const page = vm.createContext({
  document, window:{__ASSETS__:"1234",history:{replaceState(){}}, addEventListener(){}},
  performance:{now:()=>0},
  navigator:{}, localStorage:{getItem:k=>local.get(k)||null,setItem:(k,v)=>local.set(k,String(v)),removeItem:k=>local.delete(k)}, location:{protocol:"https:"},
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


@pytest.mark.parametrize("mode,count", [("normal", 0), ("stale", 4), ("partial", 1)])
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
    expected = ["task-center.js?v=1234", "chat-trace.js?v=1234", "settings-feedback.js?v=1234", "schedule-page.js?v=1234"]
    assert result["loads"] == ([] if count == 0 else expected if count == 4 else [expected[3]])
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
    assert result["inserted"] == ["schedule-page.js?v=1234" if mode == "unavailable" else "chat-trace.js?v=1234"]


def test_schedule_keeps_same_owner_draft_and_rejects_old_owner_reads_and_writes():
    result = _page(r"""
      const day="2026-12-23", writes=[], reads=[];
      const activate = id => {
        saveIdentities([{userId:id,username:id}]); setCurrent(id); state.me={user_id:id};
      };
      const data = text => ({day, count:1, items:[{text,at:"",done:false}], days:[day]});
      const names = () => $("schedItems").children.map(r => r.children[1].textContent);
      activate("A");
      API.getSchedule=async()=>{reads.push("A");return data("A-private");};
      await schedulePage.load();
      $("schedAdd").onclick();
      $("schedItems").children.at(-1).children[0].value="未提交草稿";
      // 点击另一行的勾选不等 blur timer，也不能丢掉输入中的草稿。
      $("schedItems").children[0].children[0].onclick();
      const checked=$("schedItems").children[0].className.includes("done");
      // 同一个账号回到该页：先收未失焦的一行，再保留草稿，不发 GET 覆写。
      await schedulePage.load();
      const sameOwner=[names(),reads.length];
      schedulePage.reset();
      const sameOwnerReset=names();
      $("schedAdd").onclick();
      $("schedItems").children.at(-1).children[0].onkeydown({key:"Escape",preventDefault(){}});
      $("schedAdd").onclick(); // blank row must also cancel if flushed before the save
      API.putSchedule=async(day,items)=>{writes.push(items.map(i=>i.text));throw Error("offline");};
      await $("schedSaveBtn").onclick();
      const failure=[$("schedDirty").textContent,$("schedSaveBtn").disabled];
      API.putSchedule=async(day,items)=>{writes.push(items.map(i=>i.text));return {day,items,count:items.length};};
      await $("schedSaveBtn").onclick();
      const saved=names();
      let releaseRead, rejectRead;
      API.getSchedule=()=>new Promise((resolve,reject)=>{releaseRead=resolve;rejectRead=reject;});
      const oldRead=schedulePage.load("2026-12-24");
      activate("B"); resetViewForIdentity();
      let unconfirmedReads = 0;
      API.getSchedule=async()=>{unconfirmedReads++; return data("B-private");};
      await schedulePage.load();
      if (unconfirmedReads !== 0) throw Error("unconfirmed identity read schedule");
      state.me={user_id:"B"};
      API.getSchedule=async()=>data("B-private");
      await schedulePage.load();
      releaseRead(data("old A response"));
      await oldRead;
      const afterRead=names();
      let releaseWrite;
      $("schedAdd").onclick();
      $("schedItems").children.at(-1).children[0].value="B draft";
      API.putSchedule=(day,items)=>new Promise(resolve=>{writes.push(items.map(i=>i.text));releaseWrite=resolve;});
      const oldWrite=$("schedSaveBtn").onclick();
      activate("A"); resetViewForIdentity();
      state.me={user_id:"A"}; // confirmed by /v1/auth/me in the real login path
      API.getSchedule=async()=>data("A-new");
      await schedulePage.load();
      releaseWrite(data("obsolete B receipt"));
      await oldWrite;
      const afterWrite=names();
      let oldFailure, authCalls=0;
      needsAuth=()=>{authCalls++;return true;};
      // A's delayed auth failure must not take B back to login.
      API.getSchedule=()=>new Promise((resolve,reject)=>{oldFailure=reject;});
      const pendingFailure=schedulePage.load("2026-12-24");
      activate("B"); resetViewForIdentity();
      state.me={user_id:"B"};
      API.getSchedule=async()=>data("B-new");
      await schedulePage.load();
      oldFailure(Object.assign(Error("A expired"),{status:401}));
      await pendingFailure;
      return {sameOwner,sameOwnerReset,checked,failure,saved,afterRead,afterWrite,writes,authCalls,final:names()};
    """)
    assert result["sameOwner"] == [["A-private", "未提交草稿"], 1] and result["checked"]
    assert result["sameOwnerReset"] == ["A-private", "未提交草稿"]
    assert "有未保存修改" in result["failure"][0] and result["failure"][1] is False
    assert result["saved"] == ["A-private", "未提交草稿"]
    assert result["afterRead"] == ["B-private"]
    assert result["afterWrite"] == ["A-new"]
    assert result["writes"] == [["A-private", "未提交草稿"], ["A-private", "未提交草稿"], ["B-private", "B draft"]]
    assert result["authCalls"] == 0 and result["final"] == ["B-new"]


def test_schedule_put_transport_never_reauth_replays_or_follows_redirect():
    node = shutil.which("node")
    if not node:
        pytest.skip("需要 Node")
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    start, end = api.index("  async function request("), api.index("  /* 断线不重跑整轮")
    driver = r"""
      const assert=require("node:assert/strict"), calls=[];
      const authHeaders=()=>({}), csrfHeaders=()=>({});
      const NetMinder={note(){},ok(){}};
      const parseError=async r=>Object.assign(Error("failed"),{status:r.status});
      const sessionTick=()=>{}, noteSessionExpiry=()=>{};
      const reauthOnce=async()=>{throw Error("must never reauth");};
      const askAdminReauth=async()=>{throw Error("must never ask admin reauth");};
      const statuses=[401,428,200];
      const fetch=async(path,opts)=>{
        calls.push([path,opts]);
        const status=statuses.shift();
        return {status,ok:status===200,json:async()=>({saved:true})};
      };
    """ + api[start:end] + r"""
    (async()=>{
      const body={day:"2026-12-23",items:[{text:"private",at:"",done:false}]};
      await assert.rejects(request("/v1/schedule",{method:"PUT",body}),e=>e.status===401);
      await assert.rejects(request("/v1/schedule",{method:"PUT",body}),e=>e.status===428);
      assert.equal(calls.length,2);
      await request("/v1/schedule",{method:"PUT",body});
      assert.equal(calls.length,3);
      for(const [path,opts] of calls){
        assert.equal(path,"/v1/schedule");
        assert.equal(opts.redirect,"error");
        assert.deepEqual(JSON.parse(opts.body),body);
      }
    })().catch(e=>{console.error(e);process.exitCode=1});
    """
    result = subprocess.run([node, "-e", driver],capture_output=True,text=True,timeout=15)
    assert result.returncode == 0, result.stderr


def test_provider_view_discards_previous_identity_reads_and_default_receipts():
    result = _page(r"""
      const account = id => { addIdentity({user_id:id,username:id}); resetViewForIdentity(); };
      const record = id => ({id,label:id,model:id,base_url:"https://example.test",has_key:true});
      const model = id => ({id,name:id,usable:true});
      const data = id => ({shared:[record(id)],mine:[],default:id,presets:{}});
      const models = id => ({models:[model(id)],default:id,presets:{}});
      renderModelSelect = () => {};
      account("A");
      pref.provider = "A-choice";
      let resolveRecords, resolveModels, resolveDefault;
      API.myProviders = () => new Promise(done => { resolveRecords = done; });
      API.models = () => new Promise(done => { resolveModels = done; });
      const oldRecords = loadProviders(), oldModels = loadModels();
      const row = providerRow(record("A-shared"), "shared");
      const star = row.children[2].children.find(node => node.title === "设为我的默认");
      let writes = 0;
      API.setMyDefaultProvider = () => new Promise(done => { writes++; resolveDefault = done; });
      const oldDefault = star.onclick();

      account("B");
      pref.provider = "B-choice";
      API.myProviders = async () => data("B-choice");
      API.models = async () => models("B-choice");
      await loadProviders(); await loadModels();
      resolveRecords(data("A-private")); resolveModels(models("A-private")); resolveDefault({});
      await Promise.all([oldRecords,oldModels,oldDefault]);
      await star.onclick();
      const switched = [Object.keys(state.providerRecords), state.providers.map(p=>p.id), pref.provider, writes];

      // The owner string becoming A again must not resurrect an earlier request.
      account("A");
      let stale;
      API.myProviders = () => new Promise(done => { stale = done; });
      const previous = loadProviders();
      account("B"); account("A");
      API.myProviders = async () => data("A-new");
      await loadProviders();
      stale(data("A-stale"));
      await previous;
      const aba = Object.keys(state.providerRecords);
      // A current same-owner failed sync still applies the local provider choice.
      API.setMyDefaultProvider = async () => { throw Error("offline"); };
      API.models = async () => models("A-new");
      const current = providerRow(record("A-new"), "shared").children[2].children.find(node=>node.title==="设为我的默认");
      await current.onclick();
      return {switched, aba, offline:pref.provider};
    """)
    assert result == {"switched": [["B-choice"], ["B-choice"], "B-choice", 1],
                      "aba": ["A-new"], "offline": "A-new"}


def test_provider_default_transport_never_replays_across_new_cookie():
    node = shutil.which("node")
    if not node:
        pytest.skip("需要 Node")
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    start, end = api.index("  async function request("), api.index("  /* 断线不重跑整轮")
    driver = r"""
      const assert=require("node:assert/strict"), calls=[];
      const authHeaders=()=>({}),csrfHeaders=()=>({});
      const NetMinder={note(){},ok(){}};
      const parseError=async r=>Object.assign(Error("failed"),{status:r.status});
      const sessionTick=()=>{},noteSessionExpiry=()=>{};
      const reauthOnce=async()=>{throw Error("must not reauthenticate");};
      const askAdminReauth=async()=>{throw Error("must not reauthenticate");};
      const statuses=[401,428,200];
      const fetch=async(path,opts)=>{
        calls.push([path,opts]); const status=statuses.shift();
        return {status,ok:status===200,json:async()=>({})};
      };
    """ + api[start:end] + r"""
    (async()=>{
      const path="/v1/me/providers/default", body={provider_id:"shared"};
      await assert.rejects(request(path,{method:"POST",body}),e=>e.status===401);
      await assert.rejects(request(path,{method:"POST",body}),e=>e.status===428);
      await request(path,{method:"POST",body});
      assert.equal(calls.length,3);
      for(const [p,o] of calls) {
        assert.equal(p,path); assert.equal(o.redirect,"error");
        assert.deepEqual(JSON.parse(o.body),body);
      }
    })().catch(e=>{console.error(e);process.exitCode=1});
    """
    result = subprocess.run([node, "-e", driver], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_device_context_settings_uses_actual_optional_factory_and_clears_on_reset():
    result = _page(r"""
      addIdentity({user_id:"A",username:"A"});
      state.me = {user_id:"A"};
      let reads = 0;
      API.deviceContextStatus = async () => {
        reads++;
        return {enabled:true,active:true,snapshot_count:1,last_received_age_seconds:12,expires_in_seconds:288};
      };
      window.history.pushState=()=>{};
      const pane=$("paneDeviceContext");
      document.querySelector=selector=>selector==='.set-page[data-page="devicecontext"]'?pane:null;
      document.querySelectorAll=selector=>selector===".set-page"?[pane,$("paneMemory")]:[];
      openSettings("devicecontext");
      const opened=[$("setPageTitle").textContent,Layers.top(),pane.classList.contains("hidden")];
      const noAutoReads=reads, initial=$("deviceContextState").textContent;
      await $("deviceContextRefresh").onclick();
      const visible = [$("deviceContextState").textContent, $("deviceContextAge").textContent, $("deviceContextScope").textContent];
      Layers.reconcile({layers:["settings"]});
      const back=[Layers.top(),$("deviceContextState").textContent,$("deviceContextRevoke").disabled];
      $("rowDeviceContext").onclick();
      await $("deviceContextRefresh").onclick();
      resetViewForIdentity();
      return {visible, opened, back, reads, noAutoReads, initial, cleared:$("deviceContextState").textContent, scope:$("deviceContextScope").textContent,
        bound:typeof $("rowDeviceContext").onclick, refreshDisabled:$("deviceContextRefresh").disabled};
    """)
    assert result["reads"] == 2
    assert result["opened"] == ["设备感知", "setPage", False]
    assert result["back"] == ["settings", "尚未查询", True]
    assert result["noAutoReads"] == 0 and "手动刷新" in result["initial"]
    assert result["bound"] == "function"
    assert result["refreshDisabled"] is True
    assert "并非实时连接" in result["visible"][0]
    assert "12 秒前" in result["visible"][1]
    assert "当前手机权限未知" in result["visible"][2]
    assert result["cleared"] == "尚未查询"
    assert result["scope"] == "当前授权状态未知"


@pytest.mark.parametrize("mode", ["old-device-markup", "missing-device-module"])
def test_device_optional_page_does_not_block_old_cached_shell_or_login(mode):
    result = _page(r"""
      bind();
      return [typeof deviceContextPage, typeof $("chatForm").onsubmit, typeof $("taskCreate").onsubmit];
    """, mode=mode)
    assert result == ["undefined", "function", "function"]


def test_device_context_view_no_poll_expiry_unsupported_invalid_and_owner_revoke_boundaries():
    result = _page(r"""
      let owner = "A", tick = 0, reads = 0, writes = 0, next, consent = true;
      const readOwners=[], writeOwners=[];
      let timeout;
      const api = {
        deviceContextStatus: async captured => { reads++; readOwners.push(captured); return await next(); },
        revokeDeviceContext: async captured => { writes++; writeOwners.push(captured); return await next(); },
      };
      const page = createDeviceContextPage({
        $, API:api, ownerId:()=>owner, confirmRevoke:()=>consent, now:()=>tick,
        schedule:(fn,delay)=>{timeout={fn,delay};return 1;}, cancel:()=>{timeout=null;}
      });
      const snap = (count=1) => ({enabled:true,active:true,snapshot_count:count,last_received_age_seconds:20,expires_in_seconds:5});
      const empty = {enabled:true,active:false,snapshot_count:0,last_received_age_seconds:null,expires_in_seconds:null};
      const view = () => [$("deviceContextState").textContent,$("deviceContextAge").textContent,$("deviceContextScope").textContent];
      page.bind();
      next = async () => snap();
      page.show();
      const initial=view(), beforeRead=reads;
      await $("deviceContextRefresh").onclick();
      const active = view(), expiryDelay=timeout.delay;
      tick += 5001;
      timeout.fn();
      const expired = view(), noPoll = reads;
      await $("deviceContextRevoke").onclick();
      const expiredRevokeDisabled=$("deviceContextRevoke").disabled;
      next = async () => ({...empty,enabled:false});
      await $("deviceContextRefresh").onclick();
      const disabled = view();
      next = async () => empty;
      await $("deviceContextRefresh").onclick();
      const noSnapshot = view(), noSnapshotRevokeDisabled=$("deviceContextRevoke").disabled;
      await $("deviceContextRevoke").onclick();
      next = async () => { throw Object.assign(Error("private"),{status:405}); };
      await $("deviceContextRefresh").onclick();
      const unsupported = view();
      next = async () => ({...snap(),expires_in_seconds:100000});
      await $("deviceContextRefresh").onclick();
      const malformed = view();
      next=async()=>({...snap(),nodes:[{text:"NEVER SHOW"}]});
      await $("deviceContextRefresh").onclick();
      const extraField=view(), extraFieldRevokeDisabled=$("deviceContextRevoke").disabled;
      await $("deviceContextRevoke").onclick();
      next=async()=>snap();
      await $("deviceContextRefresh").onclick();
      page.pause();
      const background=view(), backgroundTimer=timeout;
      next=async()=>{throw Object.assign(Error("private"),{status:404});};
      await $("deviceContextRefresh").onclick();
      const oldServer=view();
      await $("deviceContextRevoke").onclick();
      const legacyRevokeDisabled=$("deviceContextRevoke").disabled, legacyWrites=writes;

      // Late A response must never populate B (or a later A epoch).
      let release;
      next = () => new Promise(done=>{release=done;});
      const old = $("deviceContextRefresh").onclick();
      owner="B";
      next=async()=>empty;
      page.show();
      await $("deviceContextRefresh").onclick();
      owner="A";
      next=async()=>snap();
      page.show();
      await $("deviceContextRefresh").onclick();
      release(snap(3));
      await old;
      const aba = view();
      consent=false;
      await $("deviceContextRevoke").onclick();
      const deniedWrites=writes;
      consent=true;
      next=()=>new Promise(done=>{release=done;});
      const pending=$("deviceContextRevoke").onclick();
      await $("deviceContextRevoke").onclick();
      owner="B";
      next=async()=>empty;
      page.show();
      await $("deviceContextRefresh").onclick();
      owner="A";
      page.show();
      const waiting=view();
      release({ok:true,revoked:9});
      await pending;
      const late=view(), retryEnabled=!$("deviceContextRevoke").disabled;
      next=async()=>snap();
      await $("deviceContextRefresh").onclick();
      next=async()=>({ok:true,revoked:0});
      await $("deviceContextRevoke").onclick();
      const zero=view();
      await $("deviceContextRevoke").onclick();
      const receiptRevokeDisabled=$("deviceContextRevoke").disabled;
      next=async()=>snap();
      await $("deviceContextRefresh").onclick();
      next=async()=>{throw Error("response lost");};
      await $("deviceContextRevoke").onclick();
      const lost=view();
      await $("deviceContextRevoke").onclick();
      const lostRevokeDisabled=$("deviceContextRevoke").disabled;
      next=async()=>snap();
      await $("deviceContextRefresh").onclick();
      next=async()=>({ok:true,revoked:17,detail:"NEVER SHOW"});
      await $("deviceContextRevoke").onclick();
      const malformedReceipt=view(), malformedReceiptRevokeDisabled=$("deviceContextRevoke").disabled;
      next=async()=>{throw Object.assign(Error("private"),{status:409});};
      await $("deviceContextRefresh").onclick();
      const mismatch=view(), mismatchRevokeDisabled=$("deviceContextRevoke").disabled;
      owner="B";
      page.expireIfDue();
      const reset=view(), stopped=$("deviceContextRevoke").disabled;
      page.reset();
      return {initial,beforeRead,active,expiryDelay,expired,noPoll,expiredRevokeDisabled,disabled,noSnapshot,noSnapshotRevokeDisabled,unsupported,malformed,extraField,extraFieldRevokeDisabled,background,backgroundTimer,oldServer,legacyRevokeDisabled,legacyWrites,aba,deniedWrites,waiting,late,retryEnabled,zero,receiptRevokeDisabled,lost,lostRevokeDisabled,malformedReceipt,malformedReceiptRevokeDisabled,mismatch,mismatchRevokeDisabled,reset,stopped,writes,reads,readOwners,writeOwners};
    """)
    assert "手动刷新" in result["initial"][0] and result["beforeRead"] == 0
    assert "可用快照" in result["active"][0]
    assert all("NEVER SHOW" not in line for line in result["active"])
    assert result["expiryDelay"] == 4000
    assert "有效期已到" in result["expired"][0] and result["noPoll"] == 1
    assert result["expiredRevokeDisabled"]
    assert "未开启" in result["disabled"][0]
    assert result["noSnapshot"][0] == "当前没有可用快照" and result["noSnapshotRevokeDisabled"]
    assert "不支持状态查询" in result["unsupported"][0]
    assert "无法识别" in result["malformed"][0]
    assert "无法识别" in result["extraField"][0] and result["extraFieldRevokeDisabled"]
    assert all("NEVER SHOW" not in line for line in result["extraField"])
    assert "请刷新" in result["background"][0] and result["backgroundTimer"] is None
    assert "不支持状态查询" in result["oldServer"][0]
    assert result["legacyRevokeDisabled"] and result["legacyWrites"] == 0
    assert "有 1 份" in result["aba"][0] and "3 份" not in result["aba"][0]
    assert result["deniedWrites"] == 0
    assert "撤销请求尚未确认" in result["waiting"][0]
    assert result["late"] == result["waiting"] and not result["retryEnabled"]
    assert "撤销 0 份" in result["zero"][0] and result["receiptRevokeDisabled"]
    assert "未能确认撤销结果" in result["lost"][0] and result["lostRevokeDisabled"]
    assert "未能确认撤销结果" in result["malformedReceipt"][0] and result["malformedReceiptRevokeDisabled"]
    assert all("NEVER SHOW" not in line for line in result["malformedReceipt"])
    assert "账号身份无法确认" in result["mismatch"][0] and result["mismatchRevokeDisabled"]
    assert result["reset"][0] == "尚未查询" and result["stopped"]
    assert result["writes"] == 4 and result["writeOwners"] == ["A", "A", "A", "A"]
    assert len(result["readOwners"]) == result["reads"] and set(result["readOwners"]) == {"A", "B"}


def test_device_context_metadata_and_revoke_are_no_store_nonreplaying_same_origin_requests():
    node = shutil.which("node")
    if not node:
        pytest.skip("需要 Node")
    api = (STATIC / "api.js").read_text(encoding="utf-8")
    start, end = api.index("  async function request("), api.index("  /* 断线不重跑整轮")
    driver = r"""
      const assert=require("node:assert/strict"),calls=[];
      const authHeaders=()=>({}),csrfHeaders=()=>({});
      const NetMinder={note(){},ok(){}};
      const parseError=async r=>Object.assign(Error("failed"),{status:r.status});
      const sessionTick=()=>{},noteSessionExpiry=()=>{};
      const reauthOnce=async()=>{throw Error("must not reauthenticate");};
      const askAdminReauth=async()=>{throw Error("must not reauthenticate");};
      const outcomes=[[401,null],[428,null],[409,null],[200,null],[200,"private"],[200,"no-store"],
        [401,null],[428,null],[409,null],[200,null],[200,"private"],[200,"no-store"]];
      const fetch=async(path,opts)=>{
        calls.push([path,opts]); const [status,cacheControl]=outcomes.shift();
        return {status,ok:status===200,headers:{get:k=>k.toLowerCase()==="cache-control"?cacheControl:null},json:async()=>({})};
      };
    """ + api[start:end] + r"""
    (async()=>{
      const path="/v1/device/context";
      for (const method of ["GET","DELETE"]) {
        await assert.rejects(request(path,{method}),e=>e.status===409);
        await assert.rejects(request(path,{method,expectedOwner:" "}),e=>e.status===409);
        await assert.rejects(request(path,{method,expectedOwner:"A"}),e=>e.status===401);
        await assert.rejects(request(path,{method,expectedOwner:"A"}),e=>e.status===428);
        await assert.rejects(request(path,{method,expectedOwner:"A"}),e=>e.status===409);
        await assert.rejects(request(path,{method,expectedOwner:"A"}),e=>e.status===502);
        await assert.rejects(request(path,{method,expectedOwner:"A"}),e=>e.status===502);
        await request(path,{method,expectedOwner:"A"});
      }
      assert.equal(calls.length,12);
      for(const [p,o] of calls) {
        assert.equal(p,path); assert.equal(o.redirect,"error");
        assert.equal(o.cache,"no-store"); assert.equal(o.credentials,"same-origin");
        assert.equal(o.body,undefined);
        assert.equal(o.headers["X-Fenver-Expected-Owner"],"A");
      }
    })().catch(e=>{console.error(e);process.exitCode=1});
    """
    result = subprocess.run([node, "-e", driver], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
