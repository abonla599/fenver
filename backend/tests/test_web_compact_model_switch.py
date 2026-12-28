"""Quick selection UX, preserving advanced model controls and authority.

Browser case serves the real app static files from intercepted, synthetic
requests. No account, provider, production server, or model is contacted.
"""
from pathlib import Path
from urllib.parse import unquote, urlparse
import json
import mimetypes
import os
import re

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
JS = (STATIC / "app.js").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")


def test_model_chip_mobile_hover_stays_transparent():
    # Touch browsers may keep :hover after a tap; the resting trigger must not
    # keep a tinted pill until the next action. Only an open layer is tinted.
    hover = CSS[CSS.index("  .app .model-chip:hover"):].split("}", 1)[0]
    assert "background: transparent" in hover


def test_model_switch_is_near_header_and_not_duplicate_management():
    header = HTML[HTML.index('<header class="topbar">'):HTML.index('</header>')]
    assert 'id="modelMenu"' in header
    assert 'aria-controls="modelMenu"' in header
    assert 'aria-expanded="false"' in header
    assert 'id="modelManageBtn"' not in HTML
    assert '$("modelManageBtn")' not in JS
    assert 'main.onclick = () => { if (sameProviderView(view)) switchModel(p.id); }' in JS


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_model_switch_real_browser(tmp_path, engine):
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    def unavailable(reason):
        if required:
            pytest.fail(f"Required {engine} browser unavailable: {reason}")
        pytest.skip(f"{engine} browser unavailable: {reason}")
    try:
        import playwright.sync_api as pw
    except ImportError:
        unavailable("Playwright missing")
    origin = "https://fenver-model-fixture.invalid"
    sid = "fef452d3-4b91-4431-ae6b-deaa89c7878d"
    session = {"session_id": sid, "title": "新对话", "model": "p1", "created_at": "2026-12-28T00:00:00Z", "messages": []}
    models = [
        {"id":"p1", "name":"deepseek-flash", "model":"upstream-a", "shared":True, "usable":True,
         "supports_vision":False, "supports_thinking":False, "thinking_status":"unsupported", "thinking_levels":[], "max_context_k":1000, "priced":False, "can_edit":False},
        {"id":"p2", "name":"qwen3.8-flash (MaaS)", "model":"upstream-b", "shared":False, "usable":True,
         "supports_vision":True, "supports_thinking":True, "thinking_status":"verified", "thinking_levels":["均衡","深入"], "thinking_default":"均衡", "max_context_k":64, "priced":False, "can_edit":True},
        {"id":"p3", "name":"停用模型", "shared":False, "usable":False, "reason":"缺少配置", "can_edit":True},
    ]
    extras = [{**models[0], "id":f"extra{i}", "name":f"候选模型{i}"} for i in range(16)]
    with pw.sync_playwright() as p:
        bt = getattr(p, engine)
        executable = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE") or bt.executable_path)
        if not executable.is_file():
            unavailable("browser executable missing")
        browser = bt.launch(executable_path=str(executable), headless=True)
        try:
            for width, height, long_list in ((320,568,False),(719,889,False),(1440,900,False),
                                             (320,568,True),(1440,900,True)):
                context = browser.new_context(viewport={"width":width,"height":height}, service_workers="block", reduced_motion="reduce", **({"is_mobile":True,"has_touch":True} if width < 860 else {}))
                saved_sessions, writes, unexpected, reads = [], [], [], []
                def route_handler(route):
                    req = route.request
                    target = urlparse(req.url)
                    path = unquote(target.path)
                    if req.url.startswith(f"blob:{origin}/"):
                        route.continue_(); return
                    if f"{target.scheme}://{target.netloc}" != origin:
                        unexpected.append(req.url); route.abort(); return
                    if path.startswith("/app/"):
                        name=path[len("/app/"):] or "index.html"
                        asset=(STATIC/name).resolve()
                        if not asset.is_file() or not asset.is_relative_to(STATIC.resolve()):
                            route.fulfill(status=404, body=""); return
                        if name=="index.html":
                            route.fulfill(content_type="text/html; charset=utf-8",body=asset.read_text(encoding="utf-8").replace("__ASSET_TOKEN__","fixture")); return
                        if name=="sw.js":
                            route.fulfill(content_type="application/javascript",body='const V="fixture";'); return
                        route.fulfill(content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",body=asset.read_bytes()); return
                    if req.method not in ("GET","HEAD"):
                        writes.append((req.method,path,req.post_data_json))
                    else:
                        reads.append(path)
                    status=200
                    if path=="/v1/auth/me":
                        data={"username":"合成验收", "user_id":"fixture-owner","role":"user"}
                    elif path=="/v1/auth/avatar":
                        route.fulfill(headers={"X-Fenver-Avatar-Owner":"fixture-owner"},json={"preset_id":"moon","editable":True,"custom":False,"revision":"r-"+"a"*32}); return
                    elif path=="/v1/models":
                        data={"models":models + extras if long_list else models,"default":"p1","presets":{}}
                    elif path=="/v1/me/providers" and req.method=="GET":
                        data={"shared":[],"mine":[{**models[1],"label":models[1]["name"],"base_url":"https://model.invalid/v1","has_key":True,"api_key_masked":"*","is_default":False,"thinking_profile":"none"}],"presets":{}}
                    elif path=="/v1/me/providers/default" and req.method=="POST":
                        data={"ok":True}
                    elif path=="/v1/sessions" and req.method=="POST":
                        saved_sessions[:]=[session];data=session
                    elif path=="/v1/sessions":
                        data={"sessions":saved_sessions}
                    elif path==f"/v1/sessions/{sid}":
                        data=session
                    else:
                        status=404; data={"detail":"fixture endpoint blocked"}
                    route.fulfill(status=status,content_type="application/json",body=json.dumps(data,ensure_ascii=False))
                context.route("**/*",route_handler)
                page=context.new_page()
                page.goto(origin+"/app/",wait_until="domcontentloaded")
                chip=page.locator("#modelChip")
                menu=page.locator("#modelMenu")
                pw.expect(page.locator("#modelChipName")).to_have_text("deepseek-flash")
                page.locator("#sessionGroups .sb-item.active").wait_for(state="attached")
                baseline=list(writes)
                initial_reads=reads.count("/v1/me/providers")
                chip.focus(); page.keyboard.press("Enter")
                pw.expect(menu).to_be_visible()
                pw.expect(chip).to_have_attribute("aria-expanded","true")
                pw.expect(page.locator(".mm-row-main.current")).to_be_focused()
                menu_rect=menu.bounding_box(); chip_rect=chip.bounding_box()
                assert menu_rect["x"] >= 0 and menu_rect["x"]+menu_rect["width"] <= width+1
                assert chip_rect["y"]+chip_rect["height"] <= menu_rect["y"]+1
                if not long_list:
                    assert menu_rect["height"] <= height*.8, menu_rect
                assert menu_rect["y"] + menu_rect["height"] <= height, menu_rect
                assert page.evaluate("document.documentElement.scrollWidth") <= width+1
                pw.expect(page.locator("#modelDetail")).to_be_hidden()
                assert page.get_by_text("模型管理",exact=True).count()==0
                assert "模型上限" not in menu.inner_text() and "本会话预算" not in menu.inner_text() and "未定价" not in menu.inner_text()
                assert reads.count("/v1/me/providers")==initial_reads, "quick list fetched full provider record"
                unavailable_row=menu.get_by_role("button",name=re.compile("停用模型"))
                pw.expect(unavailable_row).to_be_disabled()
                page.screenshot(path=str(tmp_path/f"fenver-model-compact-{engine}-{width}-{len(models) + (len(extras) if long_list else 0)}.png"))
                if width == 1440:
                    rows = menu.locator(".mm-row-main:enabled")
                    for key, index in (("ArrowDown", 1), ("ArrowUp", 0), ("ArrowUp", 0),
                                       ("End", -1), ("ArrowDown", -1), ("Home", 0)):
                        page.keyboard.press(key)
                        pw.expect(rows.nth(index)).to_be_focused()
                    if long_list:
                        page.evaluate("state.providers.reverse(); renderModelChip()")
                        pw.expect(menu.locator(".mm-row-main.current")).to_be_focused()
                        page.keyboard.press("ArrowUp")
                        pw.expect(rows.nth(-2)).to_be_focused()
                        page.evaluate("state.providers.reverse(); renderModelChip()")
                        pw.expect(rows.nth(1)).to_be_focused()
                        page.keyboard.press("Home")
                    page.keyboard.press("Tab")
                    page.keyboard.press("ArrowDown")
                    pw.expect(menu.locator(".mm-more").first).to_be_focused()
                    page.keyboard.press("Shift+Tab")
                    page.keyboard.press("ArrowDown")
                    pw.expect(rows.nth(1)).to_have_attribute("aria-pressed", "false")
                    page.keyboard.press("Escape")
                    pw.expect(menu).to_be_hidden()
                    pw.expect(chip).to_be_focused()
                    assert writes == baseline
                    page.keyboard.press("Enter")
                    pw.expect(rows.first).to_be_focused()
                # Shared user's advanced controls are discoverable, but ability edit isn't.
                menu.get_by_role("button",name="高级选项：deepseek-flash").click()
                pw.expect(page.locator("#modelDetail")).to_be_visible()
                assert page.locator("#modelList").is_hidden()
                assert page.locator("#modelDetail").get_by_text("模型上限", exact=False).count() >= 1
                assert page.locator("#modelDetail").get_by_text("编辑模型能力", exact=True).count()==0
                pw.expect(page.locator("#modelDetail .mm-switch")).to_be_disabled()
                if width == 1440:
                    slider = page.locator("#modelDetail .mm-range")
                    slider.press("Home")
                    slider.press("ArrowUp")
                    pw.expect(slider).to_have_value("2")
                page.get_by_role("button",name="返回模型选择").click()
                pw.expect(page.locator("#modelDetail")).to_be_hidden()
                pw.expect(menu.get_by_role("button",name="高级选项：deepseek-flash")).to_be_focused()
                # The other row is one action, never hover-to-inspect + second click.
                choose=menu.locator(".mm-row-main").filter(has_text="qwen3.8-flash")
                if width == 1440:
                    page.keyboard.press("Tab")
                    pw.expect(choose).to_be_focused()
                    page.keyboard.press("Space" if long_list else "Enter")
                else:
                    choose.focus(); page.keyboard.press("Enter")
                pw.expect(menu).to_be_hidden()
                pw.expect(page.locator("#modelChipName")).to_have_text("qwen3.8-flash (MaaS)")
                pw.expect(chip).to_have_attribute("aria-expanded","false")
                pw.expect(chip).to_be_focused()
                if width < 860:
                    chip.hover()
                    pw.expect(chip).to_have_css("background-color", "rgba(0, 0, 0, 0)")
                assert writes[len(baseline):]==[("POST","/v1/me/providers/default",{"provider_id":"p2"})]
                chip.click()
                menu.get_by_role("button",name="高级选项：qwen3.8-flash (MaaS)").click()
                pw.expect(page.locator("#modelDetail")).to_be_visible()
                pw.expect(page.locator("#modelDetail .mm-switch")).to_be_enabled()
                assert reads.count("/v1/me/providers")==initial_reads
                page.locator("#modelDetail").get_by_role("button",name="编辑模型能力").click()
                pw.expect(page.locator("#modelDetail").get_by_role("button",name="保存能力")).to_be_enabled()
                assert reads.count("/v1/me/providers")==max(initial_reads,1)
                page.screenshot(path=str(tmp_path/f"fenver-model-advanced-{engine}-{width}-{len(models) + (len(extras) if long_list else 0)}.png"))
                page.keyboard.press("Escape")
                pw.expect(menu).to_be_hidden()
                chip.click()
                pw.expect(page.locator("#modelDetail")).to_be_hidden()
                pw.expect(page.locator("#modelList")).to_be_visible()
                if long_list:
                    last = menu.get_by_role("button", name="高级选项：候选模型15")
                    pw.expect(last).to_have_text("高级")
                    last.scroll_into_view_if_needed()
                    if width < 860:
                        last.tap()
                    else:
                        last.click()
                    back = menu.get_by_role("button", name="返回模型选择")
                    pw.expect(back).to_be_in_viewport(ratio=0.99)
                    page.keyboard.press("Enter")
                    pw.expect(last).to_be_focused()
                    pw.expect(last).to_be_in_viewport(ratio=0.99)
                    page.keyboard.press("Escape")
                    pw.expect(menu).to_be_hidden()
                    chip.click()
                    pw.expect(menu.locator(".mm-row-main.current")).to_be_in_viewport(ratio=0.99)
                assert not unexpected, unexpected
                assert writes[len(baseline):]==[("POST","/v1/me/providers/default",{"provider_id":"p2"})]
                context.close()
        finally:
            browser.close()


def test_model_switch_js_replay(tmp_path):
    """Real JS model functions, with only DOM and API endpoints simulated."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    def between(a,b):
        return JS[JS.index(a):JS.index(b,JS.index(a))]
    product = "\n".join([
        between("function fvEl(", "/* 三态文案"),
        between("function thinkingStatusLabel(", "function thinkingStateReason("),
        (STATIC / "layers.js").read_text(encoding="utf-8"),
        between("function showModelDetail(", "/* 能力编辑区"),
        between("function renderModelChip(", "function serverDefaultProvider("),
    ])
    harness = r'''
const assert=require('assert/strict');
const document={};
class N {
  constructor(tag,cls='',text=''){this.tag=tag;this.children=[];this.parent=null;this.dataset={};this.attrs={};this.disabled=false;this.textContent=text;const c=new Set(cls.split(/\s+/).filter(Boolean));this.classList={add(x){c.add(x)},remove(x){c.delete(x)},contains(x){return c.has(x)}}}
  set className(v){for(const x of v.split(/\s+/))this.classList.add(x)}
  get firstChild(){return this.children[0]||null}
  appendChild(x){this.children.push(x);x.parent=this;return x}
  append(...xs){xs.forEach(x=>this.appendChild(x))}
  removeChild(x){if(x.contains(document.activeElement)) document.activeElement=document.body;this.children.splice(this.children.indexOf(x),1);x.parent=null;return x}
  setAttribute(k,v){this.attrs[k]=String(v)}
  getAttribute(k){return this.attrs[k]||null}
  contains(x){return x===this||this.children.some(y=>y.contains(x))}
  focus(){document.activeElement=this}
  matches(q){if(q==='button')return this.tag==='button';if(q==='[aria-label]')return this.getAttribute('aria-label')!==null;const notDisabled=q.includes(':not(:disabled)');q=q.replace(':not(:disabled)','');return (!notDisabled||!this.disabled)&& q.split('.').filter(Boolean).every(c=>this.classList.contains(c))}
  querySelectorAll(q){const qs=q.split(',').map(x=>x.trim());const a=[];function walk(n){for(const ch of n.children){if(qs.some(x=>ch.matches(x)))a.push(ch);walk(ch)}}walk(this);return a}
  querySelector(q){return this.querySelectorAll(q)[0]||null}
}
document.body=new N('body');document.activeElement=document.body;document.createElement=t=>new N(t);
const nodes={modelChip:new N('button','hidden'),modelChipName:new N('span'),modelMenu:new N('div','hidden'),modelList:new N('div'),modelDetail:new N('div')};
nodes.modelMenu.append(nodes.modelList,nodes.modelDetail);nodes.modelChip.append(nodes.modelChipName);
const $=id=>nodes[id];
const pref={provider:'p1'}; const writes=[],reads=[];
const state={providers:[{id:'p1',name:'Deepseek',usable:true,shared:true,thinking_status:'unsupported',supports_vision:false,max_context_k:1000,can_edit:false},{id:'p2',name:'Qwen',usable:true,shared:false,thinking_status:'verified',supports_vision:true,max_context_k:64,can_edit:true,thinking_levels:['均衡']},{id:'p3',name:'Disabled',usable:false,can_edit:true}],modelCardOpen:false,modelPinned:'',modelDetailId:'',modelManage:false,modelDetailError:'',modelSaved:null};
const API={setMyDefaultProvider:id=>{writes.push(id);return Promise.resolve()}};
const Layers={topId:null,hide:null,top(){return this.topId},open(id,hide){this.topId=id;this.hide=hide},close(id){if(this.topId===id){this.topId=null;this.hide()}}};
const currentProvider=()=>state.providers.find(p=>p.id===pref.provider&&p.usable);
const budgetProviderId=()=>pref.provider;
let epoch=1;const providerViewScope=()=>({owner:'u',epoch}),sameProviderView=scope=>scope.epoch===epoch;
const renderContextRing=()=>{},setStatus=()=>{},renderModelSelect=()=>renderModelChip();
const thinkingControlState=item=>({status:item.thinking_status,label:item.thinking_status,enabled:item.thinking_status==='verified',reason:'disabled'});
const thinkingChoice=()=>({enabled:false,level:'均衡'}),contextBudgetK=()=>8,setContextBudget=()=>{},syncCtxRow=()=>{},budgetClampNoteK=()=>'';
const thinkingLevelForSend=()=>'',thinkingInactiveNote=()=>'',thinkingStaleLevelNote=()=>'';
let pendingRecords=[];
const ensureProviderRecord=id=>{reads.push(id);return new Promise(resolve=>pendingRecords.push(resolve))};
const modelManageSection=(item,rec)=>{const n=fvEl('div','mm-manage','advanced-editor '+item.id);n.setAttribute('data-record',rec?'real':'missing');return n};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const row=(id,action)=>nodes.modelList.querySelectorAll('button').find(n=>n.dataset.modelId===id&&n.dataset.modelAction===action);
function allText(n){return n.textContent+' '+n.children.map(allText).join(' ')}
'''
    replay = r'''
(async()=>{
  renderModelChip(); assert.equal(nodes.modelChipName.textContent,'Deepseek');
  assert.equal(nodes.modelDetail.children.length,0,'closed quick menu must not render advanced');
  setModelMenu(true); assert.equal(document.activeElement,row('p1','select'));
  assert.equal(nodes.modelChip.getAttribute('aria-expanded'),'true');
  assert.equal(row('p1','select').getAttribute('aria-pressed'),'true');
  assert.equal(row('p3','select').disabled,true); assert.equal(row('p3','advanced'),undefined);
  assert(!allText(nodes.modelList).includes('模型上限'));assert(!allText(nodes.modelList).includes('未定价'));
  row('p1','advanced').onclick(); await tick();
  assert.equal(state.modelCardOpen,true); assert.equal(nodes.modelMenu.classList.contains('card-open'),true);
  assert.equal(nodes.modelDetail.querySelector('.mm-switch').disabled,true);
  assert.equal(nodes.modelDetail.querySelectorAll('button').some(n=>n.textContent==='编辑模型能力'),false);
  assert.equal(reads.length,0); assert.equal(writes.length,0);
  const back=nodes.modelDetail.querySelector('.mm-back');
  // Native click propagation keeps the original composed path even when
  // its target removes itself in the target handler (advanced -> list).
  const backEvent={target:back,composedPath:()=>[back,nodes.modelDetail,nodes.modelMenu,document]};
  back.onclick();
  assert.equal(nodes.modelMenu.contains(back),false);
  closeModelMenuOnOutsideClick(backEvent);
  assert.equal(nodes.modelMenu.classList.contains('hidden'),false,'detached back button is still an internal click');
  assert.equal(document.activeElement,row('p1','advanced')); assert.equal(state.modelCardOpen,false);
  row('p2','select').focus();row('p2','select').onclick();
  assert.deepEqual(writes,['p2']);assert.equal(pref.provider,'p2');assert.equal(nodes.modelChipName.textContent,'Qwen');
  assert.equal(nodes.modelMenu.classList.contains('hidden'),true);assert.equal(document.activeElement,nodes.modelChip);
  assert.equal(nodes.modelChip.getAttribute('aria-expanded'),'false');
  setModelMenu(true);row('p2','select').onclick();assert.deepEqual(writes,['p2']); // already current
  setModelMenu(true);row('p2','advanced').onclick();await tick();
  assert.equal(reads.length,0);assert.equal(nodes.modelDetail.querySelector('.mm-switch').disabled,false);
  const edit=nodes.modelDetail.querySelectorAll('button').find(n=>n.textContent==='编辑模型能力');assert(edit);
  edit.onclick();assert.deepEqual(reads,['p2']);
  // Closing while the record is in flight must not paint into hidden/reopened panels.
  Layers.close('modelMenu');pendingRecords.shift()({id:'p2'});await tick();
  assert.equal(nodes.modelDetail.children.length,0);assert.equal(state.modelCardOpen,false);
  setModelMenu(true);assert.equal(nodes.modelDetail.children.length,0);assert.equal(nodes.modelMenu.classList.contains('card-open'),false);
  row('p2','advanced').onclick();assert.deepEqual(reads,['p2','p2']);pendingRecords.shift()({id:'p2'});await tick();
  assert.equal(nodes.modelDetail.querySelector('.mm-manage').getAttribute('data-record'),'real');
  closeModelDetail(); assert.equal(state.modelManage,false);assert.equal(nodes.modelDetail.children.length,0);
  assert.deepEqual(writes,['p2']);
  const outside={target:document.body,composedPath:()=>[document.body,document]};
  closeModelMenuOnOutsideClick(outside);
  assert.equal(nodes.modelMenu.classList.contains('hidden'),true,'outside click still closes');
  setModelMenu(true);
  const stale=row('p1','select');epoch++;renderModelChip();stale.onclick();
  assert.deepEqual(writes,['p2'],'stale prior identity row must not change default');
  const historyOps=[],closed=[];const history={replaceState(s){historyOps.push(['replace',s.layers])},pushState(s){historyOps.push(['push',s.layers])},go(){throw Error('no history rewind expected for a yielding layer')}};
  const stack=makeLayerStack(history);stack.open('modelMenu',()=>closed.push('model'));stack.open('settings',()=>closed.push('settings'));
  assert.equal(stack.depth(),1);assert.equal(stack.top(),'settings');assert.deepEqual(closed,['model']);assert.equal(historyOps.at(-1)[0],'replace');
})().catch(e=>{console.error(e);process.exit(1)});
'''
    program=tmp_path/"model-switch.cjs"
    program.write_text(harness+"\n"+product+"\n"+replay,encoding="utf-8")
    p=subprocess.run([node,str(program)],capture_output=True,text=True,timeout=20)
    assert p.returncode==0,p.stderr
