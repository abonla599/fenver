"""FEI-38. Local-only full Web renderer and synthetic SSE capture."""
import hashlib
import importlib.metadata
import json
import mimetypes
import platform
import runpy
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "backend/app/web/static"
sys.path.insert(0, str(ROOT / "backend"))
from app.core.stream_runs import _frame

OWNER = "qa51"
SID = str(uuid.uuid4())
SESSION = "/v1/sessions/" + SID
VERSION = "plain-text-sse-v2"
REGEN = SESSION + "/regeneration/" + VERSION
QUESTION = "合成问题 🌙"
COUNT = 120
DELAY = 0.015


def row(role, content):
    item = dict(role=role, content=content, message_ref=str(uuid.uuid4()))
    if role == "assistant":
        item["message_id"] = str(uuid.uuid4())
    else:
        item["source_provider_id"] = "fixture"
    return item


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


class Fixture:
    def __init__(self):
        self.rows = []
        self.requests = []
        self.errors = []
        self.streams = []
        self.cancel = threading.Event()

    def serve(self, req):
        url = urlsplit(req.path)
        path = url.path
        post = req.command == "POST"
        if not path.startswith("/v1/") and not post:
            asset = (STATIC / (path[1:] or "index.html")).resolve()
            if not asset.is_relative_to(STATIC) or not asset.is_file():
                return req.send_error(404)
            return req.reply(asset.read_bytes(), mimetypes.guess_type(asset)[0])
        self.requests.append([req.command, path])
        if path == "/v1/auth/avatar":
            return req.send_error(404)
        if path == "/v1/auth/me":
            return req.reply(dict(user_id=OWNER, role="user"))
        if path == "/v1/models":
            return req.reply(dict(default="fixture", models=[dict(id="fixture", name="QA", usable=True)]))
        if path == "/v1/sessions" and not post:
            return req.reply(dict(sessions=[dict(session_id=SID, title="QA")]))
        if path == SESSION or path.startswith(REGEN) or path == "/v1/chat/stream":
            assert req.headers.get("X-Fenver-Expected-Owner") == OWNER, path
        revision = digest(self.rows)
        if path == SESSION and not post:
            return req.reply(dict(session_id=SID, messages=self.rows), headers={
                "X-Fenver-History-Revision": revision,
                "X-Fenver-Answer-Replacement-Stream": VERSION})
        if path == REGEN + "/eligibility" and not post:
            assert url.query == "base_revision=" + revision
            offer = dict(version=VERSION, eligible=bool(self.rows), base_revision=revision)
            if self.rows:
                offer.update(user_message_ref=self.rows[-2]["message_ref"],
                             assistant_message_ref=self.rows[-1]["message_ref"])
            return req.reply(offer)
        if post:
            body = json.loads(req.rfile.read(int(req.headers["Content-Length"])))
            if path == "/v1/chat/stream":
                assert not self.streams and body["session_id"] == SID
                assert body["messages"][-1]["content"] == QUESTION
                return self.emit(req, row("user", QUESTION))
            if path == REGEN + "/stream/cancel":
                assert body == self.binding and len(self.streams) == 2
                self.cancel.set()
                return req.reply(dict(status="cancelled", run_id=self.streams[-1]["run"]))
            if path == REGEN + "/stream":
                assert len(self.streams) in (1, 2)
                assert body["user_message_ref"] == self.rows[-2]["message_ref"]
                assert body["assistant_message_ref"] == self.rows[-1]["message_ref"]
                assert body["base_revision"] == revision
                assert body["operation_id"] != getattr(self, "binding", {}).get("operation_id")
                self.binding = body
                return self.emit(req, self.rows[-2])
        raise AssertionError((req.command, path))

    def emit(self, req, user):
        self.cancel.clear()
        run = str(uuid.uuid4())
        answer = row("assistant", "")
        times = []
        index = len(self.streams)
        record = dict(run=run, writes_ms=times, message_id=answer["message_id"])
        self.streams.append(record)
        req.begin("text/event-stream")
        start = time.perf_counter()

        def send(kind, **data):
            seq = len(times) + 1
            payload = dict(type=kind, run_id=run, seq=seq, **data)
            req.wfile.write(_frame(run, seq, payload).encode())
            times.append((time.perf_counter() - start) * 1000)

        send("start", user_message_ref=user["message_ref"], message_id=answer["message_id"])
        for i in range(COUNT):
            if self.cancel.wait(DELAY):
                break
            chunk = f"回合{index}段{i:03d}🌙。"
            answer["content"] += chunk
            send("content", text=chunk)
        cancelled = self.cancel.is_set()
        assert cancelled == (index == 1)
        if not cancelled:
            self.rows = (self.rows[:-1] if index else self.rows + [user]) + [answer]
        record.update(cancelled=cancelled, chars=len(answer["content"]), sha256=digest(answer["content"]))
        send("done", status="cancelled" if cancelled else "completed",
             message_id=answer["message_id"], full_text=answer["content"])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def begin(self, mime, headers=None):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def reply(self, value, mime="application/json", headers=None):
        self.begin(mime, headers)
        self.wfile.write(value if isinstance(value, bytes) else json.dumps(value).encode())

    def do_GET(self):
        try:
            self.server.fixture.serve(self)
        except Exception as exc:
            self.server.fixture.errors.append(repr(exc))
            self.send_error(500)

    do_POST = do_GET


PROBE = """
sid => {
  localStorage.setItem("identities",JSON.stringify([{userId:"qa51",lastSessionId:sid,providerId:"fixture"}]));
  window.samples = [];
  window.phase = "load";
  document.addEventListener("click", e => {
    const b=e.target.closest("button");
    if (b && (b.id==="sendBtn" || b.id==="stopBtn" || b.dataset.act==="regen"))
      samples.push({action:b.id||b.dataset.act,t:performance.now()});
  },true);
  function tick() {
    const host=document.getElementById("messages");
    const live=host?.querySelector(".msg-body.is-streaming");
    samples.push({t:performance.now(),phase,top:host?.scrollTop,
      gap:host && host.scrollHeight-host.clientHeight-host.scrollTop,
      chars:Array.from(live?.textContent||"").length,
      heap:performance.memory.usedJSHeapSize});
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}
"""


def verify(page, rows):
    actual = page.evaluate("""() => ({
        owner:state.me.user_id,sid:pref.sessionId,
        rows:state.messages.map(({role,content,message_id,message_ref})=>
            ({role,content,message_id,message_ref})),
        bodies:[...document.querySelectorAll('#messages .msg-body')].map(b=>b.textContent.trim())
    })""")
    assert actual["owner"] == OWNER and actual["sid"] == SID
    assert actual["rows"] == [{k: r.get(k) for k in ("role", "content", "message_id", "message_ref")} for r in rows]
    assert actual["bodies"] == [r["content"] for r in rows]
    return digest(actual)


def exercise(browser, origin, fixture, result):
    ctx = browser.new_context(service_workers="block", viewport={"width": 1280, "height": 800})
    ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/")
              else route.abort())
    page = ctx.new_page()
    page.on("pageerror", lambda e: fixture.errors.append(str(e)))
    page.set_default_timeout(6000)
    page.add_init_script(f"({PROBE})('{SID}')")
    traces = result["traces"] = {}
    proofs = result["proofs"] = {}
    for name in ("empty", "long"):
        page.goto(origin)
        page.wait_for_selector("#messages .empty-state" if name == "empty" else '#messages [data-index="119"]')
        page.wait_for_selector("#authModal", state="hidden")
        page.wait_for_function("state.composerReady && samples.length >= 3")
        result[name + "_ready_ms"] = page.evaluate("performance.now()")
        proofs[name] = verify(page, fixture.rows)
        page.evaluate("phase='focus'")
        for _ in range(3):
            page.click("#input")
            page.wait_for_function("document.activeElement.id==='input'")
            page.keyboard.press("Tab")
            page.wait_for_function("document.activeElement.id!=='input'")
        if name == "empty":
            traces[name] = page.evaluate("samples")
            data = runpy.run_path(str(ROOT / "android-native/tests/ime-capture/capture.py"))["fixture"]()
            result["fixture_sha256"] = hashlib.sha256(data).hexdigest()
            fixture.rows = [row(m["role"], m["text"]) for m in json.loads(data)["messages"]]
    page.evaluate("phase='scroll'")
    page.hover("#messages")
    page.mouse.wheel(0, -2400)
    page.wait_for_function("samples.at(-1).gap>2000")
    page.mouse.wheel(0, 2800)
    page.wait_for_function("samples.at(-1).gap<2")
    page.fill("#input", QUESTION)
    for i, name in enumerate(("send", "cancel", "retry")):
        page.evaluate("name=>window.phase=name", name)
        if i:
            page.locator("#messages .msg").last.press("Shift+F10")
            page.click('[data-act="regen"]:visible')
        else:
            page.click("#sendBtn")
        page.wait_for_function("samples.at(-1).chars>0")
        if i == 0:
            page.hover("#messages")
            page.mouse.wheel(0, -1800)
            page.wait_for_function("samples.at(-1).gap>1500")
            page.wait_for_timeout(150)
            anchor = page.evaluate("samples.at(-1)")
            assert anchor["gap"] > 1500 and anchor["chars"] > 0
        elif i == 1:
            page.click("#stopBtn")
        page.wait_for_function("!state.streaming && !state.controller")
        page.wait_for_function("samples.at(-1).chars===0")
        if not i:
            end = page.evaluate("samples.at(-1)")
            result["reading"] = dict(anchor=anchor, settled=end)
            assert end["gap"] > 1500 and abs(end["top"] - anchor["top"]) <= 2
            page.hover("#messages")
            page.mouse.wheel(0, 10000)
            page.wait_for_function("samples.at(-1).gap<2")
        proofs[name] = verify(page, fixture.rows)
        assert len(fixture.rows) == 122
        assert digest(fixture.rows[-1]["content"]) == fixture.streams[0 if i == 1 else i]["sha256"]
    assert proofs["send"] == proofs["cancel"] != proofs["retry"]
    traces["long"] = page.evaluate("samples")
    page.reload()
    page.wait_for_selector('#messages [data-index="121"]')
    proofs["reload"] = verify(page, fixture.rows)
    assert proofs["reload"] == proofs["retry"]
    ctx.close()


def summarize(result):
    """Keep browser rAF deltas separate from Android frame evidence."""
    percentile = runpy.run_path(str(ROOT / "tools/compare_android_frame_evidence.py"))["percentile"]
    summary = {}
    for name, trace in result["traces"].items():
        for phase in (["load", "focus"] if name == "empty" else
                      ["load", "focus", "scroll", "send", "cancel", "retry"]):
            samples = [s for s in trace if s.get("phase") == phase]
            gaps = sorted(b["t"] - a["t"] for a, b in zip(samples, samples[1:]))
            assert gaps and gaps[0] > 0
            summary[name + "_" + phase] = dict(
                intervals=len(gaps), raf_p95_ms=percentile(gaps, 95), raf_max_ms=gaps[-1],
                above_16_67_ms=sum(g > 16.67 for g in gaps),
                peak_js_heap_bytes=max(s["heap"] for s in samples))
    events = [s for s in result["traces"]["long"] if "action" in s]
    assert [e["action"] for e in events] == ["sendBtn", "regen", "stopBtn", "regen"]
    assert len(result["streams"]) == 3
    for i, phase in enumerate(("send", "cancel", "retry")):
        stream = result["streams"][i]
        times = stream["writes_ms"]
        assert all(b > a for a, b in zip(times, times[1:]))
        n = len(times) - 2
        assert (0 < n < COUNT if i == 1 else n == COUNT)
        assert stream["cancelled"] == (i == 1)
        expected = "".join(f"回合{i}段{k:03d}🌙。" for k in range(n))
        assert stream["sha256"] == digest(expected) and stream["chars"] == len(expected)
        click = events[(0, 1, 3)[i]]["t"]
        samples = [s for s in result["traces"]["long"] if s.get("phase") == phase and s["t"] >= click]
        live = [s for s in samples if s["chars"]]
        assert live and all(a["chars"] <= b["chars"] for a, b in zip(live, live[1:]))
        settled = next(s for s in samples if s["t"] > live[-1]["t"] and not s["chars"])
        elapsed = settled["t"] - click
        metrics = summary["long_" + phase]
        metrics.update(first_dom_ms=live[0]["t"] - click, settled_ms=elapsed,
                       emitted_chars_per_s=1000 * stream["chars"] / (times[-1] - times[0]))
        if i == 1:
            assert live[0]["t"] < events[2]["t"] < settled["t"]
            metrics["stop_to_clear_ms"] = settled["t"] - events[2]["t"]
        else:
            metrics["end_to_end_chars_per_s"] = 1000 * stream["chars"] / elapsed
    return summary


def main():
    from playwright.sync_api import sync_playwright
    if not __debug__:
        raise RuntimeError("Assertions required")
    fixture = Fixture()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, sync_playwright() as pw:
        server.fixture = fixture
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"),
                                     args=["--enable-precise-memory-info"])
        result = dict(schema="qa51-web-v1", viewport=[1280, 800], delay_ms=DELAY * 1000,
                      playwright=importlib.metadata.version("playwright"), python=platform.python_version(),
                      capture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      browser=browser.version, os=platform.platform(), requests=fixture.requests,
                      streams=fixture.streams, head=subprocess.check_output(
                          ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())
        try:
            exercise(browser, f"http://127.0.0.1:{server.server_port}", fixture, result)
            assert not fixture.errors
        except Exception:
            print(fixture.requests, fixture.errors, file=sys.stderr)
            raise
        finally:
            browser.close()
            server.shutdown()
    result["summary"] = summarize(result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
