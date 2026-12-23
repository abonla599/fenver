"""Administrative stateless presentation refactor: exercise the actual loaded code."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app.web import web_router
from tests._admin_script_source import admin_script_paths

ADMIN = Path(web_router.ADMIN_DIR)


def test_admin_presentation_asset_is_same_origin_versioned_and_loaded_first(client):
    paths = admin_script_paths(ADMIN)
    assert [path.name for path in paths] == ["admin-ui.js", "admin.js"]

    page = client.get("/admin/")
    token = web_router.asset_token()
    assert page.status_code == 200
    # The browser sees both scripts, in dependency order, from the same build.
    assert re.findall(r'<script src="([^"]+)"', page.text) == [
        f"admin-ui.js?v={token}", f"admin.js?v={token}",
    ]
    for path in paths:
        endpoint = "/admin/" + path.name
        fresh = client.get(endpoint, params={"v": token})
        assert fresh.status_code == 200
        assert fresh.headers["cache-control"] == web_router.IMMUTABLE
        assert fresh.content == path.read_bytes()
        assert client.get(endpoint).headers["cache-control"] == "no-cache"
        assert client.get(endpoint, params={"v": "1970"}).headers["cache-control"] == "no-cache"


_DRIVER = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

class El {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attrs = {};
    this.listeners = {};
    this.style = {};
    this._text = "";
  }
  set innerHTML(_) { throw new Error("HTML sink"); }
  set textContent(text) { this._text = String(text); this.children = []; }
  get textContent() {
    return this._text + this.children.map((child) => child.textContent).join("");
  }
  get firstElementChild() { return this.children[0]; }
  appendChild(child) { this.children.push(child); return child; }
  setAttribute(key, value) { this.attrs[key] = value; }
  getAttribute(key) { return this.attrs[key] || null; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  click() { this.listeners.click(); }
}

let reloads = 0;
let legacyClears = 0;
const decorated = new El("button");
decorated.setAttribute("data-icon", "refresh");
decorated.setAttribute("data-label", "刷新");
const document = {
  body: new El("body"),
  createElement: (tag) => new El(tag),
  createElementNS: (ns, tag) => {
    const el = new El(tag);
    el.ns = ns;
    return el;
  },
  createTextNode: (text) => {
    const el = new El("#text");
    el.textContent = text;
    return el;
  },
  querySelectorAll: () => [decorated],
};
const sandbox = {
  document,
  location: { reload: () => { reloads += 1; } },
  localStorage: { removeItem: (key) => {
    assert.equal(key, "accessToken");
    legacyClears += 1;
  } },
  fetch: () => { throw new Error("presentation must not make requests"); },
};
vm.createContext(sandbox);
const script = fs.readFileSync(process.argv[2], "utf8");
const ui = vm.runInContext(script + "\nFenverAdminUi;", sandbox);
assert.equal(Object.isFrozen(ui), true);

assert.equal(ui.fmtTime(null), "—");
assert.equal(ui.fmtTime("not-a-date"), "not-a-date");
assert.equal(ui.fmtTime("2026-12-23T01:02:00"), "12-23 01:02");
assert.equal(ui.fmtN(1234.7), "1,235");
assert.equal(ui.fmtN(-1234.7), "-1,235");
assert.equal(ui.fmtBytes(1536), "1.5 KiB");
assert.equal(ui.fmtBytes(null), "0 B");
assert.equal(ui.pct(null), "—");
assert.equal(ui.pct(0.1234), "12.3%");
assert.equal(ui.textOf(undefined), "");
assert.equal(ui.textOf({key: "value"}), '{"key":"value"}');
assert.equal(ui.healthText("degraded"), "降级");
assert.equal(ui.healthText("future-state"), "future-state");

const hostile = '<img src=x onerror="alert(1)">';
const cell = ui.cell("td", hostile, "name");
assert.equal(cell.textContent, hostile);
assert.equal(cell.children.length, 0);
assert.equal(cell.className, "name");
const svg = ui.icon("refresh");
assert.equal(svg.tag, "svg");
assert.equal(svg.ns, "http://www.w3.org/2000/svg");
assert.equal(svg.attrs["aria-hidden"], "true");
assert.ok(svg.children.length > 0);
ui.decorateIcons();
ui.decorateIcons();
assert.equal(decorated.children.length, 2);
assert.equal(decorated.textContent, "刷新");

let retryClicks = 0;
const tbody = new El("tbody");
ui.paintTableLoading(tbody, 9, "loading");
assert.equal(tbody.textContent, "loading");
assert.equal(tbody.children[0].children[0].colSpan, 9);
ui.paintTableError(tbody, 9, hostile, () => { retryClicks += 1; });
assert.equal(tbody.children.length, 1);
const td = tbody.children[0].children[0];
assert.equal(td.colSpan, 9);
assert.equal(td.children[0].textContent, hostile + " ");
td.children[1].click();
assert.equal(retryClicks, 1);
assert.equal(ui.statCell(123, "条").textContent, "123条");

// A stale cached HTML shell may have no helper. The actual business entry must
// show a refresh action and not make a request, instead of an invisible error.
const stale = {
  document, location: sandbox.location, localStorage: sandbox.localStorage,
  fetch: sandbox.fetch,
};
vm.createContext(stale);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), stale);
assert.equal(legacyClears, 1);
assert.equal(document.body.children.length, 1);
const box = document.body.children[0].children[0];
assert.equal(box.children[0].attrs.role, "alert");
assert.equal(box.children[0].textContent, "管理台资源未载入，请刷新重试。");
box.children[1].click();
assert.equal(reloads, 1);
"""


def test_admin_ui_real_script_preserves_format_text_safety_and_retry(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is required for the behavior probe")
    driver = tmp_path / "admin-ui-probe.js"
    driver.write_text(_DRIVER, encoding="utf-8")
    result = subprocess.run(
        [node, str(driver), str(ADMIN / "admin-ui.js"), str(ADMIN / "admin.js")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
