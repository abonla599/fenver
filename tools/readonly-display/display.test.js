// Run with node --test tools/readonly-display/display.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const { parseDisplay, renderDisplay } = require("./display.js");

const { accepted, fallback: rejected, original } = require("./contract.json");
const { text, list, table } = accepted;

// Collect only tag names and literal content, without a browser dependency.
function element(tag) {
  return {
    tag, children: [], ownerDocument: { createElement: element },
    appendChild(child) { this.children.push(child); },
    replaceChildren(child) { this.children = [child]; },
    set textContent(value) { this.children = [value]; }
  };
}

function tree(node) {
  return typeof node === "string" ? node : [node.tag, ...node.children.map(tree)];
}

test("Text, List and Table replace previous content and preserve literal strings", () => {
  const view = element("div");
  const show = data => renderDisplay(view, JSON.stringify(data), original);
  show(list);
  assert.deepEqual(tree(view), ["div", ["ul", ["li", "薄荷"], ["li", "罗勒"]]]);
  show(table);
  assert.deepEqual(tree(view), ["div", ["table",
    ["thead", ["tr", ["th", "植物"], ["th", "数量"]]],
    ["tbody", ["tr", ["td", "薄荷"], ["td", "三片"]]]]]);
  show(text);
  assert.deepEqual(tree(view), ["div", "春天 🌱"]);
  show({ ...text, text: "<a>链接</a>" });
  assert.deepEqual(tree(view), ["div", "<a>链接</a>"]);
});

function fallback(source) {
  assert.equal(parseDisplay(source), null);
  const view = element("div");
  renderDisplay(view, JSON.stringify(table), original);
  renderDisplay(view, source, original);
  assert.deepEqual(tree(view), ["div", original]);
}

test("shared fixtures preserve accepted data or restore the entire original", () => {
  for (const [name, data] of Object.entries(accepted)) {
    assert.deepEqual(parseDisplay(JSON.stringify(data)), data, name);
  }
  for (const data of Object.values(rejected)) fallback(JSON.stringify(data));
});

test("invalid fields and malformed data restore plain text", () => {
  for (const source of [undefined, null, "{", "null", "[]", "1"]) fallback(source);
  for (const data of [
    { ...text, version: "1" },
    { ...text, action: "open" }, { ...list, url: "" }, { ...table, script: "" },
    { ...text, text: "  " }, { ...list, items: [text] },
    { ...table, columns: [] }, { ...table, rows: [["薄荷"]] },
    { ...table, rows: [...table.rows, ["罗勒", 2]] }
  ]) fallback(JSON.stringify(data));
});

test("inclusive UTF-16, list and table limits", () => {
  assert.equal(accepted.sixColumns.columns.length, 6);
  const repeat = (n, item) => Array(n).fill(item);
  for (const [limit, make] of [
    [2048, n => ({ ...text, text: "🌱".repeat(1024) + "叶".repeat(n - 2048) })],
    [256, n => ({ ...list, items: ["叶".repeat(n)] })],
    [256, n => ({ ...table, columns: ["叶".repeat(n), "数量"] })],
    [256, n => ({ ...table, rows: [["叶".repeat(n), "三片"]] })],
    [20, n => ({ ...list, items: repeat(n, "叶") })],
    [20, n => ({ ...table, rows: repeat(n, table.rows[0]) })]
  ]) {
    assert.deepEqual(parseDisplay(JSON.stringify(make(limit))), make(limit));
    fallback(JSON.stringify(make(limit + 1)));
  }
  fallback(JSON.stringify({ ...table, columns: repeat(7, "列"), rows: [repeat(7, "值")] }));
  const full = JSON.stringify(text).padEnd(8192);
  assert.deepEqual(parseDisplay(full), text);
  fallback(full + " ");
});

test("canonical message projection only accepts explicit typed ordinary answer data", () => {
  const fs = require("node:fs");
  const path = require("node:path");
  const vm = require("node:vm");
  const api = require("./display.js");
  const js = fs.readFileSync(path.resolve(__dirname, "../../backend/app/web/static/app.js"), "utf8");
  const part = js.slice(js.indexOf("function isServerEvent(m)"), js.indexOf("function quoteMessage(m, node)"));
  const ctx = vm.createContext({ FenverReadonlyDisplay: api, MESSAGE_REACTIONS: [] });
  vm.runInContext(part, ctx);
  const base = { role:"assistant", content:"完整原文", message_ref:"row", message_id:"answer" };
  const row = ctx.projectCanonicalWebRow({ ...base, readonly_display: list });
  assert.equal(row.content, base.content);
  assert.deepEqual(api.parseDisplay(row._readonlyDisplay), list);
  assert.equal(api.canonicalSource(JSON.stringify(list)), null);
  const absent = [
    base,
    { ...base, content: JSON.stringify(list) },
    { ...base, readonly_display: { ...list, version:2 } },
    { ...base, readonly_display: JSON.stringify(list) },
    { ...base, role:"user", readonly_display:list },
    { ...base, task_result_id:"task", readonly_display:list },
    { ...base, transient:true, readonly_display:list },
    { ...base, message_id:null, readonly_display:list }
  ];
  for (const r of absent) {
    assert.equal(ctx.projectCanonicalWebRow(r, row)._readonlyDisplay, undefined);
  }
});
