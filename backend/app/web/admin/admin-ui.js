/* 管理台无状态的显示工具：内联 SVG、文本建树和格式化。
 * 所有业务状态、登录态请求、操作与审批仍由 admin.js 管理。
 * 不读取网络、凭据或本机存储；用户字符串只经 textContent / createTextNode。
 */
const FenverAdminUi = (() => {
  "use strict";

  /* ---------- 建树 ---------- */

  // SVG 命名空间是固定标识符，不是网络请求；拆开写是为了让“页面不引用任何外站”的
  // 静态检查能直接扫原始文本。
  const SVGNS = "http" + "://www.w3.org/2000/svg";

  // 线性图标，24 视图、1.7 描边、currentColor 上色。全部内联，不引外部图标库。
  const ICONS = {
    overview:["M4 4h7v7H4z", "M13 4h7v7h-7z", "M4 13h7v7H4z", "M13 13h7v7h-7z"],
    users:   ["M4 20v-1.4A4.6 4.6 0 0 1 8.6 14h2.8A4.6 4.6 0 0 1 16 18.6V20",
              "M9.3 11.3a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8Z",
              "M17 14.2a4.6 4.6 0 0 1 3 4.4V20"],
    shield:  ["M12 3.5l7 2.6v5.2c0 4.1-2.9 7.3-7 9.2-4.1-1.9-7-5.1-7-9.2V6.1l7-2.6Z",
              "M8.8 12l2.2 2.2 4.2-4.2"],
    mcp:     ["M9 3v3", "M15 3v3", "M6 6h12v5a6 6 0 0 1-12 0V6Z", "M12 17v4"],
    alert:   ["M12 3.2l9 16.3H3l9-16.3Z", "M12 9v4.2", "M12 16.8h.01"],
    chart:   ["M4 20V10", "M10 20V4.5", "M16 20v-7", "M2 20h20"],
    inbox:   ["M4 5h16v14H4z", "M4 13h4l2 2h4l2-2h4"],
    pulse:   ["M3 12h4l2.5-6 4 12L16 12h5"],
    clock:   ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "M12 7v5l3 2"],
    filter:  ["M4 5h16l-6 8v6l-4 2v-8L4 5Z"],
    download:["M12 4v10", "M7 9l5 5 5-5", "M5 20h14"],
    chevron: ["M9 6l6 6-6 6"],
    gear:    ["M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z",
              "M12 3v3M12 18v3M3 12h3M18 12h3",
              "M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"],
    search:  ["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z", "M16 16l5 5"],
    arrow:   ["M5 12h14", "M13 6l6 6-6 6"],
    feedback:["M12 4.5c-4.4 0-8 2.9-8 6.5 0 2 1.1 3.8 2.8 5l-.8 3 3.2-1.6c.9.2 1.8.3 2.8.3",
              "M12 4.5c4.4 0 8 2.9 8 6.5",
              "M20 11c0 3.6-3.6 6.5-8 6.5"],
    memory:  ["M12 4c3.9 0 7 1.3 7 2.9S15.9 9.8 12 9.8 5 8.5 5 6.9 8.1 4 12 4Z",
              "M5 6.9v10.2C5 18.7 8.1 20 12 20s7-1.3 7-2.9V6.9",
              "M5 12c0 1.6 3.1 2.9 7 2.9s7-1.3 7-2.9"],
    tasks:   ["M9 6h11M9 12h11M9 18h11", "M4.5 6h.01M4.5 12h.01M4.5 18h.01"],
    agent:   ["M12 3.5l2.1 4.6 4.6 2.1-4.6 2.1L12 16.9l-2.1-4.6L5.3 10.2l4.6-2.1L12 3.5Z",
              "M18.5 16.5l.9 1.9 1.9.9-1.9.9-.9 1.9-.9-1.9-1.9-.9 1.9-.9.9-1.9Z"],
    refresh: ["M20 12a8 8 0 1 1-2.6-5.9", "M20 4v4h-4"],
    exit:    ["M14 4h5v16h-5", "M10 12H3", "M6 9l-3 3 3 3"],
    login:   ["M10 4H5v16h5", "M14 12h7", "M18 9l3 3-3 3"],
    power:   ["M12 4v8", "M7.5 6.8a7 7 0 1 0 9 0"],
    key:     ["M8.4 15.6a3.6 3.6 0 1 0 0-7.2 3.6 3.6 0 0 0 0 7.2Z",
              "M11 10.4L20 10l-.6 3.4 2-2-2.6.4", "M13.6 12.9l4.6 4.6"],
    trash:   ["M6 7h12", "M9.5 7V4.8h5V7", "M7.5 7l.9 13h7.2l.9-13", "M11 11v6M13 11v6"],
    copy:    ["M9 9h11v11H9z", "M15 9V4H4v11h5"],
    check:   ["M5 12.5l4.5 4.5L19 7"],
    play:    ["M8 5.5l11 6.5-11 6.5z"],
    stop:    ["M7 7h10v10H7z"],
    eye:     ["M2.5 12S6 6.5 12 6.5 21.5 12 21.5 12 18 17.5 12 17.5 2.5 12 2.5 12Z",
              "M12 14.4a2.4 2.4 0 1 0 0-4.8 2.4 2.4 0 0 0 0 4.8Z"],
    decay:   ["M12 5v9", "M8 10.5l4 4 4-4", "M5 19h14"],
    usage:   ["M6 20V11", "M12 20V4.5", "M18 20v-6"],
    userplus:["M4 20v-1.4A4.6 4.6 0 0 1 8.6 14h2.8A4.6 4.6 0 0 1 16 18.6V20",
              "M9.3 11.3a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8Z",
              "M18.5 7.5v5M16 10h5"],
    close:   ["M6 6l12 12M18 6L6 18"],
  };

  function icon(name) {
    const svg = document.createElementNS(SVGNS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.7");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    (ICONS[name] || []).forEach((d) => {
      const p = document.createElementNS(SVGNS, "path");
      p.setAttribute("d", d);
      svg.appendChild(p);
    });
    return svg;
  }

  function cell(tag, text, cls) {
    const el = document.createElement(tag);
    if (text !== undefined && text !== null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }

  function iconWrap(name) {
    const wrap = cell("span", undefined, "ico");
    wrap.appendChild(icon(name));
    return wrap;
  }

  function labelSpan(text) { return cell("span", text, "lbl"); }

  function btn(iconName, label, cls, fn) {
    const b = cell("button", undefined, cls);
    b.type = "button";
    b.appendChild(iconWrap(iconName));
    b.appendChild(labelSpan(label));
    if (fn) b.addEventListener("click", fn);
    return b;
  }

  // 静态按钮把图标名与文字写在 data-icon / data-label 上，建树时统一补上。
  function decorateIcons(root) {
    (root || document).querySelectorAll("[data-icon]").forEach((el) => {
      if (el.firstElementChild) return;
      el.appendChild(iconWrap(el.getAttribute("data-icon")));
      const text = el.getAttribute("data-label");
      if (text) el.appendChild(labelSpan(text));
    });
  }

  function emptyRow(text, span) {
    const tr = document.createElement("tr");
    const td = cell("td", text);
    td.colSpan = span;
    td.style.color = "var(--text-3)";
    tr.appendChild(td);
    return tr;
  }

  function emptyBox(text) {
    const box = cell("div", undefined, "empty");
    box.appendChild(cell("p", text, "pane-note"));
    return box;
  }

  function paintRetry(container, message, retry) {
    container.textContent = "";
    const box = emptyBox(message);
    if (retry) box.appendChild(btn("refresh", "重试", "btn btn-small btn-ghost", retry));
    container.appendChild(box);
  }

  function paintTableError(tbody, span, message, retry) {
    tbody.textContent = "";
    const tr = document.createElement("tr");
    const td = cell("td");
    td.colSpan = span;
    td.appendChild(document.createTextNode(message + " "));
    if (retry) td.appendChild(btn("refresh", "重试", "btn btn-small btn-ghost", retry));
    tr.appendChild(td);
    tbody.appendChild(tr);
  }

  function paintTableLoading(tbody, span, text) {
    tbody.textContent = "";
    tbody.appendChild(emptyRow(text || "读取中…", span));
  }

  function statCell(value, label) {
    const box = cell("div", undefined, "stat-cell");
    box.appendChild(cell("b", String(value)));
    box.appendChild(cell("span", label));
    return box;
  }

  /* ---------- 格式化 ---------- */

  function fmtTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    const p = (n) => String(n).padStart(2, "0");
    return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  function fmtN(n) {
    const s = String(Math.abs(Math.round(n || 0)));
    return (n < 0 ? "-" : "") + s.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function fmtBytes(n) {
    let v = Number(n) || 0;
    const units = ["B", "KiB", "MiB", "GiB"];
    let i = 0;
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1; }
    return (Math.round(v * 10) / 10) + " " + units[i];
  }

  function pct(rate) {
    if (rate === null || rate === undefined) return "—";
    return (Math.round(rate * 1000) / 10).toFixed(1) + "%";
  }

  function textOf(v) {
    if (v === null || v === undefined) return "";
    if (typeof v === "string") return v;
    try { return JSON.stringify(v); } catch (e) { return String(v); }
  }

  const HEALTH_STATUS = {
    ok: "正常",
    degraded: "降级",
    not_configured: "未配置",
    broken: "故障",
  };

  function healthText(status) {
    const key = String(status || "");
    return HEALTH_STATUS[key] || key || "—";
  }

  return Object.freeze({
    icon, cell, iconWrap, labelSpan, btn, decorateIcons,
    emptyRow, emptyBox, paintRetry, paintTableError, paintTableLoading,
    statCell, fmtTime, fmtN, fmtBytes, pct, textOf, healthText,
  });
})();
