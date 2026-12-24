"""Public-only visual motion. Test real site.js with a small deterministic DOM."""
from pathlib import Path
import re
import shutil
import subprocess
import pytest

SITE = Path(__file__).resolve().parents[2] / "backend/app/web/site"
CSS = (SITE / "site.css").read_text(encoding="utf-8")
JS = (SITE / "site.js").read_text(encoding="utf-8")


def test_public_rounding_and_unnumbered_faq_layout():
    assert "--public-panel-radius: 26px;" in CSS
    assert "--public-card-radius: 20px;" in CSS
    assert "--public-pill-radius: 999px;" in CSS
    assert ".landing .btn, .archive .btn {\n  border-radius: var(--public-pill-radius)" in CSS
    assert ".landing .faq-list summary {\n  grid-template-columns: minmax(0,1fr) 30px;" in CSS
    assert ".landing .faq-list details p { font-size: .91rem; padding: 0 20px 20px; }" in CSS
    assert "grid-template-columns: minmax(0,1fr) 28px;" in CSS
    assert ".landing #shots.demo-panel {" in CSS and ".demo-phone {" in CSS
    assert "backdrop-filter: blur(14px)" in CSS
    assert ".archive .release { border-radius: var(--public-panel-radius);" in CSS
    assert '<details><summary>谁能看到我的数据？</summary>' in (SITE / "index.html").read_text()


def test_motion_never_hides_content_and_is_compositor_only():
    assert ".js .reveal { opacity: 0" not in CSS
    assert "setTimeout(showAll" not in JS and "setInterval" not in JS
    assert "motionObserver.unobserve(en.target)" in JS
    assert "Math.min(order, 3)" in JS
    assert "motionCompleted.indexOf(en.target)" in JS
    assert "en.target.contains(document.activeElement)" in JS
    assert 'if (ev.persisted) stopMotion();' in JS
    assert ".motion-ready .motion-enter:focus-within" in CSS
    assert "prefers-reduced-motion: reduce" in CSS
    assert "animation: none !important; transition: none !important;" in CSS
    for name in ("public-rise",):
        pattern = r"@keyframes " + name + r"\s*\{\s*(?:from|0%)\s*\{([^}]*)\}\s*(?:to|100%)\s*\{([^}]*)\}\s*\}"
        match = re.search(pattern, CSS)
        assert match
        for block in match.groups():
            properties = set(re.findall(r"([\w-]+)\s*:", block))
            assert properties == {"opacity", "transform"}


NODE_HARNESS = r"""
const vm = require("node:vm");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(process.argv[1], "utf8");
function classes() {
  const held = new Set();
  return {add(...ss) {ss.forEach(s => held.add(s));},
          remove(...ss) {ss.forEach(s => held.delete(s));},
          contains(s) {return held.has(s);}};
}
function node(top) {
  return {classList: classes(), getBoundingClientRect() {return {top};},
    contains(other) {return other === this || (other && other.parent === this);}};
}
function setup(reduce, ioSupport = true, broken = false) {
  const root = {classList: classes()};
  const targets = [node(200), node(1000), node(1010), node(1020), node(1300), node(1500)];
  const observers = [], events = {}, prefs = {};
  const document = {
    documentElement: root, activeElement: null,
    querySelectorAll(q) {return q.includes(".landing main") ? targets : [];},
    getElementById() {return null;}, querySelector() {return null;},
  };
  const window = {
    innerHeight: 800,
    matchMedia() {return {matches: reduce, addEventListener(ev, fn) {prefs[ev] = fn;}};},
    addEventListener(ev, fn) {events[ev] = fn;},
  };
  class Observer {
    constructor(cb) {
      if (broken) throw Error("observer unavailable");
      this.cb = cb; this.observed = new Set(); this.disconnected = false;
      observers.push(this);
    }
    observe(n) {this.observed.add(n);}
    unobserve(n) {this.observed.delete(n);}
    disconnect() {this.disconnected = true; this.observed.clear();}
    emit(items) {this.cb(items.map(([target, isIntersecting]) => ({target, isIntersecting})));}
  }
  if (ioSupport) window.IntersectionObserver = Observer;
  vm.runInNewContext(source, {window, document, IntersectionObserver: ioSupport ? Observer : undefined,
    setTimeout() {throw Error("Unexpected reveal timer");}, clearTimeout() {}});
  return {root, targets, observers, events, prefs, document};
}

const s = setup(false);
const has = (el, cls) => el.classList.contains(cls);
assert(has(s.root, "motion-ready"));
const o = s.observers[0];
const [visible, a, b, c, d, focused] = s.targets;
assert(!o.observed.has(visible), "initially visible content stays still");
assert(o.observed.has(a) && o.observed.has(d));
s.events.pageshow({persisted: false});
assert(!o.disconnected, "normal load does not prematurely stop scroll reveals");
assert(!has(a,"motion-enter"));
o.emit([[a,false]]);
assert(!has(a,"motion-enter") && o.observed.has(a));
o.emit([[a,true],[b,true],[c,true],[d,true]]);
assert(has(a,"motion-enter") && !has(a,"motion-order-1"));
assert(has(b,"motion-order-1") && has(c,"motion-order-2") && has(d,"motion-order-3"));
assert(!o.observed.has(a), "entered target unobserved");
o.emit([[a,true],[b,true]]);
assert(!has(a,"motion-order-1"), "late repeated entries cannot restart motion");
s.document.activeElement = {parent:focused};
o.emit([[focused,true]]);
assert(!has(focused,"motion-enter"), "focused control never fades");
s.prefs.change({matches:true});
assert(!has(s.root,"motion-ready") && o.disconnected);
assert(!has(b,"motion-enter") && !has(b,"motion-order-1"));

const reduced = setup(true);
assert(!has(reduced.root,"motion-ready") && reduced.observers.length === 0);
const unsupported = setup(false, false);
assert(!has(unsupported.root,"motion-ready") && unsupported.observers.length === 0);
const failing = setup(false, true, true);
assert(!has(failing.root,"motion-ready"));
const restored = setup(false);
restored.events.pageshow({persisted:true});
assert(!has(restored.root,"motion-ready") && restored.observers[0].disconnected);
console.log("public site motion DOM checks passed");
"""


def test_actual_site_js_reveals_once_and_respects_preference_changes():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is unavailable")
    result = subprocess.run([node, "-e", NODE_HARNESS, str(SITE / "site.js")],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "public site motion DOM checks passed" in result.stdout



def test_ambient_motion_has_pause_and_reduced_motion_control():
    assert "animation: ambient-drift 12s" in CSS
    assert "animation-play-state: paused" in CSS
    assert "prefers-reduced-motion: reduce" in CSS
    assert ".landing .ambient-field" in CSS
    assert 'motionToggle.setAttribute("aria-pressed"' in JS
    assert 'if (ev.matches) motionToggle.hidden = true' in JS
    assert '@keyframes ambient-drift' in CSS



def test_demo_interaction_does_not_send_or_replace_draft_on_card_body():
    demo = JS.split("/* ---------- 官网互动示意", 1)[1].split("/* ---------- 导航高亮", 1)[0]
    body = demo.split('querySelectorAll("[data-demo-topic]")', 1)[1].split('querySelectorAll("[data-demo-prompt]")', 1)[0]
    filling = demo.split('querySelectorAll("[data-demo-prompt]")', 1)[1].split('demoInput.addEventListener("keydown"', 1)[0]
    assert 'demoInput.placeholder = "围绕此内容展开对话"' in body
    assert "demoInput.value =" not in body
    assert 'demoInput.value = button.getAttribute("data-demo-prompt")' in filling
    assert 'if (ev.key === "Enter") { ev.preventDefault();' in demo
    assert "demoHome.hidden = open" in demo and "demoProfile.hidden = !open" in demo
    for forbidden in ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "WebSocket", "navigator.sendBeacon"):
        assert forbidden not in demo
    assert 'inset: auto 9px -6px; height: 6px;' in CSS
    assert 'inset: auto 17px -12px;' in CSS
