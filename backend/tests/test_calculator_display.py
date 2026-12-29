"""HTTP through real tool loops, synthetic upstream and a temporary session store."""
import json
from types import SimpleNamespace as NS

import pytest

from app import main, pipeline
from tests.test_message_actions import sessions, _session, _replace
from tests.test_stream_tools import real_stream_chat, _chunk, _tool_call_delta

HEADER = {"X-Fenver-Readonly-Display": "calculator-v1"}
ANSWER = "完整回答 **原文**，没有采纳工具数值。"


@pytest.fixture(autouse=True)
def enable_calculator_writer_for_product_cases(monkeypatch):
    # Explicit opt-in exercises the candidate writer without default-enabling
    # persistence before the compatibility release's rollback gate is satisfied.
    monkeypatch.setenv("FENVER_CALCULATOR_DISPLAY_WRITE", "1")


def test_calculator_write_default_off(client, enforced, sessions, real_stream_chat, monkeypatch):
    monkeypatch.delenv("FENVER_CALCULATOR_DISPLAY_WRITE", raising=False)
    owner = enforced("合成默认关闭")
    sid = _session(client, owner)
    final = _chunk(content=ANSWER)
    final.choices[0].finish_reason = "stop"
    real_stream_chat([[_calculation()], [final]])
    response = client.post("/v1/chat/stream", headers=owner, json={
        "session_id": sid, "messages": [{"role": "user", "content": "算一下"}]})
    assert response.status_code == 200
    read = client.get("/v1/sessions/" + sid, headers={**owner, **HEADER})
    assert read.status_code == 200
    assert read.json()["messages"][-1]["content"] == ANSWER
    assert "readonly_displays" not in read.json()


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("expressions,finish,expected", [
    (["17*24"], "stop", "408"), (["0"], "stop", "0"),
    (["1/2"], "stop", "0.5"), (["(-1)**0.5"], "stop", None),
    ([], "stop", None), (["1/0"], "stop", None), (["inf"], "stop", None),
    (["1+1", "3+4"], "stop", None), (["1/0", "3+4"], "stop", None),
    (["17*24"], "length", None), (["17*24"], None, None),
])
def test_calculator_history(client, enforced, sessions, real_stream_chat, monkeypatch,
                            expressions, finish, expected, stream):
    owner = enforced("合成计算")
    sid = _session(client, owner)
    path = "/v1/sessions/" + sid
    calls = [_tool_call_delta(i, f"id{i}", "calculator", json.dumps({"expression": expr}))
             for i, expr in enumerate(expressions)]
    if stream:
        last = _chunk(content=ANSWER)
        last.choices[0].finish_reason = finish
        first = _chunk(tool_calls=calls)
        first.choices[0].finish_reason = "tool_calls"
        real_stream_chat(([[first]] if calls else []) + [[last]])
    else:
        replies = iter(([NS(content=None, tool_calls=calls, model_dump=lambda: {"role": "assistant"})]
                        if calls else []) + [NS(content=ANSWER, tool_calls=[])])
        def create(**kwargs):
            msg = next(replies)
            return NS(choices=[NS(message=msg, finish_reason="tool_calls" if msg.tool_calls else finish)])
        monkeypatch.setattr(pipeline, "build_client", lambda provider: NS(chat=NS(completions=NS(create=create))))
    result = client.post("/v1/chat" + ("/stream" if stream else ""), headers=owner,
                         json={"session_id": sid, "messages": [{"role": "user", "content": "算一下"}]})
    assert result.status_code == 200 and "readonly_display" not in result.text
    legacy = client.get(path, headers=owner)
    rows = legacy.json()["messages"]
    assert rows[-1]["content"] == ANSWER
    assert "readonly_display" not in legacy.text and "binding_digest" not in legacy.text
    assert client.get(path, headers={**owner, "X-Fenver-Readonly-Display": "unknown"}).content == legacy.content
    def read():
        return client.get(path, headers={**owner, **HEADER})
    opted = read()
    assert opted.headers["X-Fenver-History-Revision"] == legacy.headers["X-Fenver-History-Revision"]
    doc = opted.json()
    cards = doc.pop("readonly_displays", None)
    assert doc == legacy.json()
    if expected is None:
        assert cards is None
        return
    assert cards == {rows[-1]["message_ref"]: {"message_id": rows[-1]["message_id"],
                     "readonly_display": {"version": 1, "type": "Text", "text": "计算器结果：" + expected}}}
    assert client.get(path, headers={**enforced("合成其他人"), **HEADER}).status_code == 404
    monkeypatch.setattr(main, "sessions_store", type(sessions)(sessions.path))
    assert read().json()["readonly_displays"] == cards
    assert _replace(client, owner, sid, rows).status_code == 200
    assert read().json()["readonly_displays"] == cards
    # Forging fields on a rewritten row or retaining the original trace cannot mint proof.
    rows[-1]["_ordinary_answer_binding"] = {"version": 1, "status": "completed", "calculator_value": 777}
    rows[-1].update(content="修改", readonly_display=next(iter(cards.values()))["readonly_display"])
    assert _replace(client, owner, sid, rows).status_code == 200
    assert "readonly_display" not in read().text


def _calculation():
    chunk = _chunk(tool_calls=[_tool_call_delta(0, "one", "calculator", '{"expression":"17*24"}')])
    chunk.choices[0].finish_reason = "tool_calls"
    return chunk


@pytest.mark.parametrize("cancel", [True, False])
def test_partial_answer_has_no_card(client, enforced, sessions, real_stream_chat, cancel):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from app.core import stream_runs

    entered, release = Event(), Event()
    owner = enforced("合成中断")
    sid = _session(client, owner)
    def interrupted():
        yield _chunk(content="局部")
        entered.set()
        assert release.wait(10)
        if not cancel:
            raise RuntimeError("synthetic upstream failure")
        yield _chunk(content="后续")
    real_stream_chat([[_calculation()], interrupted()])
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(client.post, "/v1/chat/stream", headers=owner, json={
            "session_id": sid, "messages": [{"role": "user", "content": "算一下"}]})
        try:
            assert entered.wait(5)
            if cancel:
                with stream_runs._lock:
                    run = next(r for r in stream_runs._runs.values() if r.session_id == sid and not r.finished)
                assert client.post(f"/v1/chat/stream/{run.run_id}/cancel", headers=owner).json()["status"] == "cancelled"
        finally:
            release.set()
        frames = [json.loads(line[6:]) for line in future.result().text.splitlines() if line.startswith("data: ")]
    assert any(f["type"] == "tool_result" and f["ok"] for f in frames)
    assert any(f["type"] == ("cancelled" if cancel else "error") for f in frames)
    response = client.get("/v1/sessions/" + sid, headers={**owner, **HEADER})
    assert response.status_code == 200 and "readonly_display" not in response.text
    if cancel:
        assert response.json()["messages"][-1]["content"] == "局部"


@pytest.mark.parametrize("live", [False, True], ids=["reopen", "send"])
def test_calculator_browser(client, enforced, sessions, real_stream_chat, live):
    """Actual app shell. Intercept all traffic, forwarding only the synthetic chat POST and history GETs."""
    import os
    import mimetypes
    from pathlib import Path
    from urllib.parse import urlparse
    from tests.test_web_mobile_visual_parity import STATIC, _recovery_fixture_asset_bytes

    pw = pytest.importorskip("playwright.sync_api")
    auth = enforced("合成计算展示")
    owner = client.get("/v1/auth/me", headers=auth).json()["user_id"]
    sid = _session(client, auth)
    path = "/v1/sessions/" + sid
    final = _chunk(content="完整原文保留")
    final.choices[0].finish_reason = "stop"
    real_stream_chat([[_calculation()], [final]])
    if not live:
        result = client.post("/v1/chat/stream", headers=auth, json={
            "session_id": sid, "messages": [{"role": "user", "content": "算一下"}]})
        assert result.status_code == 200
    summary = {"session_id": sid, "title": "合成", "model": "fake-model"}
    origin = "https://synthetic-calculator.invalid"
    reads, errors, sends = [], [], []
    def respond(route):
        req = route.request
        url = urlparse(req.url)
        if not req.url.startswith(origin + "/"):
            return route.abort()
        if live and req.method == "POST" and url.path == "/v1/chat/stream":
            body = req.post_data_json
            sends.append((body["session_id"], body["messages"][-1]["content"], len(reads)))
            response = client.post(url.path, headers=auth, json=body)
            return route.fulfill(status=response.status_code, content_type=response.headers["content-type"],
                                 body=response.content)
        if req.method != "GET":
            return route.abort()
        if url.path.startswith("/app/"):
            asset = (STATIC / (url.path[5:] or "index.html")).resolve()
            if asset.is_relative_to(STATIC.resolve()) and asset.is_file():
                return route.fulfill(content_type=mimetypes.guess_type(asset.name)[0] or "application/octet-stream",
                                     body=_recovery_fixture_asset_bytes(asset))
        if url.path == "/v1/auth/me":
            return route.fulfill(json={"user_id": owner, "username": "合成", "role": "user"})
        if url.path == "/v1/models":
            return route.fulfill(json={"models": [{"id": "fake-model", "name": "fixture", "usable": True}],
                                       "default": "fake-model", "presets": {}})
        if url.path == "/v1/sessions":
            return route.fulfill(json={"sessions": [summary]})
        if url.path == path:
            header = req.headers.get("x-fenver-readonly-display", "")
            reads.append(header)
            response = client.get(path, headers={**auth, "X-Fenver-Readonly-Display": header})
            return route.fulfill(json=response.json(), headers={
                "X-Fenver-History-Revision": response.headers["X-Fenver-History-Revision"]})
        route.fulfill(status=404, json={})
    with pw.sync_playwright() as runtime:
        exe = Path(os.environ.get("FENVER_QA_CHROMIUM_EXECUTABLE") or runtime.chromium.executable_path)
        if not exe.is_file():
            pytest.skip("Chromium unavailable")
        browser = runtime.chromium.launch(executable_path=str(exe), headless=True)
        try:
            context = browser.new_context(service_workers="block")
            context.route("**/*", respond)
            context.add_init_script(f"""
                localStorage.setItem('currentId', {json.dumps(owner)});
                localStorage.setItem('identities', JSON.stringify([{{userId:{json.dumps(owner)},
                    username:'合成',role:'user',lastSessionId:{json.dumps(sid)},providerId:'fake-model'}}]));
                Object.defineProperty(navigator,'clipboard',{{value:{{writeText:async text=>window.copied=text}}}});
            """)
            page = context.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(origin + "/app/")
            if live:
                page.wait_for_function("state.messages.length === 0 && state.composerReady", timeout=8000)
                page.evaluate("window.calculatorSendPage = true")
                page.locator("#input").fill("算一下")
                page.locator("#sendBtn").click()
                page.wait_for_function("state.messages.length === 2 && !state.streaming", timeout=8000)
                assert len(sends) == 1 and sends[0][:2] == (sid, "算一下")
                assert 0 < sends[0][2] < len(reads)
                assert page.evaluate("window.calculatorSendPage && !!state.messages[1]._readonlyDisplay")
            page.wait_for_function("state.messages.length === 2 && state.composerReady", timeout=8000)
            assert reads and set(reads) == {"calculator-v1"}
            answer = page.locator(".msg[data-index='1']")
            section = answer.locator(".msg-readonly-display")
            pw.expect(section).to_have_count(1)
            section.locator("summary").click()
            pw.expect(section.locator(".readonly-display-content")).to_have_text("计算器结果：408")
            pw.expect(answer.locator(".msg-body")).to_have_text("完整原文保留")
            assert page.evaluate("""async () => {
                const m=state.messages[1], node=document.querySelector('.msg[data-index="1"]');
                await onTool("copy",1,node.querySelector('[data-act="copy"]'),m,messageScope());
                quoteMessage(m,node);
                return window.copied === m.content && replyDraft.excerpt === m.content;
            }""")
            assert not errors
        finally:
            browser.close()


def test_idle_reads_opt_in_but_replacement_reads_keep_original_envelope(tmp_path):
    from tests.test_web_regeneration_ui import STATIC, run
    run(tmp_path, """
globalThis.FenverReadonlyDisplay = require(%s);
const opts={expectedOwner:"owner",sessionId:sid,scopeCurrent:()=>true};
const card={version:1,type:"Text",text:"计算器结果：0"};
let mismatch=false;
global.fetch=async(url,init)=>{
  calls.push({url,...init});
  const extra=init.headers["X-Fenver-Readonly-Display"]==="calculator-v1"
    ? {readonly_displays:{[answer.message_ref]:{message_id:mismatch?id():mid,readonly_display:card}}} : {};
  return Response.json({session_id:sid,messages:[user,answer],...extra},
    {headers:{"X-Fenver-History-Revision":revision}});
};
async function read(extra){
  const full=await API.getAnswerReplacementHistory({...opts,...extra});
  assert.deepEqual(full.messages,[user,answer]);
  return projectCanonicalWebRow(full.messages[1]);
}
assert.equal((await read({}))._readonlyDisplay,undefined);
assert.equal(calls[0].headers["X-Fenver-Readonly-Display"],undefined);
assert.deepEqual(JSON.parse((await read({includeDisplays:true}))._readonlyDisplay),card);
mismatch=true;
assert.equal((await read({includeDisplays:true}))._readonlyDisplay,undefined);
""" % json.dumps(str(STATIC / "readonly-display.js")))
