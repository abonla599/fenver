"""Fenver mobile visual contracts and optional offline browser acceptance.

The source contracts always run. With Playwright and its Chromium/WebKit executables
installed, the browser matrix runs real index.html/style.css/app.js with only
synthetic, intercepted account and model/session responses. No live account,
API key, external network, provider call, upload or paid chat is permitted.

Chromium/WebKit mobile emulation and forced visual-viewport heights are evidence
of layout behavior, not physical iOS/Safari or system keyboard verification.
Set FENVER_REQUIRE_WEB_BROWSER=1 in browser-validation CI: missing dependencies
or executables then fail, rather than skip, both engine cases.
"""
from html.parser import HTMLParser
from pathlib import Path
import json
import mimetypes
import os
import re
import shutil
import subprocess
from urllib.parse import unquote, urlparse

import pytest


STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
JS = (STATIC / "app.js").read_text(encoding="utf-8")
CSS = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}

    def handle_starttag(self, tag, attrs):
        item = dict(attrs)
        if "id" in item:
            self.ids.setdefault(item["id"], []).append((tag, item))


def one_element(elements, name):
    matches = elements.ids.get(name, [])
    assert len(matches) == 1, f"missing or duplicate control: {name}"
    return matches[0]


def test_real_controls_and_browser_attachment_paths_preserved():
    elements = Elements()
    elements.feed(HTML)
    controls = {
        "openSidebar": ("button", "打开侧栏"),
        "input": ("textarea", "消息"),
        "modelChip": ("button", "切换模型"),
        "topAvatarBtn": ("button", "打开账户"),
        "voiceComposeBtn": ("button", "按住说话，松手发送"),
        "attachBtn": ("button", "添加附件"),
        "stopBtn": ("button", "停止生成"),
        "sendBtn": ("button", "发送"),
    }
    for control, (tag, name) in controls.items():
        actual, attrs = one_element(elements, control)
        assert actual == tag and attrs.get("aria-label") == name
    for name in ("topTitle", "modelChipName", "whoRow", "userAvatar", "userName", "topAvatar",
                 "chatForm", "statusHint", "suggestions", "messages", "settings",
                 "pickCamera", "pickImage", "pickFile", "authUser", "authPass", "authGo"):
        one_element(elements, name)
    for name in ("imageInput", "fileInput"):
        tag, attrs = one_element(elements, name)
        assert tag == "input" and attrs.get("type") == "file"
        assert "multiple" in attrs and attrs.get("accept")
    assert one_element(elements, "sendBtn")[1]["type"] == "submit"
    assert one_element(elements, "attachBtn")[1]["type"] == "button"
    assert one_element(elements, "statusHint")[1]["role"] == "status"
    stop = re.search(r'<symbol id="fv-stop".*?</symbol>', HTML, re.S)
    assert stop and '<rect x="6" y="6" width="12" height="12" rx="1.8"/>' in stop.group()


def test_body_and_visual_viewport_shrink_the_app_not_just_its_backdrop():
    app = re.search(r"(?<![\w.-])\.app\s*\{([^}]+)\}", CSS)
    assert app and "height: 100%" in app.group(1)
    assert "height: var(--fv-visual-viewport-height, 100%)" in app.group(1)
    assert "min-height: 0" in app.group(1)
    dvh = re.search(r"@supports\s*\(height: 100dvh\)\s*\{\s*([^{}]+)\{", CSS)
    assert dvh and ".app" not in dvh.group(1)
    message = re.search(r"\.app \.messages\s*\{([^}]+)\}", CSS)
    composer = re.search(r"\.app \.composer\s*\{([^}]+)\}", CSS)
    assert message and "min-height: 0" in message.group(1) and "flex: 1 1 0" in message.group(1)
    assert composer and "flex: 0 0 auto" in composer.group(1)
    assert "background: transparent" in composer.group(1)


def test_home_pills_and_idle_composer_do_not_hide_nonempty_status_or_stop():
    home = re.search(r"\.app \.empty-state\s*\{([^}]+)\}", CSS)
    assert home and "text-align: center" in home.group(1) and "border: 0" in home.group(1)
    assert ".app .empty-state img { display: none; }" in CSS
    assert re.search(r"\.app \.suggestions button\s*\{[^}]*min-height: 44px", CSS)
    assert re.search(r"\.app \.suggestions button\s*\{[^}]*border-radius: var\(--fv-radius-pill\)", CSS)
    assert re.search(r"\.app \.input-card\s*\{[^}]*display: grid", CSS)
    compact = ".app .input-card:has(#input:placeholder-shown:not(:focus)):has(#statusHint:empty):not(:has(#stopBtn:not(.hidden)))"
    assert compact + " .input-foot" in CSS and compact + " #statusHint" in CSS
    status = re.search(re.escape(compact + " #statusHint") + r"\s*\{([^}]+)\}", CSS)
    assert status and "position: absolute" in status.group(1) and "display: none" not in status.group(1)
    assert re.search(re.escape(compact) + r"\s*\{[^}]*grid-template-columns: 44px minmax\(0, 1fr\) 44px", CSS)
    assert "@supports selector(.main:has(.empty-state))" in CSS
    # No hidden queue/body/suggestion workaround in the new presentation.
    assert not re.search(r"\.app \.queue-strip\s*\{[^}]*display\s*:\s*none", CSS)


def test_safe_areas_dialog_scroll_and_iphone_editor_font():
    for edge in ("top", "right", "bottom", "left"):
        assert f"--safe-{edge}: env(safe-area-inset-{edge}, 0px)" in CSS
    assert 'viewport-fit=cover' in HTML
    assert re.search(r"#authModal\s*\{[^}]*height: var\(--fv-visual-viewport-height, 100%\)", CSS)
    assert re.search(r"#authModal\s*\{[^}]*overflow: auto", CSS)
    assert re.search(r"#authModal \.auth-inner\s*\{[^}]*margin-block: auto", CSS)
    assert re.search(r"\.app \.sidebar\s*\{[^}]*overflow-y: auto", CSS)
    assert ".app .sidebar .sb-list { min-height: 44px; }" in CSS
    assert re.search(r"\.app #input\s*\{[^}]*font-size: 16px", CSS)
    assert re.search(r"#authModal input[^{}]*\{ font-size: 16px; \}", CSS)
    assert re.search(r"\.app \.btn-send, \.app \.icon-btn\.plus-btn, \.app #stopBtn\s*\{[^}]*min-width: 44px; min-height: 44px", CSS)
    assert "color-scheme: dark" in CSS  # OS preferences never invent a second product theme.


def test_pwa_manifest_splash_and_browser_theme_use_the_same_fenver_color():
    manifest = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
    meta = re.search(r'<meta name="theme-color" content="(#[0-9a-fA-F]+)">', HTML)
    css_bg = re.search(r"--fv-bg:\s*(#[0-9a-fA-F]+);", CSS)
    assert meta and css_bg
    assert manifest["theme_color"] == manifest["background_color"] == meta.group(1) == css_bg.group(1)
    assert manifest["display"] == "standalone" and manifest["start_url"] == "./"
    assert 'rel="apple-touch-icon" href="icon.png"' in HTML
    assert '<meta name="apple-mobile-web-app-capable" content="yes">' in HTML


def test_suggestion_selection_updates_via_the_real_input_event_no_auto_send():
    # Programmatic value assignment is silent in browser DOM. The normal
    # input listener owns send eligibility and, in scoped Web builds, drafts.
    # Exercise the exact source in both focused browser and integrated builds.
    handler = JS.split("function renderSuggestions(show) {", 1)[1].split("/* ----------", 1)[0]
    assert 'el.value = text;' in handler
    assert 'el.dispatchEvent(new Event("input", { bubbles: true }));' in handler
    assert handler.index('el.value = text;') < handler.index('el.dispatchEvent(')
    assert handler.index('el.dispatchEvent(') < handler.index('el.focus();')
    assert handler.index('el.focus();') < handler.index('el.setSelectionRange(text.length, text.length);')
    assert not re.search(r"\b(?:send|requestSubmit|submit)\s*\(", handler)
    assert 'input.addEventListener("input"' in JS


def test_profile_only_and_full_settings_share_the_real_dialog_without_navigation_writes():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node not installed")
    implementation = JS[JS.index("function openSettings("):JS.index("function closeSettings(")]
    fixture = r"""
const assert = require("node:assert/strict");
const classes = new Set(["hidden"]);
const settings = {
  classList: {toggle(k,enabled){enabled?classes.add(k):classes.delete(k)},
              remove(k){classes.delete(k)},add(k){classes.add(k)}},
  setAttribute(k,v){this[k]=v}
};
const title={textContent:"设置"};
const $=id=>({settings,setListTitle:title}[id]||null);
const schedulePage={canLeave:()=>true};
let pop,opens=0,shows=0;
const Layers={open(name,fn){assert.equal(name,"settings");pop=fn;opens++}};
const showSetList=()=>{shows++};
const deviceContextPage=undefined;
let suggestionSyncs=0, suggestionRefreshes=0;
// Suggestion policy itself runs through its separate actual-source tests.
const syncSuggestionPreference=()=>{suggestionSyncs++};
const refreshSuggestions=()=>{suggestionRefreshes++};
"""
    driver = r"""
openSettings(undefined,true);
assert(classes.has("profile-only")&&!classes.has("hidden"));
assert.equal(title.textContent,"账号资料");
assert.equal(settings["aria-label"],"账号资料");
pop();assert(classes.has("hidden"));
openSettings();
assert(!classes.has("profile-only")&&!classes.has("hidden"));
assert.equal(title.textContent,"设置");
assert.equal(settings["aria-label"],"设置");
assert.equal(opens,2);assert.equal(shows,2);
assert.equal(suggestionSyncs,2);assert.equal(suggestionRefreshes,1);
"""
    result = subprocess.run([node, "-e", fixture + implementation + driver],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert '#settings.profile-only #setList .set-scroll > :not([data-profile-section]) { display: none; }' in CSS
    assert HTML.count("data-profile-section") == 4


def test_avatar_editor_ready_from_verified_descriptor_without_waiting_for_photo():
    """Actual profile-avatar script; fake DOM, deferred fake PNG/PUT only.

    No browser or backend is needed for this deterministic negative control.
    The existing real-browser matrix retains its independent owner-switch
    coverage and exercises the same delayed-image scenario.
    """
    node = shutil.which("node")
    if not node:
        pytest.skip("Node not installed")
    fixture = r"""
const assert = require("node:assert/strict");
const deferred=()=>{let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve}};
const tick=()=>new Promise(done=>setImmediate(done));
function element() {
  const classes=new Set(["hidden"]);
  return {children:[],attrs:{},_text:"·",dataset:{},disabled:false,
    get textContent(){return this._text},set textContent(v){this._text=v;this.children=[]},
    classList:{add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k)},
    setAttribute(k,v){this.attrs[k]=v;},append(node){this.children.push(node)},
    replaceChildren(...nodes){this.children=nodes;this._text="";},
    querySelector(){return this.children.find(x=>x.attrs["aria-pressed"]==="true")},
    get firstChild(){return this.children[0]},focus(){},contains(){return false},
    cloneNode(){return {...this,dataset:{...this.dataset}}}};
}
const ids=Object.fromEntries(["setAvatar","userAvatar","topAvatar","topAvatarBtn","avatarPicker",
 "avatarSave","avatarCancel","avatarNote","avatarOptions"].map(k=>[k,element()]));
globalThis.document={getElementById:k=>ids[k],querySelector:()=>({namespaceURI:"svg"}),
 createElement:element,createElementNS:element,activeElement:null};
globalThis.location={origin:"https://avatar-fixture.invalid"};
globalThis.state={me:{user_id:"fixture",username:"fixture"},composerAuthGeneration:1};
globalThis.pref={userId:"fixture"};
let created=[],revoked=[],calls=[],scenario,decode;
globalThis.URL={createObjectURL(){const url="blob:fixture-"+(created.length+1);created.push(url);return url},
 revokeObjectURL(url){revoked.push(url)}};
globalThis.Image=function(){Object.assign(this,element());this.decode=()=>decode?decode.promise:Promise.resolve()};
const revision="r-"+"a".repeat(32),nextRevision="r-"+"b".repeat(32);
function response(profile,status=200,blob={type:"image/png",size:123},
    {owner="fixture",rev=revision}={}){
  return {status,ok:status===200,headers:{get:k=>k==="X-Fenver-Avatar-Owner"?owner:rev},
    async json(){return profile;},async blob(){return blob;}};
}
globalThis.fetch=async (path,opts)=>{
  calls.push([path,opts.method]);
  assert.equal(opts.headers["X-Fenver-Expected-Owner"],"fixture");
  assert.equal(opts.credentials,"same-origin");
  if(opts.method==="PUT"){
    assert.equal(opts.headers["X-CSRF"],"1");assert.deepEqual(JSON.parse(opts.body),{preset_id:"rabbit"});
    if(scenario.put)await scenario.put.promise;
    return response({preset_id:"rabbit",custom:false,editable:true,revision:nextRevision});
  }
  if(path.endsWith("/image?revision="+revision)){
    if(scenario.image)await scenario.image.promise;
    return response(null,scenario.imageStatus||200,undefined,{rev:scenario.imageRevision||revision});
  }
  assert.equal(path,"/v1/auth/avatar");
  return response({preset_id:"moon",custom:true,editable:scenario.editable!==false,
    revision:scenario.profileRevision||revision},200,undefined,{owner:scenario.ownerHeader||"fixture"});
};
"""
    implementation = (STATIC / "profile-avatar.js").read_text(encoding="utf-8")
    driver = r"""
function displayedPreset(){
  return ["setAvatar","userAvatar","topAvatar"].map(k=>ids[k].children[0]?.dataset?.preset);
}
function start(options={}){
  profileAvatar.reset();calls=[];decode=null;scenario=options;
  return profileAvatar.load("fixture",1);
}
function selectRabbit(){
  ids.setAvatar.onclick();
  assert(!ids.avatarPicker.classList.contains("hidden"));
  ids.avatarOptions.children.find(x=>x.value==="rabbit").onclick();
  assert(!ids.avatarSave.disabled);
  return ids.avatarSave.onclick();
}
(async ()=>{
  // Claim only metadata-backed availability; no photo or preset is faked.
  const image=deferred(),put=deferred();
  let loading=start({image,put,imageStatus:409});await tick();
  assert.equal(ids.setAvatar.disabled,false,"image GET must not block the existing editor");
  assert.deepEqual(displayedPreset(),[undefined,undefined,undefined]);
  assert.equal(calls.length,2); // Same metadata/image request count and no write.
  const saving=selectRabbit();await tick();
  assert.equal(calls.length,3);
  // A 409 from the now-obsolete photo must not clear the current editor
  // while its one explicit preset write is in flight.
  image.resolve();await loading;
  assert(!ids.avatarPicker.classList.contains("hidden"));
  put.resolve();await saving;
  assert.deepEqual(displayedPreset(),["rabbit","rabbit","rabbit"]);
  assert.equal(calls.filter(x=>x[1]==="PUT").length,1);

  // The body has already been validated and a local URL created, but
  // decode may finish after a confirmed replacement. It must be discarded.
  loading=start();decode=deferred();await tick();
  assert.equal(ids.setAvatar.disabled,false);
  const oldURL=created.at(-1);assert(oldURL);
  await selectRabbit();decode.resolve();await loading;
  assert.deepEqual(displayedPreset(),["rabbit","rabbit","rabbit"]);
  assert.equal(revoked.filter(x=>x===oldURL).length,1);

  // A genuinely unavailable photo still permits an already-editable
  // owner to choose a preset; descriptor-denied accounts stay disabled.
  await start({imageStatus:503});
  assert.equal(ids.setAvatar.disabled,false);
  assert.deepEqual(displayedPreset(),[undefined,undefined,undefined]);
  await selectRabbit();assert.deepEqual(displayedPreset(),["rabbit","rabbit","rabbit"]);
  await start({editable:false});
  assert.equal(ids.setAvatar.disabled,true);
  assert.equal(calls.filter(x=>x[1]==="PUT").length,0);

  // Preserve descriptor authority and image revision checks. An invalid
  // descriptor cannot unlock editing; a mismatched photo stays absent.
  await start({profileRevision:"invalid"});assert.equal(ids.setAvatar.disabled,true);
  assert.equal(calls.length,1);
  await start({ownerHeader:"different"});assert.equal(ids.setAvatar.disabled,true);
  assert.equal(calls.length,1);
  const priorURLs=created.length;
  await start({imageRevision:nextRevision});assert.equal(ids.setAvatar.disabled,false);
  assert.equal(created.length,priorURLs);
  assert.deepEqual(displayedPreset(),[undefined,undefined,undefined]);
  // Current, non-obsolete auth errors keep their existing reset rule.
  await start({imageStatus:403});assert.equal(ids.setAvatar.disabled,true);
  assert.deepEqual(displayedPreset(),[undefined,undefined,undefined]);
  await start();assert.equal(ids.setAvatar.disabled,false);
  const confirmedURL=ids.setAvatar.children[0].src;assert(confirmedURL.startsWith("blob:"));
  profileAvatar.reset();assert(revoked.includes(confirmedURL));
  console.log("avatar metadata, delayed image, and explicit replacement checks complete");
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    result = subprocess.run([node, "-e", fixture + implementation + driver],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert "checks complete" in result.stdout


# Firefox has no Playwright mobile emulation. Opt in to desktop coverage
# separately so the pinned Chromium/WebKit job keeps both engines mandatory.
ENGINES = ("chromium", "webkit") + (("firefox",) if os.getenv("FENVER_QA_FIREFOX") == "1" else ())


@pytest.mark.parametrize("engine", ENGINES)
def test_optional_offline_browser_mobile_matrix(tmp_path, engine):
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"

    def unavailable(reason):
        if required:
            pytest.fail(f"Required {engine} layout validation unavailable: {reason}")
        pytest.skip(f"{engine} layout validation remains unverified: {reason}")

    try:
        import playwright.sync_api as playwright
    except ImportError:
        unavailable("Playwright not installed")
    executable_override = os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
    if not executable_override and not os.environ.get("PLAYWRIGHT_BROWSERS_PATH") and not (
            Path.home() / ".cache/ms-playwright").is_dir():
        unavailable("Playwright browser cache not installed")
    with playwright.sync_playwright() as pw:
        browser_type = getattr(pw, engine)
        executable = Path(executable_override or browser_type.executable_path)
        if not executable.is_file():
            unavailable(f"{engine} binary not installed")
        browser = browser_type.launch(executable_path=str(executable), headless=True)
        origin = "https://fenver-layout-fixture.invalid"
        sid = "decd2e0e-a91c-4ddd-a17a-a645ad44eae8"
        fixture_session = {"session_id": sid, "title": "新对话", "model": "synthetic-model",
                           "created_at": "2026-12-27T00:00:00Z", "messages": []}

        task = {"task_id": "a9d25638-99be-401f-96f0-286f57243781", "user_id": "fixture-owner",
                "status": "waiting_user", "can_resume": False, "goal": "合成任务",
                "resume_cursor": {"question": "确认编号 " + "X" * 96}}

        def fixture(context, authenticated):
            unexpected, writes = [], []
            saved_sessions = []

            def route(request_route):
                request = request_route.request
                if request.url.startswith(f"blob:{origin}/"):
                    request_route.continue_()
                    return
                target = urlparse(request.url)
                path = unquote(target.path)
                if f"{target.scheme}://{target.netloc}" != origin:
                    unexpected.append(request.url)
                    request_route.abort()
                    return
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        request_route.fulfill(status=404, body="")
                    elif name == "index.html":
                        request_route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                              body=asset.read_text(encoding="utf-8").replace("__ASSET_TOKEN__", "fixture"))
                    elif name == "sw.js":
                        request_route.fulfill(status=200, content_type="application/javascript",
                                              body='const V = "fixture";')
                    else:
                        typ = mimetypes.guess_type(name)[0] or "application/octet-stream"
                        request_route.fulfill(status=200, content_type=typ, body=asset.read_bytes())
                    return
                if request.method not in ("GET", "HEAD"):
                    writes.append((request.method, path))
                if path == "/v1/auth/me" and request.method == "GET":
                    payload = {"username": "合成验收", "user_id": "fixture-owner", "role": "user"}
                    status = 200 if authenticated else 401
                elif path == "/v1/tasks" and request.method == "GET":
                    payload, status = {"tasks": [task]}, 200
                elif path == "/v1/tasks/" + task["task_id"] and request.method == "GET":
                    payload, status = task, 200
                elif path == "/v1/auth/avatar":
                    assert request.headers["x-fenver-expected-owner"] == "fixture-owner"
                    choice = "moon"
                    if request.method == "PUT":
                        assert request.headers["x-csrf"] == "1"
                        assert request.post_data_json == {"preset_id": "rabbit"}
                        choice = "rabbit"
                    request_route.fulfill(headers={"X-Fenver-Avatar-Owner": "fixture-owner"},
                                          json={"preset_id": choice, "editable": True, "custom": False,
                                                "revision": "r-" + "a" * 32})
                    return
                elif path == "/v1/models" and request.method == "GET":
                    payload, status = {
                        "models": [{"id": "synthetic-model", "name": "deepseek-flash",
                                    "usable": True, "supports_vision": False}],
                        "default": "synthetic-model", "presets": {}}, 200
                elif path == "/v1/sessions" and request.method == "POST":
                    saved_sessions[:] = [fixture_session]
                    payload, status = fixture_session, 200
                elif path == "/v1/sessions" and request.method == "GET":
                    payload, status = {"sessions": saved_sessions}, 200
                elif path == f"/v1/sessions/{sid}" and request.method == "GET":
                    payload, status = fixture_session, 200
                else:
                    # No backend provider/action fallback, even if app boot changes.
                    payload, status = {"detail": "fixture endpoint blocked"}, 404
                request_route.fulfill(status=status, content_type="application/json",
                                      body=json.dumps(payload, ensure_ascii=False))

            context.route("**/*", route)
            return unexpected, writes

        def rect(page, selector):
            value = page.locator(selector).bounding_box()
            assert value, selector
            return value

        def fits(page, selector, width, height):
            r = rect(page, selector)
            assert r["x"] >= -1 and r["x"] + r["width"] <= width + 1, (selector, r, width)
            assert r["y"] >= -1 and r["y"] + r["height"] <= height + 1, (selector, r, height)
            return r

        try:
            mobile = () if engine == "firefox" else ((320, 568), (375, 667), (390, 844), (430, 932), (768, 1024))
            for width, height in mobile + ((1024, 768), (1280, 800), (1440, 900)):
                for color in ("dark", "light"):
                    context = browser.new_context(viewport={"width": width, "height": height},
                                                  **({"is_mobile": True, "has_touch": True} if width <= 860 else {}),
                                                  color_scheme=color, service_workers="block",
                                                  reduced_motion="reduce")
                    unexpected, writes = fixture(context, True)
                    page = context.new_page()
                    page.goto(origin + "/app/", wait_until="domcontentloaded")
                    page.locator(".empty-state h2").wait_for()
                    page.locator("#authModal").wait_for(state="hidden")
                    page.locator("#modelChip").wait_for()
                    # Hidden auth alone could be the unreachable-server path.
                    # Prove our synthetic identity and chosen usable model
                    # actually reached the live UI, plus session creation.
                    playwright.expect(page.locator("#userName")).to_have_text("合成验收")
                    playwright.expect(page.locator("#modelChipName")).to_have_text("deepseek-flash")
                    page.locator("#sessionGroups .sb-item.active").wait_for(state="attached")
                    playwright.expect(page.locator("#input")).to_have_value("")
                    if width in (390, 1280) and color == "dark":
                        from .test_web_composer_prediction import check_real_composer_prediction
                        check_real_composer_prediction(page, width, playwright.expect, writes)
                    playwright.expect(page.locator("#sendBtn")).to_be_disabled()
                    assert page.evaluate("document.documentElement.scrollWidth") <= width + 1
                    assert page.evaluate("getComputedStyle(document.querySelector('.empty-state img')).display") == "none"
                    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
                    target = fits(page, "#attachBtn", width, height)
                    assert min(target["width"], target["height"]) >= (48 if width <= 860 else 44)
                    if width <= 860:
                        assert not page.locator("#sendBtn").is_visible(), "Empty mobile composer has no send action"
                        supported = page.evaluate("!!(window.isSecureContext && (window.SpeechRecognition || window.webkitSpeechRecognition))")
                        assert page.locator("#voiceComposeBtn").is_visible() == supported
                        if supported:
                            mic = fits(page, "#voiceComposeBtn", width, height)
                            assert min(mic["width"], mic["height"]) >= 48
                    else:
                        send = fits(page, "#sendBtn", width, height)
                        assert min(send["width"], send["height"]) >= 44
                    assert page.locator("#suggestions button").count() == 3
                    if 375 <= width <= 860 and height >= 650:
                        # Three native-height starter rows fit without that extra
                        # scrollbar. A short prompt does not own the blank row.
                        assert page.evaluate("""() => {
                            const box = document.querySelector('#suggestions');
                            const rows = [...box.querySelectorAll('button')];
                            return box.scrollHeight <= box.clientHeight + 1 &&
                              rows.every(b => b.getBoundingClientRect().height <= 49) &&
                              rows.some(b => b.getBoundingClientRect().width < box.clientWidth - 12);
                        }""")
                    fits(page, "#modelChip", width, height)
                    if width <= 860:
                        menu = fits(page, "#openSidebar", width, height)
                        assert min(menu["width"], menu["height"]) >= 48
                        assert page.locator(".top-brand").is_visible()
                        assert page.locator(".top-brand").inner_text() == "Fenver"
                        top = fits(page, "#topAvatarBtn", width, height)
                        assert min(top["width"], top["height"]) >= 48
                        circle = rect(page, "#topAvatar")
                        assert abs(circle["width"] - 38) < 1 and abs(circle["height"] - 38) < 1
                        assert page.evaluate("getComputedStyle(document.querySelector('#modelChip')).backgroundColor") == "rgba(0, 0, 0, 0)"
                        assert page.locator("#input").get_attribute("placeholder") == "问问 Fenver"
                        # The idle greeting and real prompts are now adjacent, while
                        # the input card remains on the bottom edge of the viewport.
                        header = rect(page, ".empty-state")
                        prompts = rect(page, "#suggestions")
                        assert prompts["y"] - (header["y"] + header["height"]) <= 32
                        form = rect(page, "#chatForm")
                        assert 0 <= height - form["y"] - form["height"] <= 40
                    if width >= 768 or width == 390:
                        form = fits(page, "#chatForm", width, height)
                        for selector in (".messages-inner", ".native-home-deck", "#suggestions"):
                            box = rect(page, selector)
                            assert abs(box["x"] - form["x"]) <= 1 and abs(box["width"] - form["width"]) <= 1
                        assert form["width"] <= 780
                        if color == "dark":
                            check_navigation(page, width, playwright.expect)
                    screenshot = tmp_path / f"fenver-{engine}-{width}-{color}-home.png"
                    page.screenshot(path=str(screenshot))
                    # Current native home deck, not a cosmetic placeholder.
                    deck = page.locator(".native-home-deck")
                    compact = page.locator(".home-deck-compact")
                    expanded = page.locator(".home-deck-collapse")
                    cards = page.locator(".home-deck-card")
                    assert cards.count() == 3
                    assert page.locator(".home-deck-heading > p").inner_text().endswith("愉快")
                    writes_before_deck = list(writes)
                    desktop = width >= 1024
                    if desktop:
                        assert compact.is_hidden() and expanded.is_hidden()
                        check_desktop_deck(page, width, height, playwright.expect, tmp_path, engine, color)
                    else:
                        assert min(rect(page, ".home-deck-compact")["height"], rect(page, ".home-deck-compact")["width"]) >= 72
                        assert compact.get_attribute("aria-expanded") == "false"
                        if width == 390 and color == "dark":
                            check_deck_motion(page)
                        compact.click()
                        assert compact.is_hidden() and page.locator("#suggestions").is_hidden()
                    playwright.expect(deck).to_have_attribute("data-expanded", "true")
                    widths, heights = page.evaluate("""() => {
                        const boxes = [...document.querySelectorAll('.home-deck-card')].map(card => card.getBoundingClientRect());
                        return [boxes.map(r => r.width), boxes.map(r => r.height)];
                    }""")
                    assert max(widths) - min(widths) <= 1 and max(heights) - min(heights) <= 1
                    if width >= 1024:
                        boxes = [card.bounding_box() for card in cards.all()]
                        assert all(abs(b["y"] - boxes[0]["y"]) <= 1 for b in boxes)
                        assert all(a["x"] + a["width"] < b["x"] for a, b in zip(boxes, boxes[1:]))
                        assert boxes[-1]["x"] + boxes[-1]["width"] <= form["x"] + form["width"] + 1
                    page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-{color}-home-expanded.png"))
                    if not desktop and color == "dark":
                        check_mobile_preview(page, playwright.expect, tmp_path, engine, width)
                    action = page.locator(".home-deck-action").first
                    # A current draft must never be silently replaced by a card.
                    page.locator("#input").fill("请保留草稿")
                    action.click()
                    playwright.expect(page.locator("#input")).to_have_value("请保留草稿")
                    assert "请先处理" in page.locator(".home-deck-notice").inner_text()
                    page.locator("#input").fill("")
                    if desktop:
                        action.press("Enter")
                        playwright.expect(deck).to_have_attribute("data-expanded", "true")
                        assert page.locator("#input").input_value() == page.locator(".home-deck-prompt").first.text_content()
                    else:
                        cards.first.locator(".home-deck-preview").press("Enter")
                        playwright.expect(action).to_have_text("填入建议")
                        action.tap()
                        playwright.expect(deck).to_have_attribute("data-expanded", "false")
                    playwright.expect(page.locator("#input")).to_be_focused()
                    assert len(page.locator("#input").input_value()) > 20
                    assert writes == writes_before_deck, "Home deck must never send automatically"
                    page.locator("#input").fill("")
                    page.locator("#input").blur()
                    if not desktop:
                        compact.click()
                        expanded.click()
                        playwright.expect(deck).to_have_attribute("data-expanded", "false")
                    page.locator("#attachBtn").click()
                    page.locator("#attachMenu").wait_for()
                    for selector in ("#pickCamera", "#pickImage", "#pickFile"):
                        fits(page, selector, width, height)
                    page.locator("#attachBtn").click()
                    page.locator("#attachMenu").wait_for(state="hidden")
                    suggestion = page.locator("#suggestions button").first
                    expected = suggestion.inner_text()
                    writes_before_suggestion = list(writes)
                    page.evaluate("""() => {
                        window.__fixtureSuggestionInputs = [];
                        document.querySelector('#input').addEventListener('input', event => {
                            window.__fixtureSuggestionInputs.push({value: event.target.value, bubbles: event.bubbles});
                        });
                    }""")
                    suggestion.click()
                    playwright.expect(page.locator("#input")).to_have_value(expected)
                    playwright.expect(page.locator("#input")).to_be_focused()
                    playwright.expect(page.locator("#sendBtn")).to_be_enabled()
                    send = fits(page, "#sendBtn", width, height)
                    assert min(send["width"], send["height"]) >= (48 if width <= 860 else 44)
                    assert page.evaluate("window.__fixtureSuggestionInputs") == [
                        {"value": expected, "bubbles": True}]
                    assert page.evaluate("""() => {
                        const editor = document.querySelector('#input');
                        return editor.selectionStart === editor.value.length &&
                               editor.selectionEnd === editor.value.length;
                    }""")
                    assert writes == writes_before_suggestion, "Suggestion must not send a message"
                    if width <= 860:
                        # Force the existing visual-viewport sizing seam, not a
                        # simulated physical keyboard. The real editor remains reachable.
                        short = 320
                        # The real app has a delayed focus/viewport resample.
                        # Allow that explicit timer to settle before exercising
                        # the independent CSS height fixture.
                        page.wait_for_timeout(250)
                        page.evaluate(
                            """h => {
                                document.body.style.height=h+'px';
                                document.documentElement.style.setProperty('--fv-visual-viewport-height',h+'px');
                            }""", short)
                        page.wait_for_function(
                            """h=>Math.abs(document.querySelector('.app').getBoundingClientRect().height-h)<2""",
                            arg=short)
                        for selector in ("#input", "#attachBtn", "#sendBtn"):
                            fits(page, selector, width, short)
                        page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-{color}-keyboard-fixture.png"))
                        page.evaluate(
                            """() => {
                                document.documentElement.style.removeProperty('--fv-visual-viewport-height');
                                document.body.style.height='';
                                document.querySelector('#input').blur();
                            }""")
                        # Profile is the native top-right account entry. Opening it
                        # must not need the drawer or create a second identity fetch.
                        page.locator("#topAvatarBtn").click()
                    else:
                        page.locator("#whoRow").click()
                    page.locator("#settings").wait_for()
                    fits(page, "#closeSettings", width, height)
                    if width <= 860:
                        assert page.locator("#setListTitle").inner_text() == "账号资料"
                        assert page.locator("#settings").get_attribute("aria-label") == "账号资料"
                        assert not page.locator("#rowProviders").is_visible()
                        assert rect(page, "#setAvatar")["width"] == 76
                    else:
                        assert page.locator("#setListTitle").inner_text() == "设置"
                        assert page.locator("#rowProviders").is_visible()
                    assert all(method == "POST" and path == "/v1/sessions" for method, path in writes), writes
                    if width == 320:
                        page.set_default_timeout(3500)
                        avatar = page.locator("#setAvatar")
                        playwright.expect(avatar).to_be_enabled()
                        avatar.tap()
                        rabbit = page.get_by_role("button", name="兔子")
                        assert fits(page, "#avatarSave", width, height)["height"] >= 44
                        assert rect(page, "#avatarOptions button:first-child")["width"] >= 44
                        rabbit.tap()
                        assert not any(method == "PUT" for method, _ in writes)
                        page.locator("#avatarSave").evaluate("el => {el.click(); el.click()}")
                        page.locator('#setAvatar [data-preset="rabbit"]').wait_for()
                        assert writes.count(("PUT", "/v1/auth/avatar")) == 1
                        if color == "dark":
                            check_avatar_transitions(page, playwright.expect)
                    if width == 390 and color == "dark":
                        page.locator("#closeSettings").click()
                        page.locator("#settings").wait_for(state="hidden")
                        assert page.locator("#input").is_visible()
                        page.locator("#openSidebar").click()
                        page.locator("#sidebar.open").wait_for()
                        page.locator("#whoRow").click()
                        page.locator("#settings").wait_for()
                        assert page.locator("#setListTitle").inner_text() == "设置"
                        assert page.locator("#rowProviders").is_visible()
                        page.locator("#closeSettings").click()
                        page.locator("#settings").wait_for(state="hidden")
                        page.evaluate(r"""() => {
                            const input = document.querySelector('#input');
                            input.value = '';
                            input.dispatchEvent(new Event('input', {bubbles:true}));
                            state.messages = [
                              {role:'user', content:'今天晚饭吃什么？帮我想个菜单'},
                              {role:'assistant', content:'可以选一个轻松的晚餐：\n\n- 番茄炒蛋\n- 蒜蓉西兰花\n- 紫菜蛋花汤'}
                            ];
                            renderMessages();
                        }""")
                        user = fits(page, ".msg.user .msg-body", width, height)
                        assistant = fits(page, ".msg.assistant .msg-body", width, height)
                        # Native WorkspaceResponse wraps short replies while long
                        # replies use available width; relative user/assistant
                        # widths are determined by their content, not role.
                        available = page.locator(".msg.assistant").evaluate("el => el.clientWidth")
                        assert 110 <= assistant["width"] < available - 20
                        assert 0 < user["width"] <= width
                        for selector in (".msg.user .msg-body", ".msg.assistant .msg-body"):
                            assert page.evaluate("sel=>getComputedStyle(document.querySelector(sel)).fontSize", selector) == "16px"
                            assert page.evaluate("sel=>getComputedStyle(document.querySelector(sel)).lineHeight", selector) == "24px"
                        page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-{color}-chat.png"))
                        page.evaluate("""() => {
                            state.messages[1].content = '很长的内容'.repeat(32);
                            renderMessages();
                        }""")
                        long = rect(page, ".msg.assistant .msg-body")
                        assert assistant["width"] < long["width"] <= min(available, 560) + 1
                        assert page.evaluate("document.documentElement.scrollWidth") <= width + 1
                    if color == "dark" and (width >= 768 or width == 390):
                        check_workspace(page, width, height, fits, playwright.expect, tmp_path, engine)
                        assert writes == writes_before_suggestion
                    assert not unexpected, unexpected
                    context.close()

            if engine == "firefox":
                return
            # Wide, touch-only hardware keeps the original continuous gestures.
            context = browser.new_context(viewport={"width": 1280, "height": 960}, has_touch=True,
                                          is_mobile=True, service_workers="block", reduced_motion="reduce")
            unexpected, writes = fixture(context, True)
            page = context.new_page()
            page.goto(origin + "/app/")
            page.locator("#sessionGroups .sb-item.active").wait_for(state="attached")
            page.locator(".home-deck-compact").wait_for()
            check_deck_motion(page)
            page.locator(".home-deck-compact").tap()
            page.locator(".home-deck-collapse").wait_for()
            check_mobile_preview(page, playwright.expect, tmp_path, engine, 1280)
            assert not unexpected and writes == [("POST", "/v1/sessions")]
            context.close()

            # Unauthorized boot exercises the actual login/registration overlay,
            # with no real credentials, registration or authentication submission.
            for width in (320, 375, 390, 430):
                context = browser.new_context(viewport={"width": width, "height": 667},
                                              is_mobile=True, has_touch=True, service_workers="block",
                                              reduced_motion="reduce")
                unexpected, writes = fixture(context, False)
                page = context.new_page()
                page.goto(origin + "/app/", wait_until="domcontentloaded")
                page.locator("#authUser").wait_for()
                page.locator("#authSwitch").click()
                page.locator("#authPass").wait_for()
                assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('#authPass')).fontSize)") >= 16
                page.evaluate(
                    """() => document.documentElement.style.setProperty('--fv-visual-viewport-height','280px')""")
                page.locator("#authGo").scroll_into_view_if_needed()
                fits(page, "#authGo", width, 280)
                assert not unexpected, unexpected
                # Anonymous boot may attempt renewal; mock denies it. No sign-in
                # form or real account action is ever submitted by the fixture.
                assert not any(path in ("/v1/auth/login", "/v1/auth/register") for _, path in writes)
                page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-auth-fixture.png"))
                context.close()
        finally:
            browser.close()


def check_mobile_preview(page, expect, tmp_path, engine, width):
    trigger = page.locator(".home-deck-preview").first
    selected = page.locator(".home-deck-card.previewing")
    editor = page.locator("#input")
    body = {"x": 35, "y": 26}
    # A native scroll or sideways drag can still produce a compatibility click.
    trigger.evaluate("""el => {
        const fire = (name, x) => {
            const touch = {identifier: 7, clientX: x, clientY: 30};
            const event = new Event(name, {bubbles: true, cancelable: true});
            el.dispatchEvent(Object.assign(event, {
                touches: name === 'touchend' ? [] : [touch], changedTouches: [touch]}));
        };
        fire('touchstart', 30);
        fire('touchmove', 54);
        fire('touchend', 54);
        el.dispatchEvent(new MouseEvent('click', {bubbles: true, detail: 1}));
    }""")
    expect(selected).to_have_count(0)
    trigger.tap(position=body)
    expect(selected).to_have_count(1)
    expect(trigger).to_have_attribute("aria-pressed", "true")
    expect(selected.locator(".home-deck-description")).to_have_text(
        page.locator(".home-deck-prompt").first.text_content())
    expect(editor).to_have_value("")
    page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-focus.png"))
    if width == 390:
        page.set_viewport_size({"width": 844, "height": 390})
        expect(selected).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
    page.go_back()
    expect(selected).to_have_count(0)
    trigger.press("Enter")
    expect(selected).to_have_count(1)
    page.keyboard.press("Escape")
    expect(selected).to_have_count(0)
    expect(trigger).to_be_focused()
    trigger.tap(position=body)
    page.locator(".home-deck-heading h2").tap()
    expect(selected).to_have_count(0)
    trigger.tap(position=body)
    trigger.tap(position=body)
    expect(selected).to_have_count(0)
    expect(editor).to_have_value("")


def check_desktop_deck(page, width, height, expect, tmp_path, engine, color):
    deck = page.locator(".native-home-deck")
    triggers = page.locator(".home-deck-preview")
    prompt = page.locator('.home-deck-prompt[aria-hidden="false"]')
    editor = page.locator("#input")
    heading = page.locator(".home-deck-heading")
    group = page.locator(".home-deck-cards").bounding_box()
    pane = page.locator("#messages").bounding_box()
    top = heading.bounding_box()["y"]
    bottom = group["y"] + group["height"]
    assert pane["y"] <= top < bottom <= pane["y"] + pane["height"]
    assert abs((top + bottom) / 2 - pane["y"] - pane["height"] / 2) <= 2
    assert bottom < editor.bounding_box()["y"]
    assert all(button.is_visible() for button in triggers.all()) and triggers.count() == 3
    if color != "dark":
        return
    requests = []

    def record(request):
        requests.append(request.url)

    page.on("request", record)
    first = triggers.first
    first.hover()
    expect(prompt).to_be_visible()
    assert len(prompt.inner_text()) > 20
    first.click()
    page.mouse.move(1, 1)
    expect(first).to_have_attribute("aria-pressed", "true")
    expect(prompt).to_be_visible()
    assert page.locator(".home-deck-cards").bounding_box() == group
    page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-preview.png"))
    page.keyboard.press("Escape")
    expect(first).to_be_focused()
    expect(prompt).to_have_count(0)
    page.keyboard.press("Tab")
    expect(page.locator(".home-deck-action").first).to_be_focused()
    page.keyboard.press("Tab")
    second = triggers.nth(1)
    expect(second).to_be_focused()
    expect(prompt).to_have_id("homePrompt1")
    page.keyboard.press("Space")
    expect(second).to_have_attribute("aria-pressed", "true")
    heading.click(position={"x": 2, "y": 2})
    expect(second).to_be_focused()
    expect(prompt).to_have_count(0)
    second.press("Enter")
    expect(second).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(triggers.last).to_be_focused()
    expect(prompt).to_have_id("homePrompt2")
    page.keyboard.press("Escape")
    expect(editor).to_have_value("")
    page.remove_listener("request", record)
    assert not requests, requests

    if width == 1440:
        ids = page.locator(".home-deck-card").evaluate_all("els => els.map(el => el.dataset.cardId)")
        editor.fill("跨断点草稿")
        for visit in range(2):
            page.set_viewport_size({"width": 900, "height": 800})
            expect(deck).to_have_attribute("data-desktop", "false")
            if visit == 0:
                page.locator(".home-deck-compact").press("Enter")
            expect(page.locator(".home-deck-collapse")).to_be_visible()
            page.set_viewport_size({"width": width, "height": height})
            expect(deck).to_have_attribute("data-desktop", "true")
            expect(editor).to_have_value("跨断点草稿")
        assert ids == page.locator(".home-deck-card").evaluate_all("els => els.map(el => el.dataset.cardId)")
        editor.fill("")
        page.set_viewport_size({"width": 1024, "height": 450})
        page.evaluate("document.documentElement.style.fontSize = '24px'")
        action = page.locator(".home-deck-action").last
        action.scroll_into_view_if_needed()
        expect(action).to_be_in_viewport(ratio=0.99)
        assert page.locator("#messages").evaluate("el => el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth + 1")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.evaluate("document.documentElement.style.fontSize = ''")
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_function("document.querySelector('#messages').clientHeight > 600")


def check_navigation(page, width, expect):
    opener = page.locator("#openSidebar")
    if width <= 860:
        page.locator("#newChatBtn").focus()
        expect(page.locator("#newChatBtn")).not_to_be_focused()
        opener.press("Enter")
        expect(page.locator("#closeSidebar")).to_be_focused()
        page.locator("#input").focus()
        expect(page.locator("#closeSidebar")).to_be_focused()
        page.keyboard.press("Escape")
        expect(opener).to_be_focused()
        expect(opener).to_have_attribute("aria-expanded", "false")
        # Keyboard users need the visible focus indicator, including on a
        # touch device with an external keyboard. Ordinary touch navigation
        # must not leave that ring behind or produce a misleading home capture.
        expect(opener).to_have_css("outline-style", "solid")
        opener.tap()
        expect(opener).to_have_attribute("aria-expanded", "true")
        page.locator("#closeSidebar").tap()
        expect(opener).to_have_attribute("aria-expanded", "false")
        expect(opener).to_have_css("outline-style", "none")
        assert not opener.evaluate("el => el.matches(':focus-visible')")
        # Also validate dismissal via the empty backdrop, not just the button.
        opener.tap()
        expect(opener).to_have_attribute("aria-expanded", "true")
        page.locator("#backdrop").tap(position={"x": width - 8, "y": 80})
        expect(opener).to_have_attribute("aria-expanded", "false")
        expect(opener).to_have_css("outline-style", "none")
        # Switching from a touch-open drawer to the hardware Escape key must
        # still restore a visible keyboard target rather than lose focus.
        opener.tap()
        expect(opener).to_have_attribute("aria-expanded", "true")
        page.keyboard.press("Escape")
        expect(opener).to_be_focused()
        expect(opener).to_have_attribute("aria-expanded", "false")
        expect(opener).to_have_css("outline-style", "solid")
        # Capture ordinary mobile interaction, not the keyboard test state.
        opener.tap()
        page.locator("#closeSidebar").tap()
        expect(opener).to_have_attribute("aria-expanded", "false")
        expect(opener).to_have_css("outline-style", "none")
    else:
        expect(opener).to_be_hidden()
        page.evaluate("""() => {
            for (let i = 0; i < 36; i++)
                state.sessions.push({session_id: 'fixture-' + i, title: '合成会话' + i});
            renderSessions();
        }""")
        row = page.locator(".sb-item:not(.active)").first
        page.mouse.move(width - 10, 12)
        row.locator(".ops button").focus()
        expect(row.locator(".ops button")).to_be_focused()
        expect(row.locator(".ops")).to_have_css("opacity", "1")
        page.locator("#sessionGroups").hover()
        page.mouse.wheel(0, 450)
        page.wait_for_function("document.querySelector('#sessionGroups').scrollTop > 0")


def check_workspace(page, width, height, fits, expect, tmp_path, engine):
    if page.locator("#settings").is_visible():
        page.locator("#closeSettings").click()
    page.locator("#settings").wait_for(state="hidden")
    if width <= 860:
        page.locator("#openSidebar").tap()
    page.locator("#navTask").click()
    expect(page.locator("#taskQuestion")).to_contain_text("确认编号")
    expect(page.locator("#taskAnswerBtn")).to_be_disabled()
    page.locator("#taskAnswerBtn").scroll_into_view_if_needed()
    for selector in ("#taskAnswerInput", "#taskAnswerBtn"):
        fits(page, selector, width, height)
    assert page.locator(".msg-task").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    page.locator("#setBack").click()
    page.locator("#closeSettings").click()
    page.locator("#settings").wait_for(state="hidden")
    page.evaluate("""() => {
        state.messages = Array.from({length: 16}, () => [
            {role:'user', content:'合成问题'},
            {role:'assistant', content:'长回复 ' + 'X'.repeat(160)}
        ]).flat();
        renderMessages();
    }""")
    messages = page.locator("#messages")
    assert messages.evaluate("el => el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth + 1")
    before = fits(page, "#chatForm", width, height)
    if width > 860:
        sidebar = fits(page, "#sidebar", width, height)
        assert sidebar["x"] + sidebar["width"] <= before["x"]
        offset = page.locator("#sessionGroups").evaluate("el => el.scrollTop")
        messages.evaluate("el => el.scrollTop = 0")
        messages.hover()
        page.mouse.wheel(0, 350)
        page.wait_for_function("document.querySelector('#messages').scrollTop > 0")
        assert page.locator("#sessionGroups").evaluate("el => el.scrollTop") == offset
    assert fits(page, "#chatForm", width, height) == before
    page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-workspace.png"))


def check_avatar_transitions(page, expect):
    # Keep the real entry point, loadWho, generation invalidation and DOM handlers.
    # Delay parsed responses even after abort to exercise the final scope check.
    page.evaluate("""() => {
      const original = window.fetch;
      const loadAvatar = profileAvatar.load;
      profileAvatar.load = (...args) => window.avatarLoadPromise = loadAvatar(...args);
      window.fetch = async (path, opts) => {
        if (!String(path).startsWith('/v1/auth/avatar')) return original(path, opts);
        const {owner, preset, status, hold, custom, holdImage, imageStatus} = window.fixtureAvatar;
        if (opts.headers['X-Fenver-Expected-Owner'] !== owner) throw Error('wrong owner');
        const revision = 'r-' + '1'.repeat(32);
        const headers = {'X-Fenver-Avatar-Owner':owner, 'X-Fenver-Avatar-Revision':revision};
        if (path.endsWith('/image?revision=' + revision)) {
          if (holdImage) await new Promise(done => window.releaseAvatarImage = done);
          if (imageStatus) return new Response(null, {status:imageStatus, headers});
          const png = await new Promise(done => document.createElement('canvas').toBlob(done));
          return new Response(await png.arrayBuffer(), {headers: {...headers, "Content-Type":"image/png"}});
        }
        const response = new Response(null, {headers, status});
        response.json = async () => {
          if (hold) await new Promise(done => window.releaseAvatar = done);
          return {preset_id:preset, custom, editable:true, revision};
        };
        return response;
      };
      window.changeOwner = async (owner, preset, status=200, hold=false, custom=false, imageOptions={}) => {
        invalidateComposerAuth();
        if (document.querySelector('#setAvatar > *, #userAvatar > *, #topAvatar > *')) throw Error('old avatar');
        window.fixtureAvatar = {owner, preset, status, hold, custom, ...imageOptions};
        addIdentity({user_id:owner, username:owner, role:'user'});
        API.me = async () => ({user_id:owner, username:owner, role:'user'});
        await loadWho();
      };
    }""")
    avatar = page.locator("#setAvatar")
    page.evaluate("changeOwner('A', 'star', 200, true)")
    page.wait_for_function("!!window.releaseAvatar")
    page.evaluate("changeOwner('B', 'sun')")
    page.locator('#setAvatar [data-preset="sun"]').wait_for()
    page.evaluate("changeOwner('A', 'whale')")
    page.locator('#setAvatar [data-preset="whale"]').wait_for()
    page.evaluate("releaseAvatar()")
    avatar.tap()
    page.get_by_role("button", name="月亮").tap()
    page.evaluate("fixtureAvatar.status = 503")
    page.locator("#avatarSave").tap()
    expect(page.locator("#avatarNote")).to_contain_text("重试")
    assert page.locator('[data-preset="whale"]:is(#setAvatar > *, #userAvatar > *, #topAvatar > *)').count() == 3
    page.locator("#avatarCancel").tap()
    page.evaluate("""() => {
      delete window.releaseAvatar;
      Object.assign(fixtureAvatar, {status:200, hold:true, preset:'rabbit'});
    }""")
    avatar.tap()
    page.get_by_role("button", name="兔子").tap()
    page.locator("#avatarSave").tap()
    page.wait_for_function("!!window.releaseAvatar")
    page.evaluate("changeOwner('B', 'cloud')")
    page.locator('#setAvatar [data-preset="cloud"]').wait_for()
    page.evaluate("releaseAvatar()")
    expect(page.locator('#setAvatar [data-preset="cloud"]')).to_be_visible()
    assert page.locator('#topAvatar [data-preset="cloud"]').count() == 1
    for status in (401, 404):
        page.evaluate("status => changeOwner('B', 'sun', status)", status)
        expect(avatar).to_be_disabled()
        assert not page.locator("#setAvatar > *, #userAvatar > *, #topAvatar > *").count()
    page.evaluate("changeOwner('A', 'moon', 200, false, true)")
    page.locator("#setAvatar img").wait_for()
    assert page.locator("#setAvatar img").get_attribute("src").startswith("blob:")
    page.evaluate("changeOwner('B', 'mountain')")
    page.locator('#setAvatar [data-preset="mountain"]').wait_for()
    assert not page.locator("#setAvatar img, #userAvatar img, #topAvatar img").count()
    # Another tab changes the locally selected owner before the storage event
    # is delivered. Even a fake delayed valid old-owner response cannot paint.
    page.evaluate("delete window.releaseAvatar")
    page.evaluate("changeOwner('A', 'star', 200, true)")
    page.wait_for_function("!!window.releaseAvatar")
    page.evaluate("setCurrent('B'); releaseAvatar()")
    page.wait_for_timeout(30)
    expect(avatar).to_be_disabled()
    assert not page.locator("#setAvatar svg, #userAvatar svg, #topAvatar svg, #setAvatar img, #userAvatar img, #topAvatar img").count()
    page.evaluate("changeOwner('B', 'mountain')")
    page.locator('#setAvatar [data-preset="mountain"]').wait_for()

    # A valid descriptor makes preset editing available before the image.
    # A late revision conflict for the superseded photo cannot reset the
    # editor while an explicitly requested replacement is still pending.
    page.evaluate("delete window.releaseAvatarImage; changeOwner('A','moon',200,false,true,{holdImage:true,imageStatus:409})")
    page.wait_for_function("!!window.releaseAvatarImage")
    expect(avatar).to_be_enabled()
    assert not page.locator("#setAvatar img, #setAvatar svg").count()
    avatar.tap()
    page.get_by_role("button", name="兔子").tap()
    page.evaluate("delete window.releaseAvatar; Object.assign(fixtureAvatar, {hold:true, preset:'rabbit', custom:false})")
    page.locator("#avatarSave").tap()
    page.wait_for_function("!!window.releaseAvatar")
    page.evaluate("async () => { releaseAvatarImage(); await avatarLoadPromise; }")
    expect(page.locator("#avatarPicker")).to_be_visible()
    page.evaluate("releaseAvatar()")
    page.locator('#setAvatar [data-preset="rabbit"]').wait_for()
    assert not page.locator("#setAvatar img, #userAvatar img, #topAvatar img").count()

def check_deck_motion(page):
    page.emulate_media(reduced_motion="no-preference")
    deck = page.locator(".native-home-deck")
    compact = page.locator(".home-deck-compact")
    editor = page.locator("#input")
    box = compact.bounding_box()
    x, y = box["x"] + 28, box["y"] + 35
    measure = """() => {
        const cards = [...document.querySelectorAll('.home-deck-card')];
        const boxes = cards.map(c => c.getBoundingClientRect());
        return [boxes[2].top - boxes[0].top, ...cards.map(c => c.offsetHeight),
                document.querySelector('#input').getBoundingClientRect().top];
    }"""
    initial = page.evaluate(measure)
    prompts = page.locator("#suggestions")
    prompt_width = prompts.bounding_box()["width"]
    page.mouse.click(box["x"] + 4, box["y"] - 6)
    assert deck.get_attribute("data-expanded") == "false"
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y - 90, steps=5)
    page.evaluate("() => new Promise(requestAnimationFrame)")
    partial = page.evaluate(measure)
    assert abs(prompts.bounding_box()["width"] - prompt_width) < 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert initial[0] < partial[0] and abs(initial[-1] - partial[-1]) < 1, (initial, partial)
    page.mouse.move(x, y - 45)
    page.evaluate("() => new Promise(requestAnimationFrame)")
    assert initial[0] < page.evaluate(measure)[0] < partial[0]
    page.mouse.up()
    page.wait_for_selector(".native-home-deck:not([data-moving])")
    assert deck.get_attribute("data-expanded") == "false"
    assert page.evaluate(measure) == initial

    # Sample through the final layout swap in each direction.
    for direction in (1, -1):
        if direction == 1:
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x, y - 65, steps=4)
            page.mouse.up()
        else:
            page.locator(".home-deck-collapse").click()
        frames = page.evaluate("""async () => {
            const read = """ + measure + """;
            const samples = [];
            do {
                await new Promise(requestAnimationFrame);
                samples.push(read());
            } while (document.querySelector('.native-home-deck[data-moving]') && samples.length < 90);
            return samples;
        }""")
        assert 2 < len(frames) < 90
        assert all(direction * (b[0] - a[0]) >= -0.5 for a, b in zip(frames, frames[1:])), frames
        assert all(f[1:4] == partial[1:4] for f in frames[:-1])
        assert all(abs(f[-1] - initial[-1]) < 1 for f in frames)
        if direction == 1:
            assert frames[-1][0] > partial[0]
            assert len(set(frames[-1][1:4])) == 1
            assert page.locator(".home-deck-action").last.is_visible()
        else:
            assert frames[-1] == initial
    # Interrupt an opening settle with a downward touch. Cancelling that
    # gesture must resume opening from the visible position, without a jump.
    positions = page.evaluate("""async () => {
        const root = document.querySelector('.native-home-deck');
        const frame = () => new Promise(requestAnimationFrame);
        const separation = () => {
            const boxes = [...root.querySelectorAll('.home-deck-card')].map(c => c.getBoundingClientRect());
            return boxes[2].top - boxes[0].top;
        };
        function touch(type, y) {
            const t = {identifier:17, clientX:30, clientY:y};
            const e = new Event('touch' + type, {bubbles:true, cancelable:true});
            Object.assign(e, {touches:type === 'end' ? [] : [t], changedTouches:[t]});
            root.dispatchEvent(e);
            return e.defaultPrevented;
        }
        touch('start', 200);
        touch('move', 120);
        await frame();
        touch('end', 120);
        await frame();
        const before = separation();
        touch('start', 120);
        const claimed = touch('move', 145);
        await frame();
        const after = separation();
        touch('cancel', 145);
        return [before, after, claimed];
    }""")
    assert positions[2] and initial[0] < positions[1] < positions[0], positions
    page.wait_for_selector(".native-home-deck:not([data-moving])")
    assert deck.get_attribute("data-expanded") == "true"
    page.locator(".home-deck-collapse").click()
    page.wait_for_selector(".native-home-deck:not([data-moving])")
    # A settle must never steal focus after rapid editing.
    compact.click()
    editor.fill("draft")
    page.wait_for_selector(".native-home-deck:not([data-moving])")
    assert editor.evaluate("e => document.activeElement === e && e.value === 'draft'")
    page.emulate_media(reduced_motion="reduce")
    editor.fill("")
    editor.blur()
    page.locator(".home-deck-collapse").click()
    assert deck.get_attribute("data-moving") is None
    assert page.evaluate(measure) == initial


def _recovery_fixture_asset_bytes(asset, token="fixture"):
    # The real Web router stamps both index.html and sw.js with the same
    # build identity. Preserve that contract, including the real SW source.
    if asset.name in ("index.html", "sw.js"):
        return asset.read_text(encoding="utf-8").replace("__ASSET_TOKEN__", token).encode("utf-8")
    return asset.read_bytes()


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("scenario", ["late", "online", "stream", "restore"])
def test_browser_build_change(engine, scenario):
    """A normal tab must protect active work before navigating to a new shell."""
    def unavailable(reason):
        if os.getenv("FENVER_REQUIRE_WEB_BROWSER") == "1":
            pytest.fail(f"Required {engine} build check unavailable: {reason}")
        pytest.skip(f"{engine} build check unavailable: {reason}")

    try:
        import playwright.sync_api as playwright
    except ImportError:
        unavailable("Playwright not installed")

    origin = "https://build.invalid"
    live = "101"
    sid = "11111111-1111-4111-8111-111111111111"
    summary = dict(session_id=sid, title="fixture", model="fixture")
    held, assets = [], []

    def respond(route):
        route.fulfill(body=_recovery_fixture_asset_bytes(STATIC / "sw.js", live),
                      content_type="application/javascript")

    def serve(route):
        url = urlparse(route.request.url)
        if f"{url.scheme}://{url.netloc}" != origin:
            return route.abort()
        if url.path == "/app/sw.js":
            if live == "101" and scenario in ("late", "stream"):
                held.append(route)
                return
            return respond(route)
        if url.path.startswith("/app/"):
            asset = (STATIC / (url.path[5:] or "index.html")).resolve()
            if not asset.is_relative_to(STATIC) or not asset.is_file():
                return route.fulfill(status=404)
            assets.append(url.path + "?" + url.query)
            data = _recovery_fixture_asset_bytes(asset, live)
            if asset.name == "index.html":
                # Mirror the public JS/CSS query stamp without importing the server.
                data = re.sub(rb'((?:src|href)="[^"?]+\.(?:js|css))"', rb'\1?v=' + live.encode() + b'"', data)
            route.fulfill(body=data, content_type=mimetypes.guess_type(asset)[0] or "application/octet-stream")
            return
        responses = {
            "/v1/auth/me": dict(user_id="fixture", username="fixture", role="user"),
            "/v1/models": dict(models=[dict(id="fixture", name="fixture", usable=True)], default="fixture"),
            "/v1/sessions": dict(sessions=[summary]),
            "/v1/sessions/" + sid: dict(**summary, messages=[]),
        }
        route.fulfill(status=200 if url.path in responses else 404, json=responses.get(url.path, {}),
                      headers={"X-Fenver-History-Revision": "a" * 64})

    with playwright.sync_playwright() as pw:
        browser_type = getattr(pw, engine)
        exe = Path(os.getenv(f"FENVER_QA_{engine.upper()}_EXECUTABLE") or browser_type.executable_path)
        if not exe.is_file():
            unavailable("browser binary not installed")
        browser = browser_type.launch(executable_path=str(exe), headless=True)
        width = {"restore": 1440, "stream": 820}.get(scenario, 390)
        context = browser.new_context(service_workers="block", viewport={"width": width, "height": 844},
                                      reduced_motion="reduce")
        context.route("**/*", serve)
        context.add_init_script("""
          localStorage.currentId='fixture';
          localStorage.identities=JSON.stringify([{userId:'fixture',username:'fixture',
            lastSessionId:'%s',providerId:'fixture'}]);
        """ % sid)
        page = context.new_page()
        page.set_default_timeout(6000)
        with page.expect_request("**/sw.js?build-check=*"):
            page.goto(origin + "/app/")
        editor = page.locator("#input")
        editor.wait_for()
        if scenario == "online":
            context.set_offline(True)
        if scenario == "stream":
            page.evaluate("state.streaming = true")
        else:
            editor.fill("尚未发送")
        live = "202"
        if scenario == "online":
            with page.expect_request("**/sw.js?build-check=*"):
                context.set_offline(False)
        elif scenario == "restore":
            with page.expect_request("**/sw.js?build-check=*"):
                page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted:true}))")
        if scenario in ("late", "stream"):
            assert len(held) == 1
            respond(held.pop())
        notice = page.locator("#webBuildNotice")
        page.wait_for_function("window.__ASSETS__ !== '101' || document.querySelector('#webBuildNotice')?.offsetHeight")
        assert page.url == origin + "/app/"
        assert notice.is_visible()
        if scenario == "stream":
            assert page.evaluate("state.streaming")
            notice.click()
            assert page.evaluate("state.streaming")
            page.evaluate("state.streaming = false")
        else:
            assert editor.input_value() == "尚未发送"
            notice.click()
            assert editor.input_value() == "尚未发送"
            editor.fill("")
            editor.evaluate("el => el.blur()")
        # No click or page navigation: the deferred reload must run by itself.
        page.wait_for_url("**/app/?b=202")
        assert page.evaluate("window.__ASSETS__") == "202"
        assert "/app/app.js?v=202" in assets
        assert "/app/style.css?v=202" in assets
        browser.close()


def test_recovery_fixture_build_stamp_uses_real_reload_policy(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    html = _recovery_fixture_asset_bytes(STATIC / "index.html").decode()
    sw = _recovery_fixture_asset_bytes(STATIC / "sw.js").decode()
    local = re.search(r'window\.__ASSETS__ = "([^"]+)"', html).group(1)
    policy = JS[JS.index("function staleBuild("):JS.index("async function boot(")]
    source = """
const assert=require("node:assert/strict");
const jumps=[],reads=[];
const location={pathname:"/app/",search:"",replace:url=>jumps.push(url)};
let liveText=""" + json.dumps(sw) + """;
const fetch=async(url,opts)=>{reads.push({url,opts});return {text:async()=>liveText}};
""" + policy + """
(async()=>{
 const local=""" + json.dumps(local) + """;
 checkBuild(local); await new Promise(resolve=>setImmediate(resolve));
 assert.equal(reads.length,1);
 assert.equal(reads[0].opts.cache,"no-store");
 assert.deepEqual(jumps,[],"same-version synthetic shell must not trigger a boot navigation");
 liveText='const V = "new-fixture";';
 checkBuild(local); await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(jumps,["/app/?b=new-fixture"],"actual different builds must still trigger the reload policy");
})().catch(error=>{console.error(error);process.exit(1)});
"""
    script = tmp_path / "recovery-build-fixture.cjs"
    script.write_text(source, encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_explicit_recovery_real_browser(tmp_path):
    """Actual page and native click/tap; interception keeps all data synthetic."""
    import mimetypes
    import os
    import uuid
    from urllib.parse import unquote, urlparse

    import pytest
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Chromium recovery verification requires Playwright")
        pytest.skip("Playwright not installed")
    override = os.environ.get("FENVER_QA_CHROMIUM_EXECUTABLE")
    origin = "https://fenver-conflict-fixture.invalid"
    sid = "11111111-1111-4111-8111-111111111111"
    OWNER = "account-a"
    initial = [
        dict(role=role, content=("old question" if n == 0 else "synthetic answer") + " x" * 120,
             message_ref=str(uuid.uuid4()), reaction=None, created_at="2026-12-27T01:02:03+00:00",
             **({"message_id": str(uuid.uuid4())} if role == "assistant" else {}))
        for n, role in enumerate(("user", "assistant") * 8)
    ]
    changed = [{**initial[0], "content": initial[0]["content"].replace("old", "new")}, *initial[1:]]
    summary = {"session_id": sid, "title": "合成会话", "model": "synthetic-model",
               "created_at": "2026-12-27T00:00:00Z"}
    with playwright.sync_playwright() as pw:
        executable = Path(override or pw.chromium.executable_path)
        if not executable.is_file():
            if required:
                pytest.fail("Required Chromium executable unavailable")
            pytest.skip("Chromium executable unavailable")
        browser = pw.chromium.launch(executable_path=str(executable), headless=True)
        try:
            for width, height in [(390, 844), (1440, 900)]:
                current = {"rows": initial, "rev": "a" * 64, "fail": False}
                writes, history_reads, errors = [], [], []
                context = browser.new_context(viewport={"width": width, "height": height},
                                              **({"is_mobile": True, "has_touch": True} if width < 860 else {}),
                                              service_workers="block", reduced_motion="reduce")
                context.add_init_script("""
localStorage.setItem('currentId', 'account-a');
localStorage.setItem('identities', JSON.stringify([{userId:'account-a', username:'合成验收',
 role:'user', lastSessionId:'11111111-1111-4111-8111-111111111111', providerId:'synthetic-model'}]));
""")

                def route(rr):
                    request = rr.request
                    target = urlparse(request.url)
                    path = unquote(target.path)
                    if f"{target.scheme}://{target.netloc}" != origin:
                        rr.abort()
                        return
                    if path.startswith("/app/"):
                        name = path[len("/app/"):] or "index.html"
                        asset = (STATIC / name).resolve()
                        if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                            rr.fulfill(status=404, body="")
                        else:
                            typ = ("text/html; charset=utf-8" if name == "index.html" else
                                   mimetypes.guess_type(name)[0] or "application/octet-stream")
                            rr.fulfill(content_type=typ, body=_recovery_fixture_asset_bytes(asset))
                        return
                    if request.method not in ("GET", "HEAD"):
                        writes.append((request.method, path))
                    if path == "/v1/auth/me":
                        rr.fulfill(json={"username": "合成验收", "user_id": OWNER, "role": "user"})
                    elif path == "/v1/models":
                        rr.fulfill(json={"models": [{"id": "synthetic-model", "name": "fixture model", "usable": True,
                                                     "supports_vision": False}], "default": "synthetic-model", "presets": {}})
                    elif path == "/v1/sessions":
                        rr.fulfill(json={"sessions": [summary]})
                    elif path == f"/v1/sessions/{sid}":
                        history_reads.append((request.method, request.headers.get("x-fenver-expected-owner")))
                        rr.fulfill(status=503 if current["fail"] else 200,
                                   headers={"X-Fenver-History-Revision": current["rev"]},
                                   json={**summary, "messages": current["rows"]})
                    elif path == "/v1/uploads" and request.method == "POST":
                        assert request.headers.get("x-fenver-expected-owner") == OWNER
                        assert "multipart/form-data" in request.headers.get("content-type", "")
                        rr.fulfill(json={"id": "synthetic-file", "name": "draft.txt", "kind": "file", "size": 5})
                    else:
                        rr.fulfill(status=404, json={"detail": "fixture only"})

                context.route("**/*", route)
                page = context.new_page()
                timeline = []
                diagnostic_path = tmp_path / f"fenver-recovery-{width}-navigation.json"

                def record(event, value):
                    timeline.append({"event": event, "value": value})
                    diagnostic_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")

                def capture(label):
                    # A second Back can destroy the document while Playwright is
                    # waiting. Record what is still present, without mutating history.
                    try:
                        observed = page.evaluate("""() => {
                          const picker = document.getElementById("fileInput");
                          const scope = typeof composerScope === "function" ? composerScope() : null;
                          return {url: location.href, length: history.length, state: history.state,
                            layerDepth: typeof Layers === "undefined" ? null : Layers.depth(),
                            ready: scope && sameComposerScope(scope), assets: window.__ASSETS__,
                            bootReady: typeof idleEventStarted !== "undefined" && idleEventStarted,
                            pickerPresent: !!picker, pickerOwner: picker?.dataset.fixturePickerOwner || null,
                            pickerSession: picker?.dataset.fixturePickerSession || null,
                            menu: document.getElementById("attachMenu")?.className || null,
                            body: document.body?.innerText.slice(0, 200) || null};
                        }""")
                    except Exception as error:
                        observed = {"url": page.url, "evaluationError": str(error)}
                    observed["frames"] = [frame.url for frame in page.frames]
                    record(label, observed)
                    return observed

                def page_error(error):
                    errors.append(str(error))
                    record("pageerror", str(error))

                page.on("pageerror", page_error)
                page.on("framenavigated", lambda frame: record("navigation", frame.url) if frame == page.main_frame else None)
                page.on("console", lambda message: record("event", message.text)
                        if message.text.startswith("fixture-history:") else None)

                def track_http(event, request, status=None):
                    path = urlparse(request.url).path
                    if path in ("/app/", "/app/index.html", "/app/sw.js") or path.startswith("/v1/"):
                        record(event, {"method": request.method, "url": request.url, "status": status})

                page.on("request", lambda request: track_http("request", request))
                page.on("response", lambda response: track_http("response", response.request, response.status))
                page.on("requestfailed", lambda request: track_http("requestfailed", request))
                try:
                    # This wait observes the real end-of-boot version check. Do not
                    # stub it out: a different watermark should still navigate.
                    with page.expect_response(lambda response:
                            urlparse(response.url).path == "/app/sw.js" and
                            "build-check=" in urlparse(response.url).query and response.request.method == "GET") as build:
                        page.goto(origin + "/app/", wait_until="domcontentloaded")
                    build_response = build.value
                    assert build_response.status == 200
                    live = re.search(r'const V = "([^"]+)"', build_response.text()).group(1)
                    assert live == "fixture", live
                    page.wait_for_function("""() => {
                        const scope = composerScope();
                        return document.readyState === "complete" && idleEventStarted &&
                            sameComposerScope(scope) && attachmentDraftReady(scope) &&
                            confirmedHistoryRevision(messageScope(), state.messages) === "a".repeat(64);
                    }""")
                    assert page.evaluate("window.__ASSETS__") == live
                    assert page.url == origin + "/app/"
                    capture("version-checked stable boot")
                    playwright.expect(page.locator("#authModal")).to_be_hidden()
                    playwright.expect(page.locator(".msg-body").first).to_contain_text("old question")
                    # Ordinary settled rendering must still follow the measured bottom.
                    page.evaluate("""() => {
                        document.getElementById("messages").scrollTop = 0;
                        renderMessages();
                    }""")
                    page.wait_for_function("""() => {
                        const host = document.getElementById("messages");
                        return host.scrollHeight > host.clientHeight &&
                            host.scrollHeight - host.clientHeight - host.scrollTop <= 1;
                    }""")
                    capture("boot and ordinary settled render")
                    button = page.locator("#historyConflictRecovery")
                    playwright.expect(button).to_be_hidden()
                    # Exercise the actual attachment menu and picker admission. Some headless
                    # mobile Chromium configurations do not report the OS chooser event.
                    # Observe the real hidden input click and its captured scope, then
                    # supply a real File via Playwright (the normal browser change event).
                    # No direct draft mutation or replacement of the application's picker.
                    page.wait_for_function("sameComposerScope(composerScope()) && attachmentDraftReady(composerScope())")
                    page.evaluate("""() => {
                        const input = document.getElementById("fileInput");
                        for (const name of ["popstate","pagehide"]) window.addEventListener(name, () =>
                            console.log("fixture-history:" + JSON.stringify({name,url:location.href,
                                length:history.length,state:history.state})));
                        input.addEventListener("click", () => {
                            console.log("fixture-history:" + JSON.stringify({name:"picker-click",
                                url:location.href,length:history.length,state:history.state}));
                            const scope = attachmentPickers.get(input);
                            if (scope && attachmentScopeCurrent(scope)) {
                                input.dataset.fixturePickerOwner = scope.owner;
                                input.dataset.fixturePickerSession = scope.sid;
                                input.dataset.fixturePickerEpoch = String(scope.attachmentEpoch);
                            }
                        }, {once:true});
                        // Observe the actual File before the registered application handler
                        // clears the input and hands it to uploadAttachmentBatch.
                        input.addEventListener("change", () => {
                            const file = input.files[0];
                            if (file) {
                                input.dataset.fixtureFileName = file.name;
                                input.dataset.fixtureFileSize = String(file.size);
                                file.text().then(text => input.dataset.fixtureFileText = text);
                            }
                        }, {capture:true,once:true});
                    }""")
                    choosers = []
                    page.on("filechooser", lambda chooser: choosers.append(chooser))
                    attach, pick = page.locator("#attachBtn"), page.locator("#pickFile")
                    initial_history = capture("before opening attachment menu")
                    assert initial_history["state"] == {"layers": []}, initial_history
                    try:
                        if width < 860:
                            attach.tap()
                        else:
                            attach.click()
                        playwright.expect(page.locator("#attachMenu")).to_be_visible()
                        opened_history = capture("attachment menu open")
                        assert opened_history["url"] == initial_history["url"], opened_history
                        assert opened_history["state"] == {"layers": ["attachMenu"]}, opened_history
                        assert opened_history["length"] == initial_history["length"] + 1, opened_history
                        if width < 860:
                            pick.tap()
                        else:
                            pick.click()
                        capture("file action clicked")
                        file_input = page.locator("#fileInput")
                        playwright.expect(file_input).to_have_attribute("data-fixture-picker-owner", OWNER)
                        playwright.expect(file_input).to_have_attribute("data-fixture-picker-session", sid)
                        assert page.evaluate("""() => {
                            const input = document.getElementById("fileInput");
                            const scope = attachmentPickers.get(input);
                            return !!scope && attachmentScopeCurrent(scope) &&
                                String(scope.attachmentEpoch) === input.dataset.fixturePickerEpoch;
                        }""")
                        playwright.expect(page.locator("#attachMenu")).to_be_hidden()
                        closed_history = capture("attachment menu closed")
                        assert closed_history["url"] == initial_history["url"], closed_history
                        assert closed_history["state"] == {"layers": []}, closed_history
                        assert closed_history["layerDepth"] == 0 and closed_history["ready"], closed_history
                        assert closed_history["length"] == opened_history["length"], closed_history
                        assert closed_history["pickerOwner"] == OWNER and closed_history["pickerSession"] == sid, closed_history
                        fixture_file = {"name": "draft.txt", "mimeType": "text/plain", "buffer": b"draft"}
                        if choosers:
                            assert choosers[-1].element.get_attribute("id") == "fileInput"
                            choosers[-1].set_files(fixture_file)
                        else:
                            file_input.set_input_files(fixture_file)
                        playwright.expect(file_input).to_have_attribute("data-fixture-file-name", "draft.txt")
                        playwright.expect(file_input).to_have_attribute("data-fixture-file-size", "5")
                        playwright.expect(file_input).to_have_attribute("data-fixture-file-text", "draft")
                        playwright.expect(page.locator("#attRow")).to_contain_text("draft.txt")
                        page.wait_for_function("state.pending.some(a=>a.id==='synthetic-file') && !attachmentOperationsBusy()")
                        assert ("POST", "/v1/uploads") in writes
                        capture("scoped file upload complete")
                    except Exception:
                        observed = capture("attachment failure")
                        try:
                            page.screenshot(path=str(tmp_path / f"fenver-recovery-{width}-attachment-failure.png"))
                        except Exception as screenshot_error:
                            record("screenshot error", str(screenshot_error))
                        print("Attachment failure diagnostic:", json.dumps({"observed": observed, "timeline": timeline}, ensure_ascii=False))
                        raise
                    editor = page.locator("#input")
                    editor.fill("保留草稿")
                    editor.blur()
                    page.evaluate("document.querySelector('#messages').scrollTop=150")
                    current.update(rows=changed, rev="b" * 64)
                    page.evaluate("pollIdleEvents()")
                    playwright.expect(button).to_be_visible()
                    capture("known history conflict")
                    playwright.expect(page.locator("#sendBtn")).to_be_disabled()
                    playwright.expect(page.locator(".msg-body").first).to_contain_text("old question")
                    assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") is None
                    snapshot = list(writes)
                    current["fail"] = True
                    if width < 860:
                        button.tap()
                    else:
                        button.focus()
                        button.press("Enter")
                    playwright.expect(page.locator("#statusHint")).to_contain_text("刷新未完成")
                    playwright.expect(button).to_be_visible()
                    playwright.expect(editor).to_have_value("保留草稿")
                    playwright.expect(page.locator("#attRow")).to_contain_text("draft.txt")
                    current["fail"] = False
                    if width < 860:
                        button.tap()
                    else:
                        button.click()
                    playwright.expect(button).to_be_hidden()
                    playwright.expect(page.locator(".msg-body").first).to_contain_text("new question")
                    playwright.expect(editor).to_have_value("保留草稿")
                    playwright.expect(page.locator("#attRow")).to_contain_text("draft.txt")
                    playwright.expect(page.locator("#sendBtn")).to_be_enabled()
                    assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") == "b" * 64
                    assert page.evaluate("document.querySelector('#messages').scrollTop") == 150
                    assert len(history_reads) >= 4 and all(m == "GET" and owner == OWNER for m, owner in history_reads)
                    assert writes == snapshot, writes
                    assert not errors, errors
                    capture("history recovery complete")
                    page.screenshot(path=str(tmp_path / f"fenver-recovery-{width}.png"))
                except Exception:
                    observed = capture("browser scenario failure")
                    try:
                        page.screenshot(path=str(tmp_path / f"fenver-recovery-{width}-failure.png"))
                    except Exception as screenshot_error:
                        record("screenshot error", str(screenshot_error))
                    print("Browser scenario diagnostic:", json.dumps(
                        {"observed": observed, "timeline": timeline}, ensure_ascii=False))
                    raise
                finally:
                    context.close()
        finally:
            browser.close()


def test_protected_history_warning_and_ack_real_browser(tmp_path):
    """Actual DOM: reopen the protected history, verify an edit before committing it.

    Synthetic route responses intentionally model an invalid reply. No request
    can leave the fixture origin, and the only admitted writes are explicit
    edits of the synthetic session.
    """
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Chromium history policy verification requires Playwright")
        pytest.skip("Playwright not installed")

    origin = "https://fenver-history-policy-fixture.invalid"
    owner = "fixture-history-owner"
    sid = "11111111-1111-4111-8111-111111111111"
    title = "历史保护验收"
    summary = {"session_id": sid, "title": title, "model": "synthetic-model",
               "created_at": "2026-12-27T00:00:00Z"}
    row = {"role": "user", "content": "synthetic original",
           "message_ref": "22222222-2222-4222-8222-222222222222"}
    current = {"rows": [row], "revision": None, "good_ack": False}
    writes, reads, denied, errors = [], [], [], []
    history_path = f"/v1/sessions/{sid}"
    replacement_path = history_path + "/messages"
    valid = "a" * 64
    draft = "保留未发送的合成草稿"
    warning = re.compile("暂时无法编辑或删除消息.*重新打开会话")

    with playwright.sync_playwright() as pw:
        executable = Path(os.environ.get("FENVER_QA_CHROMIUM_EXECUTABLE") or
                          pw.chromium.executable_path)
        if not executable.is_file():
            if required:
                pytest.fail("Required Chromium executable unavailable")
            pytest.skip("Chromium executable unavailable")
        browser = pw.chromium.launch(executable_path=str(executable), headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900},
                                      service_workers="block", reduced_motion="reduce")
        try:
            context.add_init_script("""
localStorage.setItem('currentId', 'fixture-history-owner');
localStorage.setItem('identities', JSON.stringify([{userId:'fixture-history-owner',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'synthetic-model'}]));
""")

            def route(rr):
                request = rr.request
                target = urlparse(request.url)
                path = unquote(target.path)
                if f"{target.scheme}://{target.netloc}" != origin:
                    denied.append(request.url)
                    rr.abort()
                    return
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        rr.fulfill(status=404, body="")
                    else:
                        typ = ("text/html; charset=utf-8" if name == "index.html" else
                               mimetypes.guess_type(name)[0] or "application/octet-stream")
                        rr.fulfill(content_type=typ, body=_recovery_fixture_asset_bytes(asset))
                    return
                if request.method not in ("GET", "HEAD"):
                    writes.append((request.method, path, request.post_data_json
                                   if path == replacement_path else None))
                if request.method == "GET" and path == "/v1/auth/me":
                    rr.fulfill(json={"username": "合成验收", "user_id": owner, "role": "user"})
                elif request.method == "GET" and path == "/v1/models":
                    rr.fulfill(json={"models": [{"id": "synthetic-model", "name": "fixture model",
                                                "usable": True, "supports_vision": False}],
                                     "default": "synthetic-model", "presets": {}})
                elif request.method == "GET" and path == "/v1/sessions":
                    rr.fulfill(json={"sessions": [summary]})
                elif request.method == "GET" and path == history_path:
                    reads.append(request.headers.get("x-fenver-expected-owner"))
                    headers = {"X-Fenver-History-Write-Policy": "revision-required"}
                    if current["revision"] is not None:
                        headers["X-Fenver-History-Revision"] = current["revision"]
                    # Neither a JSON revision nor a contradictory JSON policy is
                    # authoritative: the real API must use the response headers.
                    rr.fulfill(headers=headers, json={**summary, "messages": current["rows"],
                                                       "historyRevision": valid,
                                                       "historyRevisionRequired": False})
                elif request.method == "PUT" and path == replacement_path:
                    if current["good_ack"]:
                        current.update(rows=[{**row, "content": "synthetic saved",
                                              "message_ref": "33333333-3333-4333-8333-333333333333"}],
                                       revision="c" * 64)
                    rr.fulfill(status=200, json={"status": "updated",
                                                 "count": 1 if current["good_ack"] else 0})
                else:
                    rr.fulfill(status=404, json={"detail": "fixture only"})

            context.route("**/*", route)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            expect = playwright.expect
            with page.expect_response(lambda r: urlparse(r.url).path == "/app/sw.js"
                                      and "build-check=" in urlparse(r.url).query) as build:
                page.goto(origin + "/app/", wait_until="domcontentloaded")
            assert build.value.status == 200
            assert 'const V = "fixture"' in build.value.text()
            page.wait_for_function("""() => document.readyState === "complete" && idleEventStarted &&
                sameComposerScope(composerScope()) && attachmentDraftReady(composerScope())""")
            assert page.url == origin + "/app/"
            expect(page.locator("#authModal")).to_be_hidden()
            expect(page.locator(".msg-body")).to_have_text(row["content"])
            status, composer = page.locator("#statusHint"), page.locator("#input")
            expect(status).to_be_visible()
            expect(status).to_have_text(warning)
            assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") is None

            composer.fill(draft)
            composer.blur()

            def reopen(revision):
                """Click the real session row, wait for the new scoped read to settle."""
                current["revision"] = revision
                before = page.evaluate("messageScope().epoch")
                with page.expect_response(lambda r: urlparse(r.url).path == history_path
                                          and r.request.method == "GET"):
                    page.locator("#sessionGroups .sb-item.active .title").click()
                page.wait_for_function("""epoch => messageScope().epoch > epoch &&
                    sameComposerScope(composerScope()) && attachmentDraftReady(composerScope())""",
                                       arg=before)
                expect(composer).to_have_value(draft)
                expect(page.locator(".msg-body")).to_have_text(row["content"])

            reopen("malformed")
            expect(status).to_have_text(warning)
            assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") is None
            reopen(valid)
            expect(status).to_have_text("")
            assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") == valid
            assert writes == [], writes

            def open_edit(text):
                # Actual keyboard message menu and visible edit button.
                page.locator(".msg").press("Shift+F10")
                edit = page.locator('.msg [data-act="edit"]')
                expect(edit).to_be_visible()
                edit.click()
                box = page.locator(".msg .edit-box")
                expect(box).to_have_value(row["content"])
                box.fill(text)
                return box

            edit_text = "synthetic unsaved"
            box = open_edit(edit_text)
            with page.expect_response(lambda r: urlparse(r.url).path == replacement_path
                                      and r.request.method == "PUT"):
                box.press("Enter")
            expect(status).to_have_text(re.compile("修改结果未确认.*重新打开会话"))
            expect(box).to_have_value(edit_text)
            expect(composer).to_have_value(draft)
            # Read-only inspection confirms the authoritative local transcript is
            # not replaced by the draft just because an HTTP 200 arrived.
            assert page.evaluate("state.messages[0].content") == row["content"]
            assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") is None
            assert writes == [("PUT", replacement_path, {
                "base_revision": valid, "messages": [{"role": "user", "content": edit_text}]})]
            box.press("Enter")
            expect(status).to_have_text(re.compile("历史版本尚未确认.*重新打开会话"))
            expect(box).to_have_value(edit_text)
            assert len(writes) == 1, writes

            # The user deliberately reopens and edits again. Only the fresh
            # read's revision can be used for a genuinely acknowledged save.
            reopen("b" * 64)
            current["good_ack"] = True
            box = open_edit("synthetic saved")
            with page.expect_response(lambda r: urlparse(r.url).path == replacement_path
                                      and r.request.method == "PUT"):
                box.press("Enter")
            expect(status).to_have_text("已保存修改，未发送")
            expect(page.locator(".msg-body")).to_have_text("synthetic saved")
            expect(page.locator(".edit-box")).to_have_count(0)
            expect(composer).to_have_value(draft)
            assert page.evaluate("confirmedHistoryRevision(messageScope(),state.messages)") == "c" * 64
            assert writes[1:] == [("PUT", replacement_path, {
                "base_revision": "b" * 64, "messages": [{"role": "user", "content": "synthetic saved"}]})]
            assert len(reads) >= 5 and all(value == owner for value in reads), reads
            assert not denied and not errors, (denied, errors)
            page.screenshot(path=str(tmp_path / "fenver-history-policy-ack.png"))
        except Exception:
            if "page" in locals():
                try:
                    page.screenshot(path=str(tmp_path / "fenver-history-policy-ack-failure.png"))
                except Exception:
                    pass
            print("History policy fixture diagnostic:", json.dumps(
                {"writes": writes, "reads": reads, "denied": denied, "errors": errors},
                ensure_ascii=False))
            raise
        finally:
            context.close()
            browser.close()


@pytest.mark.parametrize("engine", ENGINES)
def test_message_menu_keyboard_focus_real_browser(engine):
    """Real DOM focus/keyboard dispatch, with the shipping template and menu handlers.

    The surrounding fixture has no backend or account, and allows no network.
    This is browser evidence, not physical keyboard, touch or screen reader QA.
    """
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"

    def unavailable(reason):
        if required:
            pytest.fail(f"Required {engine} message keyboard validation unavailable: {reason}")
        pytest.skip(f"{engine} message keyboard validation remains unverified: {reason}")

    try:
        import playwright.sync_api as playwright
    except ImportError:
        unavailable("Playwright not installed")

    start = HTML.index('<template id="msgTpl">')
    template = HTML[start:HTML.index("</template>", start) + len("</template>")]
    hidden_rule = re.search(r"\.hidden\s*\{[^}]+\}", CSS).group()
    functions = JS[JS.index("function closeMessageMenu("):JS.index("function messageNode(")]
    events = JS[JS.index('  document.addEventListener("pointerdown", (e) => {\n    if (openMessageMenu'):
                JS.index("\n}\n\nasync function exportCurrent()")]

    with playwright.sync_playwright() as pw:
        browser_type = getattr(pw, engine)
        executable = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
                          or browser_type.executable_path)
        if not executable.is_file():
            unavailable(f"{engine} binary not installed")
        browser = browser_type.launch(executable_path=str(executable), headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900},
                                      service_workers="block", reduced_motion="reduce")
        denied, errors = [], []
        try:
            def deny(route):
                denied.append(route.request.url)
                route.abort()

            context.route("**/*", deny)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_content(f"<style>{hidden_rule}</style><aside id='sidebar'></aside>"
                             "<input id='before' aria-label='before'><main id='host'></main>"
                             "<textarea id='after' aria-label='after'></textarea>" + template)
            page.add_script_tag(content="""
const $=id=>document.getElementById(id);
let openMessageMenu=null, layerEscapes=0, sidebarPointerOpening=false, sidebarKeyboardNavigation=false;
const Layers={closeTop(){layerEscapes++;}};
const m={role:'assistant',content:'synthetic message'};
const state={messages:[m],streaming:false}, messageScope=()=>({}), sameMessageScope=()=>true;
""" + functions + events + """
const node=$('msgTpl').content.firstElementChild.cloneNode(true);
node.querySelector('.msg-body').textContent=m.content;
const tools=node.querySelector('.msg-tools');
tools.querySelectorAll('button').forEach(b=>{
  b.classList.toggle('hidden', !['select','copy'].includes(b.dataset.act));
});
$('host').appendChild(node);
bindMessageMenu(node,m,0,tools);
""")
            expect = playwright.expect
            message = page.locator(".msg")
            menu = page.locator(".msg-tools")
            first = menu.locator('[data-act="select"]')
            second = menu.locator('[data-act="copy"]')
            after = page.locator("#after")
            before = page.locator("#before")

            message.focus()
            page.keyboard.press("Shift+F10")
            expect(menu).to_be_visible()
            expect(first).to_be_focused()
            # Re-enter already-visible actions from the message itself.
            message.focus()
            page.keyboard.press("Shift+F10")
            expect(first).to_be_focused()
            # Chromium uses actual Tab navigation. Programmatic focus moves in
            # WebKit also exercise real focusin/out, without assuming its
            # platform-specific default for including buttons in Tab traversal.
            if engine == "chromium":
                page.keyboard.press("Tab")
            else:
                second.focus()
            expect(second).to_be_focused()
            expect(menu).to_be_visible()
            if engine == "chromium":
                page.keyboard.press("Tab")
            else:
                after.focus()
            expect(after).to_be_focused()
            expect(menu).to_be_hidden()
            page.keyboard.press("Escape")
            expect(after).to_be_focused()
            assert page.evaluate("layerEscapes") == 1

            # Escape from an action returns to its owning message.
            message.focus()
            page.keyboard.press("Shift+F10")
            expect(first).to_be_focused()
            page.keyboard.press("Escape")
            expect(message).to_be_focused()
            expect(menu).to_be_hidden()

            # A pointer-opened menu need not acquire focus. A subsequent
            # asynchronous action close(true) must leave a separate input alone.
            before.focus()
            message.dispatch_event("contextmenu", {"bubbles": True, "cancelable": True,
                                                    "detail": 1})
            expect(menu).to_be_visible()
            expect(before).to_be_focused()
            page.evaluate("closeMessageMenu(true)")
            expect(before).to_be_focused()
            expect(menu).to_be_hidden()
            message.dispatch_event("contextmenu", {"bubbles": True, "cancelable": True,
                                                    "detail": 1})
            expect(menu).to_be_visible()
            after.focus()
            expect(menu).to_be_hidden()
            expect(after).to_be_focused()
            assert not errors, errors
            assert not denied, denied
        finally:
            context.close()
            browser.close()


@pytest.mark.parametrize("engine", ENGINES)
def test_stream_terminal_reading_anchor_real_browser(engine):
    """Shipping settled renderer, real DOM reflow with synthetic rows/no network.

    The stream callback and deferred history GET are exercised by the Node
    test_web_stream_reading_anchor contract. This isolates actual browser geometry.
    """
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"

    def unavailable(reason):
        if required:
            pytest.fail(f"Required {engine} scroll anchor validation unavailable: {reason}")
        pytest.skip(f"{engine} scroll anchor validation remains unverified: {reason}")

    try:
        import playwright.sync_api as playwright
    except ImportError:
        unavailable("Playwright not installed")

    renderer = JS[JS.index("function renderMessages("):JS.index("function emptyState(")]
    with playwright.sync_playwright() as pw:
        browser_type = getattr(pw, engine)
        executable = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
                          or browser_type.executable_path)
        if not executable.is_file():
            unavailable(f"{engine} binary not installed")
        browser = browser_type.launch(executable_path=str(executable), headless=True)
        context = browser.new_context(viewport={"width": 390, "height": 844},
                                      service_workers="block", reduced_motion="reduce")
        denied, errors = [], []
        try:
            def deny(route):
                denied.append(route.request.url)
                route.abort()

            context.route("**/*", deny)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_content("<style>#messages{height:300px;overflow-y:auto;} .msg{height:100px;}</style>"
                             "<main id='messages'></main>")
            page.add_script_tag(content="""
const $=id=>document.getElementById(id);
const previous=Array.from({length:7},(_,i)=>({role:i%2?'assistant':'user',
 message_ref:'old-'+i,content:'message '+i}));
const state={messages:previous};
const closeMessageMenu=()=>{},syncTopTitle=()=>{},composerScope=()=>({}),
 pendingChatRows=()=>[],mountOrphanedAnsweredEditDrafts=()=>{},
 renderSuggestions=()=>{},renderPendingChatRows=()=>{},renderContextRing=()=>{};
function messageNode(m,i){
 const node=document.createElement('article');node.className='msg';node.dataset.index=String(i);
 node.textContent=m.content;node.style.height=m.content==='expanded'? '170px':'100px';return node;
}
""" + renderer)
            result = page.evaluate("""async () => {
                const host=$('messages');
                const repaint = () => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                const y=i=>host.querySelector('.msg[data-index="'+i+'"]').getBoundingClientRect().top;
                const bottom=()=>host.scrollHeight-host.clientHeight-host.scrollTop;
                renderMessages();await repaint();const defaultBottom=bottom();
                host.scrollTop=260;await repaint();const oldY=y(2);
                state.messages=[{...previous[0],content:'expanded'},previous[1],
                  {role:'assistant',message_ref:'event',content:'background result'},...previous.slice(2)];
                renderMessages(false,previous);await repaint();
                const reading={oldY,newY:y(3),top:host.scrollTop};
                host.scrollTop=host.scrollHeight;await repaint();
                const before=state.messages;
                state.messages=[...before,{role:'assistant',message_ref:'result',content:'final'}];
                renderMessages(false,before);await repaint();
                return {defaultBottom,reading,finalBottom:bottom()};
            }""")
            assert result["defaultBottom"] <= 1
            assert abs(result["reading"]["oldY"] - result["reading"]["newY"]) <= 1, result
            assert abs(result["reading"]["top"] - 430) <= 1, result
            assert result["finalBottom"] <= 1
            assert not errors, errors
            assert not denied, denied
        finally:
            context.close()
            browser.close()


@pytest.mark.parametrize("engine", ENGINES)
def test_desktop_empty_heading_and_message_action_declutter(tmp_path, engine):
    """Real Web entry: no deck fallback, accessible identity row and distinct rating/reaction."""
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    def unavailable(reason):
        if required:
            pytest.fail(f"Required {engine} action validation unavailable: {reason}")
        pytest.skip(reason)
    try:
        import playwright.sync_api as playwright
    except ImportError:
        unavailable("Playwright not installed")
    with playwright.sync_playwright() as pw:
        browser_type = getattr(pw, engine)
        executable = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
                          or browser_type.executable_path)
        if not executable.is_file():
            unavailable(f"{engine} binary not installed")
        browser = browser_type.launch(executable_path=str(executable), headless=True)
        origin = "https://fenver-actions-fixture.invalid"
        sid = "decd2e0e-a91c-4ddd-a17a-a645ad44eae8"
        session = {"session_id": sid, "title": "新对话", "model": "synthetic-model",
                   "created_at": "2026-12-27T00:00:00Z", "messages": []}
        try:
            # A real desktop pointer at the user's narrow window size is not
            # a touch device. Firefox lacks Playwright mobile emulation.
            layouts = ((1447, 889, False), (719, 889, False))
            if engine != "firefox":
                layouts += ((390, 844, True),)
            for width, height, touch in layouts:
                context = browser.new_context(viewport={"width": width, "height": height},
                    **({"is_mobile": True, "has_touch": True} if touch else {}),
                    service_workers="block", reduced_motion="reduce", timezone_id="Asia/Shanghai")
                writes, denied, errors = [], [], []
                def route(r):
                    req = r.request
                    if req.url.startswith(f"blob:{origin}/"):
                        r.continue_(); return
                    target = urlparse(req.url)
                    path = unquote(target.path)
                    if f"{target.scheme}://{target.netloc}" != origin:
                        denied.append(req.url); r.abort(); return
                    if path.startswith("/app/"):
                        name = path[len("/app/"):] or "index.html"
                        asset = (STATIC / name).resolve()
                        if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                            r.fulfill(status=404, body=""); return
                        if name == "index.html":
                            r.fulfill(content_type="text/html; charset=utf-8",
                                body=asset.read_text(encoding="utf-8").replace("__ASSET_TOKEN__", "fixture"))
                        elif name == "home-deck.js":
                            # Explicit no-deck fallback (production can lack a
                            # valid deck on an older/cached client).
                            r.fulfill(content_type="application/javascript", body="")
                        elif name == "sw.js":
                            r.fulfill(content_type="application/javascript", body='const V="fixture";')
                        else:
                            r.fulfill(content_type=mimetypes.guess_type(name)[0] or
                                      "application/octet-stream", body=asset.read_bytes())
                        return
                    if req.method not in ("GET", "HEAD"):
                        writes.append((req.method, path, req.post_data_json))
                    headers = {}
                    status = 200
                    if path == "/v1/auth/me":
                        payload = {"username": "合成验收", "user_id": "fixture-owner", "role": "user"}
                    elif path == "/v1/auth/avatar":
                        headers["X-Fenver-Avatar-Owner"] = "fixture-owner"
                        payload = {"preset_id": "moon", "editable": True, "custom": False, "revision": "r-"+"a"*32}
                    elif path == "/v1/models":
                        payload = {"models": [{"id": "synthetic-model", "name": "deepseek-flash",
                                    "usable": True, "supports_vision": False}],
                                    "default": "synthetic-model", "presets": {}}
                    elif path == "/v1/tasks":
                        payload = {"tasks": []}
                    elif path == "/v1/sessions" and req.method == "POST":
                        payload = session
                    elif path == "/v1/sessions":
                        payload = {"sessions": [session]}
                    elif path == f"/v1/sessions/{sid}":
                        payload = session
                    elif path == f"/v1/sessions/{sid}/messages/ref-a/reaction":
                        assert req.method == "PUT"
                        payload = {"message_ref": "ref-a", "reaction": req.post_data_json["emoji"]}
                    elif path == "/v1/feedback/scoped":
                        assert req.method == "POST"
                        payload = {"status": "success", "replayed": False, **req.post_data_json}
                    else:
                        payload, status = {"detail": "fixture endpoint blocked"}, 404
                    r.fulfill(status=status, headers=headers, json=payload)
                context.route("**/*", route)
                page = context.new_page()
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(origin + "/app/", wait_until="domcontentloaded")
                expect = playwright.expect
                expect(page.locator("#authModal")).to_be_hidden()
                expect(page.locator("#userName")).to_have_text("合成验收")
                expect(page.locator("#sessionGroups .sb-item.active")).to_have_count(1)
                heading = page.locator(".empty-state")
                expect(heading.locator("p")).to_have_text("开始一段对话")
                if not touch:
                    pane = page.locator("#messages").bounding_box()
                    h = heading.bounding_box()
                    assert abs((h["x"] + h["width"]/2) - (pane["x"] + pane["width"]/2)) <= 2, (h,pane)
                    assert abs((h["y"] + h["height"]/2) - (pane["y"] + pane["height"]/2)) <= 2, (h,pane)
                    page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-plain-centered.png"))
                if width <= 860:
                    page.locator("#openSidebar").click()
                row = page.locator("#whoRow")
                expect(row).to_be_visible()
                assert row.locator(".who-cta,.who-gear").count() == 0
                expect(row).to_have_accessible_name("合成验收 打开设置")
                row.focus()
                page.keyboard.press("Enter")
                expect(page.locator("#settings")).to_be_visible()
                page.locator("#closeSettings").click()
                expect(page.locator("#settings")).to_be_hidden()

                # Exercise actual messageNode/renderMessages and both
                # ownership-gated transports with isolated synthetic rows.
                page.evaluate("""() => {
                    state.messages = [
                      {role:'user', content:'Synthetic user'},
                      {role:'assistant', content:'Synthetic answer', message_ref:'ref-a', message_id:'id-a', created_at:'2026-12-31T16:01:02.123456+00:00'}
                    ];
                    renderMessages();
                }""")
                # There are no reaction buttons on the legacy user row.
                # The first keyboard action must skip the desktop-only
                # hidden selection button, while touch keeps that action.
                user = page.locator(".msg.user")
                user.focus()
                page.keyboard.press("Shift+F10")
                first_action = "select" if touch else "copy"
                expect(user.locator(f'[data-act="{first_action}"]')).to_be_focused()
                page.keyboard.press("Escape")
                expect(user).to_be_focused()
                message = page.locator(".msg.assistant")
                stamp = message.locator("time")
                expect(user.locator("time")).to_have_count(0)
                expect(stamp).to_have_attribute("datetime", "2026-12-31T16:01:02.123456+00:00")
                expect(stamp).to_be_hidden()
                before = message.bounding_box()
                if not touch:
                    message.hover()
                    expect(stamp).to_be_visible()
                    expect(stamp).to_have_text("2027-01-01 00:01:02")
                    assert message.bounding_box() == before
                    page.mouse.move(0, 0)
                    expect(stamp).to_be_hidden()
                tools = message.locator(".msg-tools")
                message.focus()
                page.keyboard.press("Shift+F10")
                expect(tools).to_be_visible()
                expect(stamp).to_be_visible()
                expect(stamp).to_have_text("2027-01-01 00:01:02")
                select = tools.locator('[data-act="select"]')
                if touch:
                    expect(select).to_be_visible()
                else:
                    expect(select).to_be_hidden()
                good = tools.locator('[data-act="good"]')
                bad = tools.locator('[data-act="bad"]')
                expect(good).to_be_hidden()
                expect(bad).to_be_hidden()
                # Ordinary emoji-like changes only the conversation reaction;
                # it must not submit private memory/model feedback.
                thumbs = tools.locator('[data-emoji="👍"]')
                thumbs.click()
                expect(message.locator(".msg-reaction-badge")).to_have_text("👍")
                calls = [(m,p,b) for m,p,b in writes if p.endswith("/reaction") or p == "/v1/feedback/scoped"]
                assert calls == [("PUT", f"/v1/sessions/{sid}/messages/ref-a/reaction", {"emoji": "👍"})]
                message.focus()
                page.keyboard.press("Shift+F10")
                disclosure = tools.locator("details.msg-feedback")
                expect(disclosure.locator("summary")).to_be_visible()
                if engine == "chromium":
                    disclosure.locator("summary").press("Enter")
                else:
                    disclosure.locator("summary").click()
                expect(good).to_be_visible()
                expect(bad).to_be_visible()
                page.screenshot(path=str(tmp_path / f"fenver-{engine}-{width}-rating-disclosure.png"))
                good.click()
                expect(message.locator(".msg-reaction-badge")).to_have_text("👍")
                page.wait_for_function("state.messages[1].feedback===1")
                calls = [(m,p,b) for m,p,b in writes if p.endswith("/reaction") or p == "/v1/feedback/scoped"]
                assert calls[-1] == ("POST", "/v1/feedback/scoped",
                    {"session_id":sid,"message_ref":"ref-a","message_id":"id-a","rating":1})
                assert len(calls) == 2
                message.focus()
                page.keyboard.press("Shift+F10")
                expect(good).to_be_hidden()
                disclosure.locator("summary").click()
                expect(good).to_have_attribute("aria-pressed", "true")
                good.click()
                assert len([1 for _,p,_ in writes if p == "/v1/feedback/scoped"]) == 1
                assert not denied and not errors, (denied,errors)
                context.close()
        finally:
            browser.close()


@pytest.mark.parametrize("engine", ("chromium", "webkit"))
def test_readonly_display_canonical_message_real_browser(engine):
    """Actual shipping conversation view with a synthetic typed history row.

    The ordinary original remains visible and is the copy/reply source.
    No live backend, account, model, or new network action is involved.
    """
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Playwright required for readonly display fixture")
        pytest.skip("Playwright not installed")
    origin = "https://fenver-readonly-message-fixture.invalid"
    sid = "11111111-1111-4111-8111-111111111111"
    owner = "synthetic-readonly"
    summary = {"session_id": sid, "title": "合成会话", "model": "fixture-model",
               "created_at": "2026-12-27T00:00:00Z"}
    display = {"version": 1, "type": "List", "items": ["薄荷", "罗勒"]}
    def row(n, role, content, **extra):
        result = {"role": role, "content": content,
                  "message_ref": f"00000000-0000-4000-8000-{n:012d}",
                  "reaction": None, "created_at": "2026-12-27T01:02:03+00:00", **extra}
        if role == "assistant":
            result["message_id"] = f"10000000-0000-4000-8000-{n:012d}"
        return result
    rows = [
        row(1, "user", "请整理植物", readonly_display=display),
        row(2, "assistant", "完整原文保留", readonly_display=display),
        row(3, "assistant", "未知版本仍显示原文", readonly_display={**display, "version": 2}),
        row(4, "assistant", "没有结构数据的旧回复"),
    ]
    with playwright.sync_playwright() as pw:
        browser_type = getattr(pw, engine)
        executable = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
                          or browser_type.executable_path)
        if not executable.is_file():
            if required:
                pytest.fail(f"Required {engine} binary unavailable")
            pytest.skip(f"{engine} binary not installed")
        browser = browser_type.launch(executable_path=str(executable), headless=True)
        context = browser.new_context(viewport={"width": 390 if engine == "webkit" else 1440,
                                                 "height": 900},
                                      service_workers="block", reduced_motion="reduce")
        writes, errors = [], []
        try:
            context.add_init_script("""
localStorage.setItem('currentId', 'synthetic-readonly');
localStorage.setItem('identities', JSON.stringify([{userId:'synthetic-readonly',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'fixture-model'}]));
Object.defineProperty(navigator, 'clipboard', {value:{writeText:async text=>{
 window.fixtureCopied=text;
}}});
""")
            def respond(route):
                request = route.request
                url = urlparse(request.url)
                path = unquote(url.path)
                if f"{url.scheme}://{url.netloc}" != origin:
                    route.abort()
                    return
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        route.fulfill(status=404, body="")
                    else:
                        mime = ("text/html; charset=utf-8" if name == "index.html" else
                                mimetypes.guess_type(name)[0] or "application/octet-stream")
                        route.fulfill(content_type=mime, body=_recovery_fixture_asset_bytes(asset))
                    return
                if request.method not in ("GET", "HEAD"):
                    writes.append((request.method, path))
                if path == "/v1/auth/me":
                    route.fulfill(json={"username": "合成验收", "user_id": owner, "role": "user"})
                elif path == "/v1/models":
                    route.fulfill(json={"models": [{"id": "fixture-model", "name": "fixture",
                        "usable": True, "supports_vision": False}], "default": "fixture-model", "presets": {}})
                elif path == "/v1/sessions":
                    route.fulfill(json={"sessions": [summary]})
                elif path == f"/v1/sessions/{sid}":
                    route.fulfill(headers={"X-Fenver-History-Revision": "a" * 64},
                                  json={**summary, "messages": rows})
                else:
                    route.fulfill(status=404, json={"detail": "fixture only"})
            context.route("**/*", respond)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/app/", wait_until="load")
            page.wait_for_function("state.messages.length === 4 && state.composerReady")
            expect = playwright.expect
            answer = page.locator(".msg[data-index='1']")
            body = answer.locator(".msg-body")
            expect(body).to_have_text("完整原文保留")
            expect(page.locator(".msg-readonly-display")).to_have_count(1)
            section = answer.locator(".msg-readonly-display")
            expect(section.locator(".readonly-display-content")).not_to_be_visible()
            start_writes = list(writes)
            section.locator("summary").click()
            expect(section.get_by_role("listitem")).to_have_text(["薄荷", "罗勒"])
            expect(body).to_have_text("完整原文保留")
            # Use the real product handlers, with only the clipboard destination
            # replaced by a synthetic fixture. The structured view is separate.
            assert page.evaluate("""async () => {
                const m=state.messages[1], node=document.querySelector('.msg[data-index="1"]');
                await onTool("copy",1,node.querySelector('[data-act="copy"]'),m,messageScope());
                quoteMessage(m,node);
                return window.fixtureCopied === m.content && replyDraft.excerpt === m.content;
            }""")
            assert writes == start_writes
            assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
            await_values = page.evaluate(f"switchSession('{sid}')")
            assert await_values is None
            expect(page.locator(".msg-readonly-display")).to_have_count(1)
            expect(page.locator(".msg[data-index='1'] .msg-body")).to_have_text("完整原文保留")
            assert not errors
        finally:
            context.close()
            browser.close()


def test_readonly_display_service_worker_warm_upgrade_chromium():
    """Actual prior and new shells, real Service Worker/cache, local fixture only.

    The old checkout predates the readonly display module. Upgrade the
    installed old shell, verify the actual new asset is present, then exercise
    the new conversation UI and a cached offline shell without caching data.
    """
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from time import monotonic
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Playwright required for warm-cache fixture")
        pytest.skip("Playwright not installed")
    root = STATIC.parents[3]
    old_commit = "e706c94a9bda4412c7fc30d7178641d28dace20b"
    old_assets = {}
    live = {"token": "101"}
    sid = "11111111-1111-4111-8111-111111111111"
    owner = "synthetic-readonly-warm"
    summary = {"session_id": sid, "title": "缓存合成会话", "model": "fixture-model"}
    plain_row = {"role": "assistant", "content": "缓存升级后原文",
                 "message_ref": "00000000-0000-4000-8000-000000000002",
                 "message_id": "10000000-0000-4000-8000-000000000002"}
    typed_row = {**plain_row, "readonly_display": {"version": 1, "type": "List",
                                                   "items": ["升级后的视图", "第二项"]}}

    def wait_for_shell(page, token, predicate):
        # wait_for_function can accept the Promise itself as truthy even when
        # it resolves to false. evaluate awaits it before we decide to proceed.
        deadline = monotonic() + 30
        while not page.evaluate(predicate):
            if monotonic() >= deadline:
                pytest.fail(f"Shell {token} not ready after 30s, caches={page.evaluate('caches.keys()')}")
            page.wait_for_timeout(50)

    def payload(name, token):
        asset = (STATIC / name).resolve()
        if not asset.is_relative_to(STATIC):
            return None
        if token == "101":
            if name not in old_assets:
                result = subprocess.run(
                    ["git", "show", f"{old_commit}:backend/app/web/static/{name}"],
                    cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
                old_assets[name] = result.stdout if result.returncode == 0 else None
            data = old_assets[name]
        else:
            data = asset.read_bytes() if asset.is_file() else None
        if data is not None and name in ("index.html", "sw.js"):
            data = data.replace(b"__ASSET_TOKEN__", token.encode())
        if data is not None and name == "index.html":
            data = re.sub(rb'((?:src|href)="[^"?]+\.(?:css|js|png|jpe?g|svg|webmanifest))"',
                          rb'\1?v=' + token.encode() + b'"', data)
        return data

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass
        def reply(self, status, data, mime, immutable=False, revision=False):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            if revision:
                self.send_header("X-Fenver-History-Revision", "a" * 64)
            self.send_header("Cache-Control", "public, max-age=31536000, immutable" if immutable else "no-cache")
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            url = urlparse(self.path)
            path = unquote(url.path)
            if path.startswith("/app/"):
                name = path[len("/app/"):] or "index.html"
                token = live["token"]
                # Versioned resources are pinned to the fixture shell version.
                match = re.fullmatch(r"v=(101|202)", url.query)
                if match:
                    token = match.group(1)
                data = payload(name, token)
                if data is None:
                    self.reply(404, b"", "text/plain")
                else:
                    mime = ("text/html; charset=utf-8" if name == "index.html" else
                            mimetypes.guess_type(name)[0] or "application/octet-stream")
                    self.reply(200, data, mime, immutable=bool(match))
                return
            result = {
                "/v1/auth/me": {"username": "合成验收", "user_id": owner, "role": "user"},
                "/v1/models": {"models": [{"id": "fixture-model", "name": "fixture", "usable": True}],
                               "default": "fixture-model", "presets": {}},
                "/v1/sessions": {"sessions": [summary]},
                f"/v1/sessions/{sid}": {**summary,
                    "messages": [plain_row if live["token"] == "101" else typed_row]},
            }.get(path)
            self.reply(200 if result is not None else 404,
                       json.dumps(result if result is not None else {"detail": "fixture only"},
                                  ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                       revision=(path == f"/v1/sessions/{sid}"))
        def do_POST(self):
            self.reply(404, b'{"detail":"fixture only"}', "application/json")
        do_PUT = do_POST
        do_DELETE = do_POST

    with playwright.sync_playwright() as pw:
        exe = Path(os.environ.get("FENVER_QA_CHROMIUM_EXECUTABLE") or pw.chromium.executable_path)
        if not exe.is_file():
            if required:
                pytest.fail("Chromium required for warm-cache fixture")
            pytest.skip("Chromium not installed")
        browser = pw.chromium.launch(executable_path=str(exe), headless=True)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        context = browser.new_context(viewport={"width": 390, "height": 900},
                                      service_workers="allow", reduced_motion="reduce")
        try:
            context.add_init_script("""
localStorage.setItem('currentId', 'synthetic-readonly-warm');
localStorage.setItem('identities', JSON.stringify([{userId:'synthetic-readonly-warm',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'fixture-model'}]));
""")
            context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort())
            page = context.new_page()
            page.goto(origin + "/app/", wait_until="load")
            assert page.evaluate("window.__ASSETS__") == "101"
            assert page.evaluate("typeof window.FenverReadonlyDisplay") == "undefined"
            wait_for_shell(page, "101", """async () => {
                const cache=await caches.open('ai-assistant-shell-101');
                return !!navigator.serviceWorker.controller &&
                    !!(await cache.match('/app/app.js?v=101'));
            }""")
            assert page.evaluate("""async () => {
                const cache=await caches.open('ai-assistant-shell-101');
                return !(await cache.match('/app/readonly-display.js?v=101'));
            }""")
            # Finish the old product boot (including its actual registration)
            # before simulating deployment. A normal navigation in the same
            # browser context is the user entry point and lets Chromium run
            # its own update job and the app re-register the stable worker URL.
            page.wait_for_function("state.messages.length === 1 && state.composerReady")
            playwright.expect(page.locator(".msg-body")).to_have_text("缓存升级后原文")
            live["token"] = "202"
            page.reload(wait_until="load")
            page.wait_for_function("window.__ASSETS__ === '202' && state.messages.length === 1")
            wait_for_shell(page, "202", """async () => {
                const keys=await caches.keys();
                if (!keys.includes('ai-assistant-shell-202') || keys.includes('ai-assistant-shell-101')) return false;
                const cache=await caches.open('ai-assistant-shell-202');
                const registration = await navigator.serviceWorker.getRegistration();
                const controller = navigator.serviceWorker.controller;
                return !!controller && controller.state === 'activated' &&
                    registration?.active === controller &&
                    !!(await cache.match('/app/readonly-display.js?v=202')) &&
                    !(await cache.match('/v1/sessions'));
            }""")
            assert page.evaluate("typeof window.FenverReadonlyDisplay") == "object"
            expect = playwright.expect
            expect(page.locator(".msg-body")).to_have_text("缓存升级后原文")
            readonly = page.locator(".msg-readonly-display")
            expect(readonly).to_have_count(1)
            readonly.locator("summary").click()
            expect(readonly.get_by_role("listitem")).to_have_text(["升级后的视图", "第二项"])
            expect(page.locator(".msg-body")).to_have_text("缓存升级后原文")
            # Worker must serve the new module with the cached shell even offline.
            # History itself is not a shell cache asset and is not purported to work offline.
            context.set_offline(True)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("window.__ASSETS__ === '202' && typeof window.FenverReadonlyDisplay === 'object'")
        finally:
            context.close()
            browser.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)



def test_reduced_motion_stops_voice_wave_and_model_picker_animations():
    # The inline per-bar timing supplied by bindVoiceHold overrides a CSS
    # duration-only change; it cannot make animation-name:none animate.
    blocks = re.findall(r"@media *\(prefers-reduced-motion: reduce\) *\{((?:[^{}]|\{[^{}]*\})*)\}", CSS, re.S)
    assert any(re.search(r"[^{}]*\.model-menu[^{}]*\{[^{}]*animation: none", block)
               for block in blocks)
    assert re.search(r"@media *\(prefers-reduced-motion: reduce\) *\{\s*\.voice-bars i\s*\{\s*animation: none;", CSS)
    assert "animation: voiceBar 720ms" in CSS and "animation: pop" in CSS


@pytest.mark.parametrize("engine", ENGINES)
def test_voice_and_picker_reduced_motion_css(engine):
    """Real stylesheet/DOM rendered offline; synthetic visual states, no microphone."""
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1":
            pytest.fail("Required browser not installed")
        pytest.skip("Playwright not installed")
    with playwright.sync_playwright() as pw:
        kind = getattr(pw, engine)
        executable = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE")
                          or kind.executable_path)
        if not executable.is_file():
            if os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1":
                pytest.fail(f"Required {engine} binary not installed")
            pytest.skip(f"{engine} binary not installed")
        with kind.launch(executable_path=str(executable), headless=True) as browser:
            page = browser.new_page(viewport={"width": 390, "height": 844},
                                    reduced_motion="no-preference")
            # Use the real index markup without scripts/network; emulate the
            # visible state and a representative inline voice-bar duration
            # set by bindVoiceHold (not an actual voice session).
            page.route("**/*", lambda route: route.abort())
            page.set_content(re.sub(r"<script\b[^>]*>.*?</script>", "", HTML, flags=re.S | re.I))
            page.add_style_tag(content=(STATIC / "style.css").read_text(encoding="utf-8"))
            page.evaluate("""() => {
                for (const selector of ['#voiceMask', '.model-menu', '.attach-menu']) {
                    const el = document.querySelector(selector);
                    if (!el) throw new Error(selector);
                    el.classList.remove('hidden');
                    document.body.appendChild(el);
                }
                const bar = document.createElement('i');
                bar.style.height = '70%';
                bar.style.animationDuration = '723ms';
                bar.style.animationDelay = '-342ms';
                document.querySelector('#voiceBars').appendChild(bar);
            }""")
            read = """() => ['#voiceBars i', '.model-menu', '.attach-menu'].map(s =>
                getComputedStyle(document.querySelector(s)).animationName)"""
            assert page.evaluate(read) == ["voiceBar", "pop", "pop"]
            page.emulate_media(reduced_motion="reduce")
            assert page.evaluate(read) == ["none", "none", "none"]
            assert page.locator("#voiceHint").inner_text() == "松手发送，上移取消"
            assert page.locator("#voiceBars i").evaluate("e => e.offsetHeight") > 0
            page.emulate_media(reduced_motion="no-preference")
            assert page.evaluate(read) == ["voiceBar", "pop", "pop"]


@pytest.mark.parametrize("engine", ENGINES)
def test_read_aloud_message_action_real_browser(engine):
    """Shipping Web UI and browser events with a simulated local speech engine.

    Real Chromium/WebKit DOM interaction only, not physical audio/voice QA.
    """
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Playwright required for local read-aloud fixture")
        pytest.skip("Playwright not installed")
    origin = "https://fenver-read-aloud-fixture.invalid"
    sid = "11111111-1111-4111-8111-111111111111"
    owner = "synthetic-read-aloud"
    summary = {"session_id": sid, "title": "合成会话", "model": "fixture-model",
               "created_at": "2027-01-01T00:00:00Z"}
    rows = [
        {"role": "user", "content": "测试问题",
         "message_ref": "00000000-0000-4000-8000-000000000001"},
        {"role": "assistant", "content": "合成本机朗读回答。",
         "message_ref": "00000000-0000-4000-8000-000000000002",
         "message_id": "10000000-0000-4000-8000-000000000002"},
    ]
    with playwright.sync_playwright() as pw:
        kind = getattr(pw, engine)
        exe = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE") or kind.executable_path)
        if not exe.is_file():
            if required:
                pytest.fail(f"Required {engine} binary unavailable")
            pytest.skip(f"{engine} binary not installed")
        browser = kind.launch(executable_path=str(exe), headless=True)
        ctx = browser.new_context(viewport={"width": 390 if engine == "webkit" else 1440,
                                           "height": 900}, service_workers="block", reduced_motion="reduce")
        denied, errors = [], []
        try:
            ctx.add_init_script("""
localStorage.setItem('currentId','synthetic-read-aloud');
localStorage.setItem('identities',JSON.stringify([{userId:'synthetic-read-aloud',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'fixture-model'}]));
const local={voiceURI:'fixture-local',name:'fixture-local',lang:'zh-CN',localService:true};
const remote={voiceURI:'fixture-remote',name:'fixture-remote',lang:'zh-CN',localService:false,default:true};
window.fixtureSpeech={voices:[remote,local],spoken:[],cancelled:0};
Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{
 getVoices:()=>window.fixtureSpeech.voices,
 speak:u=>window.fixtureSpeech.spoken.push(u),
 cancel:()=>{window.fixtureSpeech.cancelled++}
}});
Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,
 value:class {constructor(text){this.text=text}}});
""")
            def respond(route):
                req = route.request
                url = urlparse(req.url)
                path = unquote(url.path)
                if f"{url.scheme}://{url.netloc}" != origin or req.method not in ("GET", "HEAD"):
                    denied.append((req.method, path))
                    return route.abort()
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        return route.fulfill(status=404, body="")
                    mime = ("text/html; charset=utf-8" if name == "index.html" else
                            mimetypes.guess_type(name)[0] or "application/octet-stream")
                    return route.fulfill(content_type=mime, body=_recovery_fixture_asset_bytes(asset))
                if path == "/v1/auth/me":
                    return route.fulfill(json={"username": "合成验收", "user_id": owner, "role": "user"})
                if path == "/v1/models":
                    return route.fulfill(json={"models": [{"id": "fixture-model", "name": "fixture",
                        "usable": True, "supports_vision": False}], "default": "fixture-model", "presets": {}})
                if path == "/v1/sessions":
                    return route.fulfill(json={"sessions": [summary]})
                if path == f"/v1/sessions/{sid}":
                    return route.fulfill(headers={"X-Fenver-History-Revision": "a" * 64},
                                         json={**summary, "messages": rows})
                return route.fulfill(status=404, json={"detail": "fixture only"})

            ctx.route("**/*", respond)
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/app/", wait_until="load")
            page.wait_for_function("state.messages.length === 2 && state.composerReady")
            expect = playwright.expect
            answer = page.locator(".msg[data-index='1']")
            action = answer.locator('[data-act="readLocal"]')
            stop = page.locator("#readAloudStop")
            expect(page.locator(".msg.user [data-act='readLocal']")).to_have_count(0)
            expect(action).to_be_hidden()
            expect(stop).to_be_hidden()
            answer.focus()
            page.keyboard.press("Shift+F10")
            expect(action).to_be_visible()
            action.click()
            expect(stop).to_be_visible()
            expect(action).to_have_text("停止朗读")
            assert page.evaluate("fixtureSpeech.spoken.length") == 1
            assert page.evaluate("fixtureSpeech.spoken[0].voice.voiceURI") == "fixture-local"
            assert page.evaluate("fixtureSpeech.spoken[0].text") == rows[1]["content"]
            stop.click()
            expect(stop).to_be_hidden()
            assert page.evaluate("fixtureSpeech.cancelled") == 1
            # A remote-only environment must never receive the answer.
            page.evaluate("fixtureSpeech.voices=fixtureSpeech.voices.filter(v=>!v.localService)")
            answer.focus()
            page.keyboard.press("Shift+F10")
            action.click()
            expect(stop).to_be_hidden()
            expect(page.locator("#statusHint")).to_contain_text("不会改用联网语音")
            assert page.evaluate("fixtureSpeech.spoken.length") == 1
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not denied and not errors, (denied, errors)
        finally:
            ctx.close()
            browser.close()


def test_transcript_is_named_focusable_and_tracks_stream_busy():
    elements = Elements()
    elements.feed(HTML)
    tag, attrs = one_element(elements, "messages")
    assert tag == "section"
    # Preserve the existing empty-home focus sequence. The log becomes
    # tabbable only when there are actual history rows.
    assert "tabindex" not in attrs and attrs.get("aria-live") == "polite"
    assert 'host.setAttribute?.("role", "log")' in JS
    assert 'host.setAttribute?.("aria-label", "对话记录")' in JS
    assert 'host.setAttribute?.("tabindex", "0")' in JS
    assert 'host.removeAttribute?.("tabindex")' in JS
    assert '$("messages").addEventListener("keydown", handleTranscriptBoundaryKey)' in JS
    assert attrs.get("aria-busy") == "false"
    assert re.search(r"\.messages:focus-visible\s*\{[^}]*outline-offset:\s*-2px", CSS)
    transitions = list(re.finditer(r"state\.streaming\s*=\s*(?:true|false);", JS))
    assert len(transitions) == 7
    for match in transitions:
        after = JS[match.end():].lstrip()
        assert after.startswith('$("messages")?.setAttribute?.("aria-busy", String(state.streaming));')


def test_transcript_boundary_keys_do_not_steal_child_or_modified_events():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node not installed")
    source = JS[JS.index("function handleTranscriptBoundaryKey("):JS.index("\nfunction renderMessages(")]
    script = source + """
const assert = require("node:assert/strict");
const host = {tabIndex:0,scrollHeight:1600,scrollTop:500};
function event(key, extra={}) { return {key,currentTarget:host,target:host,
    preventDefault(){this.prevented=true;},...extra}; }
let e=event("Home"); handleTranscriptBoundaryKey(e);
assert.equal(host.scrollTop,0); assert.equal(e.prevented,true);
e=event("End"); handleTranscriptBoundaryKey(e);
assert.equal(host.scrollTop,1600); assert.equal(e.prevented,true);
for(const x of [{target:{}},{ctrlKey:true},{metaKey:true},{altKey:true},
    {shiftKey:true},{isComposing:true},{defaultPrevented:true}]) {
    host.scrollTop=500; e=event("Home",x); handleTranscriptBoundaryKey(e);
    assert.equal(host.scrollTop,500); assert.equal(e.prevented,undefined);
}
host.tabIndex=-1; e=event("Home"); handleTranscriptBoundaryKey(e);
assert.equal(host.scrollTop,500); assert.equal(e.prevented,undefined);
host.tabIndex=0; e=event("PageDown"); handleTranscriptBoundaryKey(e);
assert.equal(host.scrollTop,500); assert.equal(e.prevented,undefined);
"""
    subprocess.run([node,"-e",script], check=True, capture_output=True, text=True)


@pytest.mark.parametrize("engine", ENGINES)
def test_transcript_keyboard_reading_region_real_browser(engine):
    """Actual application shell: synthetic read-only history and native keyboard scrolling."""
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Playwright required for transcript fixture")
        pytest.skip("Playwright not installed")
    origin = "https://fenver-transcript-fixture.invalid"
    sid = "11111111-1111-4111-8111-111111111111"
    owner = "synthetic-transcript"
    summary = {"session_id": sid, "title": "合成会话", "model": "fixture-model",
               "created_at": "2027-01-01T00:00:00Z"}
    rows = [
        {"role": "user", "content": "测试问题",
         "message_ref": "00000000-0000-4000-8000-000000000001"},
        {"role": "assistant", "content": ("合成历史正文。\n\n" * 100),
         "message_ref": "00000000-0000-4000-8000-000000000002",
         "message_id": "10000000-0000-4000-8000-000000000002"},
    ]
    with playwright.sync_playwright() as pw:
        kind = getattr(pw, engine)
        exe = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE") or kind.executable_path)
        if not exe.is_file():
            if required:
                pytest.fail(f"Required {engine} binary unavailable")
            pytest.skip(f"{engine} binary not installed")
        browser = kind.launch(executable_path=str(exe), headless=True)
        ctx = browser.new_context(viewport={"width": 390 if engine == "webkit" else 1440,
                                           "height": 900}, service_workers="block", reduced_motion="reduce")
        denied, errors = [], []
        try:
            ctx.add_init_script("""
localStorage.setItem('currentId','synthetic-transcript');
localStorage.setItem('identities',JSON.stringify([{userId:'synthetic-transcript',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'fixture-model'}]));
""")
            def respond(route):
                req = route.request
                url = urlparse(req.url)
                path = unquote(url.path)
                if f"{url.scheme}://{url.netloc}" != origin or req.method not in ("GET", "HEAD"):
                    denied.append((req.method, path))
                    return route.abort()
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        return route.fulfill(status=404, body="")
                    mime = ("text/html; charset=utf-8" if name == "index.html" else
                            mimetypes.guess_type(name)[0] or "application/octet-stream")
                    return route.fulfill(content_type=mime, body=_recovery_fixture_asset_bytes(asset))
                if path == "/v1/auth/me":
                    return route.fulfill(json={"username": "合成验收", "user_id": owner, "role": "user"})
                if path == "/v1/models":
                    return route.fulfill(json={"models": [{"id": "fixture-model", "name": "fixture",
                        "usable": True, "supports_vision": False}], "default": "fixture-model", "presets": {}})
                if path == "/v1/sessions":
                    return route.fulfill(json={"sessions": [summary]})
                if path == f"/v1/sessions/{sid}":
                    return route.fulfill(headers={"X-Fenver-History-Revision": "a" * 64},
                                         json={**summary, "messages": rows})
                return route.fulfill(status=404, json={"detail": "fixture only"})

            ctx.route("**/*", respond)
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/app/", wait_until="load")
            page.wait_for_function("state.messages.length === 2 && state.composerReady")
            expect = playwright.expect
            history = page.get_by_role("log", name="对话记录")
            expect(history).to_have_attribute("tabindex", "0")
            expect(history).to_have_attribute("aria-busy", "false")
            history.focus()
            expect(history).to_be_focused()
            history.evaluate("e => { e.scrollTop = 0; }")
            page.keyboard.press("PageDown")
            page.wait_for_function("document.getElementById('messages').scrollTop > 0")
            page.keyboard.press("Home")
            page.wait_for_function("document.getElementById('messages').scrollTop === 0")
            expect(history).to_have_attribute("aria-live", "polite")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not denied and not errors, (denied, errors)
        finally:
            ctx.close()
            browser.close()


@pytest.mark.parametrize("engine", ENGINES)
def test_single_answer_markdown_download_real_browser(engine):
    """Real browser file download, synthetic confirmed history; no server writes."""
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Playwright required for single answer download fixture")
        pytest.skip("Playwright not installed")
    origin = "https://fenver-answer-download-fixture.invalid"
    sid = "11111111-1111-4111-8111-111111111111"
    owner = "synthetic-download-owner"
    summary = {"session_id": sid, "title": "合成会话", "model": "fixture-model",
               "created_at": "2027-01-01T00:00:00Z"}
    rows = [
        {"role": "user", "content": "测试问题",
         "message_ref": "00000000-0000-4000-8000-000000000001"},
        {"role": "assistant", "content": "# 合成报告\n\n正文🙂\n第二段",
         "message_ref": "00000000-0000-4000-8000-000000000002",
         "message_id": "10000000-0000-4000-8000-000000000002"},
    ]
    with playwright.sync_playwright() as pw:
        kind = getattr(pw, engine)
        exe = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE") or kind.executable_path)
        if not exe.is_file():
            if required:
                pytest.fail(f"Required {engine} binary unavailable")
            pytest.skip(f"{engine} binary not installed")
        browser = kind.launch(executable_path=str(exe), headless=True)
        ctx = browser.new_context(viewport={"width": 390 if engine == "webkit" else 1440,
                                           "height": 900}, service_workers="block", reduced_motion="reduce")
        denied, errors = [], []
        try:
            ctx.add_init_script("""
localStorage.setItem('currentId','synthetic-download-owner');
localStorage.setItem('identities',JSON.stringify([{userId:'synthetic-download-owner',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'fixture-model'}]));
""")
            def respond(route):
                req = route.request
                url = urlparse(req.url)
                path = unquote(url.path)
                if f"{url.scheme}://{url.netloc}" != origin or req.method not in ("GET", "HEAD"):
                    denied.append((req.method, path))
                    return route.abort()
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        return route.fulfill(status=404, body="")
                    mime = ("text/html; charset=utf-8" if name == "index.html" else
                            mimetypes.guess_type(name)[0] or "application/octet-stream")
                    return route.fulfill(content_type=mime, body=_recovery_fixture_asset_bytes(asset))
                if path == "/v1/auth/me":
                    return route.fulfill(json={"username": "合成验收", "user_id": owner, "role": "user"})
                if path == "/v1/models":
                    return route.fulfill(json={"models": [{"id": "fixture-model", "name": "fixture",
                        "usable": True, "supports_vision": False}], "default": "fixture-model", "presets": {}})
                if path == "/v1/sessions":
                    return route.fulfill(json={"sessions": [summary]})
                if path == f"/v1/sessions/{sid}":
                    return route.fulfill(headers={"X-Fenver-History-Revision": "a" * 64},
                                         json={**summary, "messages": rows})
                return route.fulfill(status=404, json={"detail": "fixture only"})

            ctx.route("**/*", respond)
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/app/", wait_until="load")
            page.wait_for_function("state.messages.length === 2 && state.composerReady")
            expect = playwright.expect
            answer = page.locator(".msg[data-index='1']")
            action = answer.locator('[data-act="downloadAnswer"]')
            expect(page.locator(".msg.user [data-act='downloadAnswer']")).to_have_count(0)
            expect(action).to_be_hidden()
            answer.focus()
            page.keyboard.press("Shift+F10")
            expect(action).to_be_visible()
            # Test the browser's real download rather than merely clicking a fake anchor.
            with page.expect_download() as downloaded:
                action.click()
            file = downloaded.value
            assert file.suggested_filename == "Fenver-回答.md"
            assert file.path().read_bytes() == rows[1]["content"].encode("utf-8")
            expect(page.locator("#statusHint")).to_contain_text("已交给浏览器下载")
            # Old shell bridge cannot handle blob downloads; must not offer the action.
            page.evaluate("window.AssistantShell={}; renderMessages()")
            expect(page.locator("[data-act='downloadAnswer']")).to_have_count(0)
            assert not denied and not errors, (denied,errors)
        finally:
            ctx.close()
            browser.close()


@pytest.mark.parametrize("engine", ENGINES)
def test_local_answer_copy_editor_real_browser(engine):
    """Editable local document copy, synthetic confirmed history; no server writes."""
    required = os.environ.get("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as playwright
    except ImportError:
        if required:
            pytest.fail("Playwright required for answer copy editor fixture")
        pytest.skip("Playwright not installed")
    origin = "https://fenver-answer-copy-editor-fixture.invalid"
    sid = "11111111-1111-4111-8111-111111111111"
    owner = "synthetic-download-owner"
    summary = {"session_id": sid, "title": "合成会话", "model": "fixture-model",
               "created_at": "2027-01-01T00:00:00Z"}
    rows = [
        {"role": "user", "content": "测试问题",
         "message_ref": "00000000-0000-4000-8000-000000000001"},
        {"role": "assistant", "content": "# 合成报告\n\n正文🙂\n第二段",
         "message_ref": "00000000-0000-4000-8000-000000000002",
         "message_id": "10000000-0000-4000-8000-000000000002"},
    ]
    with playwright.sync_playwright() as pw:
        kind = getattr(pw, engine)
        exe = Path(os.environ.get(f"FENVER_QA_{engine.upper()}_EXECUTABLE") or kind.executable_path)
        if not exe.is_file():
            if required:
                pytest.fail(f"Required {engine} binary unavailable")
            pytest.skip(f"{engine} binary not installed")
        browser = kind.launch(executable_path=str(exe), headless=True)
        ctx = browser.new_context(viewport={"width": 390 if engine == "webkit" else 1440,
                                           "height": 900}, service_workers="block", reduced_motion="reduce")
        denied, errors = [], []
        try:
            ctx.add_init_script("""
localStorage.setItem('currentId','synthetic-download-owner');
localStorage.setItem('identities',JSON.stringify([{userId:'synthetic-download-owner',
 username:'合成验收',role:'user',lastSessionId:'11111111-1111-4111-8111-111111111111',
 providerId:'fixture-model'}]));
""")
            def respond(route):
                req = route.request
                url = urlparse(req.url)
                path = unquote(url.path)
                if f"{url.scheme}://{url.netloc}" != origin or req.method not in ("GET", "HEAD"):
                    denied.append((req.method, path))
                    return route.abort()
                if path.startswith("/app/"):
                    name = path[len("/app/"):] or "index.html"
                    asset = (STATIC / name).resolve()
                    if not asset.is_relative_to(STATIC.resolve()) or not asset.is_file():
                        return route.fulfill(status=404, body="")
                    mime = ("text/html; charset=utf-8" if name == "index.html" else
                            mimetypes.guess_type(name)[0] or "application/octet-stream")
                    return route.fulfill(content_type=mime, body=_recovery_fixture_asset_bytes(asset))
                if path == "/v1/auth/me":
                    return route.fulfill(json={"username": "合成验收", "user_id": owner, "role": "user"})
                if path == "/v1/models":
                    return route.fulfill(json={"models": [{"id": "fixture-model", "name": "fixture",
                        "usable": True, "supports_vision": False}], "default": "fixture-model", "presets": {}})
                if path == "/v1/sessions":
                    return route.fulfill(json={"sessions": [summary]})
                if path == f"/v1/sessions/{sid}":
                    return route.fulfill(headers={"X-Fenver-History-Revision": "a" * 64},
                                         json={**summary, "messages": rows})
                return route.fulfill(status=404, json={"detail": "fixture only"})

            ctx.route("**/*", respond)
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/app/", wait_until="load")
            page.wait_for_function("state.messages.length === 2 && state.composerReady")
            expect = playwright.expect
            answer = page.locator(".msg[data-index='1']")
            action = answer.locator('[data-act="editAnswerCopy"]')
            expect(page.locator(".msg.user [data-act='editAnswerCopy']")).to_have_count(0)
            expect(action).to_be_hidden()
            answer.focus()
            page.keyboard.press("Shift+F10")
            expect(action).to_be_visible()
            action.click()
            box = answer.get_by_role("textbox", name="编辑文稿副本")
            expect(box).to_have_value(rows[1]["content"])
            expect(box).to_be_focused()
            revised = "# 本地文稿\n\n编辑后🙂"
            box.fill(revised)
            assert page.evaluate("Boolean(webBuildBusy())")
            # Rebuilding the same confirmed transcript must preserve the copy.
            page.evaluate("renderMessages()")
            expect(box).to_have_value(revised)
            assert page.evaluate("state.messages[1].content") == rows[1]["content"]
            with page.expect_download() as downloaded:
                answer.get_by_role("button", name="下载文稿").click()
            assert downloaded.value.suggested_filename == "Fenver-回答.md"
            assert downloaded.value.path().read_bytes() == revised.encode("utf-8")
            assert page.evaluate("state.messages[1].content") == rows[1]["content"]
            # Scope reset is a real lifecycle boundary. The copy is discarded,
            # the canonical row stays unchanged and no draft remains.
            page.evaluate("resetMessageScope()")
            expect(box).to_have_count(0)
            assert page.evaluate("state.answerCopyDraft === null")
            assert page.evaluate("state.messages[1].content") == rows[1]["content"]
            page.evaluate("window.AssistantShell={}; renderMessages()")
            expect(page.locator("[data-act='editAnswerCopy']")).to_have_count(0)
            assert not denied and not errors, (denied,errors)
        finally:
            ctx.close()
            browser.close()
