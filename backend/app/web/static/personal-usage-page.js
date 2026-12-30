"use strict";

/* Owner-bound read-only usage. The server, not the browser, determines today
 * and the ledger scope. No billing math, credentials, storage or polling. */
function createPersonalUsagePage({ $, API, scope, visible }) {
  let serial = 0;
  let abort = null;
  let selected = "";
  let days = [];

  const validDay = v => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v);
  const counter = v => Number.isSafeInteger(v) && v >= 0;
  const same = (a, b) => a && b && a.owner === b.owner &&
    a.generation === b.generation && a.origin === b.origin;
  const fields = ["calls", "total_tokens", "unknown_usage"];

  function normalize(data, wanted) {
    if (!data || !validDay(data.day) || (wanted && data.day !== wanted) ||
        !Array.isArray(data.days) || !Array.isArray(data.rows) || !data.totals ||
        !data.days.every(validDay) || !fields.every(k => counter(data.totals[k])) ||
        data.totals.tokens_are_floor !== (data.totals.unknown_usage > 0)) return null;
    const rows = [];
    for (const row of data.rows) {
      if (!row || !row.provider || typeof row.provider.name !== "string" ||
          !fields.every(k => counter(row[k])) ||
          row.tokens_are_floor !== (row.unknown_usage > 0) ||
          !["operator","user"].includes(row.paid_by)) return null;
      rows.push({ name: row.provider.name, paidBy: row.paid_by, calls: row.calls,
                  tokens: row.total_tokens, unknown: row.unknown_usage });
    }
    for (const k of fields) {
      const sum = data.rows.reduce((n, r) => n + r[k], 0);
      if (!counter(sum) || sum !== data.totals[k]) return null;
    }
    return { day: data.day, days: [...new Set(data.days)].sort().reverse(), rows,
      calls: data.totals.calls, tokens: data.totals.total_tokens, unknown: data.totals.unknown_usage };
  }

  function setOptions() {
    const select = $("personalUsageDay");
    select.replaceChildren();
    const today = document.createElement("option");
    today.value = "";
    today.textContent = "今天（服务器日期）";
    select.append(today);
    for (const day of days) {
      const option = document.createElement("option");
      option.value = day;
      option.textContent = day;
      select.append(option);
    }
    if (selected && !days.includes(selected)) selected = "";
    select.value = selected;
    select.disabled = !days.length;
  }

  function clear(status) {
    for (const id of ["personalUsageCalls","personalUsageTokens","personalUsageUnknown"]) {
      $(id).textContent = "—";
    }
    $("personalUsageRows").replaceChildren();
    $("personalUsageStatus").textContent = status;
  }

  function reset() {
    serial++;
    abort?.abort();
    abort = null;
    selected = "";
    days = [];
    clear("尚未查询，请刷新");
    setOptions();
    $("personalUsageRefresh").disabled = false;
  }

  function render(data) {
    $("personalUsageCalls").textContent = String(data.calls);
    $("personalUsageTokens").textContent = (data.unknown ? "至少 " : "") + String(data.tokens);
    $("personalUsageUnknown").textContent = String(data.unknown);
    const box = $("personalUsageRows");
    box.replaceChildren();
    for (const row of data.rows) {
      const card = document.createElement("div");
      card.className = "personal-usage-entry";
      const name = document.createElement("div");
      name.className = "set-lbl";
      name.textContent = row.name;
      const detail = document.createElement("p");
      detail.className = "pane-note";
      detail.textContent = (row.paidBy === "user" ? "本人模型服务" : "平台模型服务") +
        " · " + row.calls + " 次 · " + (row.unknown ? "至少 " : "") +
        row.tokens + " Token" + (row.unknown ? " · " + row.unknown + " 次用量未知" : "");
      card.append(name, detail);
      box.append(card);
    }
    $("personalUsageStatus").textContent = data.day + " · " +
      (data.unknown ? "部分服务商未返回用量，Token 为已知下限。" :
        (data.calls ? "用量来自服务商已回传统计。" : "该日没有记录到模型调用。"));
    days = data.days;
    if (selected && !days.includes(selected)) days = [selected, ...days];
    setOptions();
  }

  async function refresh() {
    const auth = scope();
    if (!visible() || !auth) { reset(); return; }
    const n = ++serial, wanted = selected;
    abort?.abort();
    const controller = new AbortController();
    abort = controller;
    const deadline = setTimeout(() => controller.abort(), 15000);
    clear("正在查询本人用量…");
    $("personalUsageRefresh").disabled = true;
    $("personalUsageDay").disabled = true;
    const current = () => n === serial && visible() && same(auth, scope());
    try {
      const response = await API.personalUsage(auth.owner, wanted, controller.signal);
      if (!current()) {
        if (n === serial) reset();
        return;
      }
      const data = normalize(response, wanted);
      if (!data) throw new Error("invalid usage payload");
      render(data);
    } catch (_) {
      if (current()) clear("暂时无法核对本人用量，请刷新重试。");
      else if (n === serial) reset();
    } finally {
      clearTimeout(deadline);
      if (current()) {
        abort = null;
        $("personalUsageRefresh").disabled = false;
        $("personalUsageDay").disabled = !days.length;
      }
    }
  }

  function show() { reset(); return refresh(); }
  function bind() {
    $("personalUsageRefresh").onclick = () => refresh();
    $("personalUsageDay").onchange = () => {
      const value = $("personalUsageDay").value;
      selected = days.includes(value) ? value : "";
      return refresh();
    };
  }

  return { reset, show, refresh, bind };
}
createPersonalUsagePage.pageModuleVersion = 1;
if (typeof module !== "undefined") module.exports = { createPersonalUsagePage };
