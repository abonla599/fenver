"use strict";

// 流式消息与历史消息共用渲染逻辑。每个聊天视图只拥有自己的计时器。
function createChatTrace($) {
  /* ---------------- 过程留痕（v0.29.0） ----------------
   * 流上的 thinking / tool_call / tool_result / search 四类帧在内存里累积成 holder.trace
   * （步的形状与服务端落盘的 done.trace 同一套 kind 字段），画在气泡正文上方那块可折叠
   * 面板里，历史回放走同一个渲染函数。四条纪律，都是这条特性最容易做错的地方：
   * ① 安全：服务端与模型给的每一个字符串只当文本进 DOM（createElement + textContent）。
   *    搜索结果的标题/摘要/网址是别人写的网页内容，拼进 innerHTML 就是 XSS；href 只认
   *    http(s)，服务端已经过滤过一轮，客户端再判一次（纵深防御，`javascript:` 走不到那行）。
   * ② 频率：帧来得比帧率快得多，所以累积不碰 DOM，重画统一走 runStream 那条
   *    STREAM_PAINT_MS 节流闸门（v0.39 起是固定 setTimeout，不再是 rAF）；
   *    而且每一拍只补新出现的步、只重画被帧改脏的那一步——30 条 thinking 分片不该变成
   *    30 行，也不该有 30 次整块重建。
   * ③ 默认：流式期间展开、`done` 落定后自动折叠（plan §7）。人手动点过之后
   *    panel.dataset.manual 落一枚标记，之后任何自动逻辑都不再碰它的开合。
   * ④ 收尾：`.typing`/`data-live` 那套既有清理顺带把 trace 的"进行中"呼吸态摘掉——
   *    一条已经答完的消息不该还在闪。
   */
  const TRACE_KIND_CLASS = { thinking: "trace-thinking", tool: "trace-tool",
                             search: "trace-search", omitted: "trace-omitted" };

  /** 这个网址能不能当链接用：只放行 http(s)，其余（含空串）一律按纯文本画。 */
  function traceSafeUrl(url) {
    const s = String(url == null ? "" : url).trim();
    return /^https?:\/\/\S+$/i.test(s) ? s : "";
  }

  /** 毫秒 → 一位小数的秒：面板里所有时长同一个口径（与原生 fmtTraceSecs 逐字同格式）。
   *  固定一位小数不留退路：原生那边是 "%.1fs"，这里 toFixed(1) 与之逐字对齐，
   *  "18.7s" 与 "18.70s"/"18s" 两种写法各说一遍就是双端长岔的开始。 */
  function fmtTraceSecs(ms) {
    const n = Number(ms) || 0;
    return (n / 1000).toFixed(1) + "s";
  }

  /** 搜索源名的上屏口径（v0.32 W3）：三端同一张表——backend/app/core/stream_events.py
   *  的 SEARCH_SOURCE_LABELS/SEARCH_SOURCE_PREFIX 与本文件与 ChatUi.kt 逐字互锁。
   *  已知源给中文名；未知源原样显示：新源进链时不许有一端把它编没或写错。 */
  const SEARCH_SOURCE_LABELS = { bocha: "博查", tavily: "Tavily", bing: "必应" };
  const SEARCH_SOURCE_PREFIX = " · 来自 ";
  function searchSourceName(source) {
    const s = String(source == null ? "" : source).trim();
    if (!s) return "";
    return SEARCH_SOURCE_LABELS[s] || s;
  }

  /** 折叠着也能读的那一行标题：查看 3 个步骤 · 5 个网页 / 收起 3 个步骤（v0.30 与原生同文案）。
   *  展开态换动词是原生那版定的口径（"查看/收起"），两边各写一套就是体验分裂。
   *  步数不数 omitted 那一条：它是"这里被裁过"的记账，不是一步，算进去等于虚报进度。 */
  function traceSummaryText(trace, open) {
    const steps = Array.isArray(trace) ? trace : [];
    let pages = 0;
    let counted = 0;
    steps.forEach((s) => {
      if (s && s.kind === "search") pages += (s.results || []).length;
      if (!s || s.kind !== "omitted") counted += 1;
    });
    const head = (open ? "收起 " : "查看 ") + counted + " 个步骤";
    return pages ? head + " · " + pages + " 个网页" : head;
  }

  /** 一步一行。每一个值都走 textContent：这里没有任何一处字符串拼接进 HTML。 */
  function traceStepNode(step) {
    const s = step && typeof step === "object" ? step : {};
    const row = document.createElement("div");
    row.className = "trace-step " + (TRACE_KIND_CLASS[s.kind] || "trace-other");

    if (s.kind === "thinking") {
      // 思考文本与答案要一眼分得开：矮一档墨色 + 左边一道竖线（v0.30 与原生同排版）。
      // 原来靠斜体：中文没有斜体字形，浏览器只会把字拉斜，读着更累。样式在 .trace-thinking
      row.textContent = String(s.text || "");
      return row;
    }
    if (s.kind === "omitted") {
      row.textContent = "…中间 " + (Number(s.count) || 0) + " 步已省略…";
      return row;
    }
    if (s.kind === "tool") {
      const line = document.createElement("div");
      line.className = "trace-tool-line";
      const pending = !!s.pending;
      const mark = document.createElement("span");
      mark.className = "trace-tool-status " + (pending ? "pending" : (s.ok ? "ok" : "bad"));
      // v0.30 与原生对齐：三态（进行中/成功/失败）一律 CSS 画，这里一个字都不填。
      // 原来填的是 ✓/✗/… 字形——浏览器基本都有这些字形所以网页没出过事，但"两套客户端
      // 两套标记"本身就是分裂，而原生那边已经真机判过缺字变豆腐块（Icons.kt 那一族）。
      mark.setAttribute("aria-hidden", "true");
      const label = document.createElement("span");
      label.className = "trace-tool-label";
      label.textContent = String(s.label || s.name || "工具调用");
      line.append(mark, label);
      const ms = Number(s.elapsed_ms) || 0;
      if (!pending && ms > 0) {
        const time = document.createElement("span");
        time.className = "trace-tool-time";
        time.textContent = fmtTraceSecs(ms);
        line.appendChild(time);
      }
      row.appendChild(line);
      if (!pending && s.summary) {
        const sum = document.createElement("div");
        sum.className = "trace-tool-summary";
        sum.textContent = String(s.summary);
        row.appendChild(sum);
      }
      if (s.truncated) {
        const note = document.createElement("div");
        note.className = "trace-tool-truncated";
        note.textContent = "输出过长，给模型的那一份已截断";
        row.appendChild(note);
      }
      return row;
    }
    if (s.kind === "search") {
      const q = document.createElement("div");
      q.className = "trace-search-query";
      // 与原生 TraceStepRow 的 search 臂同形：一枚"看见过程"的眼 + 「搜索：」那句。
      // 眼是 CSS 画的（.trace-eye），这里只 append 一个空 span：一个字形都不往 DOM 里打。
      const eye = document.createElement("span");
      eye.className = "trace-eye";
      eye.setAttribute("aria-hidden", "true");
      // W3：帧/步带 source 时在标题行尾追加「 · 来自 X」；没有（W1 之前的历史步、
      // 或全链空的旧帧）就连前缀一起省，与 v0.30 已锁文案逐字一致。
      const src = searchSourceName(s.source);
      q.append(eye, document.createTextNode("搜索：" + String(s.query || "") +
        (src ? SEARCH_SOURCE_PREFIX + src : "")));
      row.appendChild(q);
      const list = document.createElement("div");
      list.className = "trace-results";
      (Array.isArray(s.results) ? s.results : []).forEach((r) => {
        list.appendChild(traceResultNode(r));
      });
      row.appendChild(list);
      return row;
    }
    // 认不出的步（服务端以后加新 kind，或被截断只剩半条）：能给字就给字，猜形状是错的方向
    row.textContent = String(s.text || s.summary || s.label || "");
    return row;
  }

  /** 一条命中网页：标题是链接（仅在 http(s) 时），摘要在下一行。 */
  function traceResultNode(r) {
    const item = document.createElement("div");
    item.className = "trace-result";
    const row = document.createElement("div");
    row.className = "trace-result-line";
    const url = traceSafeUrl(r && r.url);
    const title = document.createElement(url ? "a" : "span");
    title.className = "trace-result-title";
    // 服务端把非 http 的网址抹成了空串：那种行没有链接可给，标题按纯文本画
    title.textContent = String((r && r.title) || url || "（无标题）");
    if (url) {
      title.href = url;
      title.target = "_blank";
      title.rel = "noopener noreferrer";
    } else {
      title.classList.add("trace-result-plain");
    }
    row.appendChild(title);
    const host = document.createElement("span");
    host.className = "trace-result-host";
    let hostName = "";
    if (url) {
      try { hostName = new URL(url).host; } catch (_) { hostName = ""; }
    }
    host.textContent = hostName;
    row.appendChild(host);
    item.appendChild(row);
    if (r && r.snippet) {
      const sn = document.createElement("div");
      sn.className = "trace-result-snippet";
      sn.textContent = String(r.snippet);
      item.appendChild(sn);
    }
    return item;
  }

  /** 面板的开合：`hidden` 类是本仓库既有的习惯（没有用 <details>，老 WebView 不好统一样式）。
   *  v0.30：箭头不再换 ▾/▸ 两个字形——CSS 里画一枚下箭头，`.open` 那一档转 180°，
   *  与原生 IconChevronDown + rotate(chevron) 同一做法。标题的动词跟着开合换
   *  （查看/收起），所以这里要重算一次 summary 文案。 */
  function setTraceOpen(panel, open) {
    if (!panel) return;
    const on = !!open;
    panel.classList.toggle("open", on);
    const steps = panel.querySelector(".trace-steps");
    if (steps) steps.classList.toggle("hidden", !on);
    const summary = panel.querySelector(".trace-summary");
    if (summary) summary.textContent = traceSummaryText(panel._traceLast || [], on);
    const head = panel.querySelector(".trace-head");
    if (head) head.setAttribute("aria-expanded", on ? "true" : "false");
  }

  /** 现在正在跑的那一步：工具发出去了还没等到结果。没有则 null（态由调用方给的话填）。 */
  function traceRunningStep(trace) {
    const steps = Array.isArray(trace) ? trace : [];
    for (let i = steps.length - 1; i >= 0; i -= 1) {
      const s = steps[i];
      if (s && s.kind === "tool" && s.pending) return s;
    }
    return null;
  }

  /* 实时秒表：服务端只有 tool_result 帧带 elapsed_ms，"正在跑的这一步"没人报进度，
   * 只能客户端自己数（与原生 TraceLiveBar 的 elapsedRealtime + 每 100ms 一格同一判据）。
   * 全页一条 interval：同时最多一条消息在流，扫 .trace-live 那一条就够；节点被
   * renderMessages 整棵换掉也不漏——querySelectorAll 只看得见还挂在树上的那些。
   * 起停在 runStream 里配对，finally 必停：泄漏一条 100ms 的定时器比多写两行脏得多。 */
  let traceTicker = 0;
  function traceTickOnce() {
    const host = $("messages");
    if (!host || !host.querySelectorAll) return;
    host.querySelectorAll(".msg-trace.trace-live .trace-status-time").forEach((el) => {
      const since = Number(el.dataset.since) || 0;
      if (since) el.textContent = fmtTraceSecs(Date.now() - since);
    });
  }
  function traceTickStart() { if (!traceTicker) traceTicker = setInterval(traceTickOnce, 100); }
  function traceTickStop() { if (traceTicker) { clearInterval(traceTicker); traceTicker = 0; } }

  /** 把 trace 画进这一条消息的面板。
   *  full 为真整块重画（落定那一拍与历史回放），否则增量：只补新步、只重画脏步。
   *  live（= holder._traceLive）决定呼吸态与默认开合。 */
  function paintTrace(node, holder, opts) {
    const o = opts || {};
    const panel = node && node.querySelector ? node.querySelector(".msg-trace") : null;
    if (!panel) return;
    const list = panel.querySelector(".trace-steps");
    if (!list) return;
    const trace = Array.isArray(holder.trace) ? holder.trace : [];
    const live = !!holder._traceLive;
    const nodes = panel._traceNodes || (panel._traceNodes = []);
    const dirty = holder._traceDirty;

    if (o.full) { nodes.length = 0; list.textContent = ""; }
    // 步数只会涨（done 那一拍换成服务端紧凑版时走 full 重画）；涨了之外的一致性由 full 兜
    while (nodes.length > trace.length) { nodes.pop().remove(); }
    for (let i = 0; i < trace.length; i += 1) {
      const redo = i >= nodes.length || o.full || (dirty && dirty.has(i));
      if (!redo) continue;
      const el = traceStepNode(trace[i]);
      if (i < nodes.length) list.replaceChild(el, nodes[i]);
      else list.appendChild(el);
      nodes[i] = el;
    }
    if (dirty) dirty.clear();

    // 标题文案要随开合换动词（查看/收起），所以把这一拍的步交给面板存一份：
    // 人点标题那一趟只走 setTraceOpen，拿不到 holder，不存就得再抄一份状态出去。
    panel._traceLast = trace;
    const openNow = panel.classList.contains("open");
    const summary = panel.querySelector(".trace-summary");
    if (summary) summary.textContent = traceSummaryText(trace, openNow);

    // v0.30 与原生对齐的两条"看得见现在"：
    // ① trace 还空着但在流——面板不能整块藏起来，否则手机上看到的就是条空气泡
    //    （原生那边是 TraceThinkingNow）。trace-empty 那一档由 CSS 把标题行摘掉，
    //    面板里只留「正在思考 ···」一行。
    // ② 已经在跑的那一步——底部那条实时状态条一直在，收起着也看得见在干什么、跑了多久。
    const empty = !trace.length;
    panel.classList.toggle("trace-empty", empty);
    panel.classList.toggle("hidden", empty && !live);
    panel.classList.toggle("trace-live", live && !empty);
    const now = panel.querySelector(".trace-now");
    if (now) now.classList.toggle("hidden", !(live && empty));
    const bar = panel.querySelector(".trace-status");
    if (bar) {
      if (live && !empty) {
        const running = traceRunningStep(trace);
        // 计时起点挂在"是哪一步"上：换步归零，同一步反复重画不重置。id 可能为空串，
        // 空串是 falsy，所以要一路兜到 label/name，最后才落到 "live" 这个兜底键。
        const key = running ? String(running.id || running.label || running.name || "step") : "live";
        if (panel._liveKey !== key) { panel._liveKey = key; panel._liveSince = Date.now(); }
        const lab = bar.querySelector(".trace-status-label");
        if (lab) {
          lab.textContent = running ? String(running.label || running.name || "处理中")
            : (holder.content ? "正在生成" : "正在思考");
        }
        const secs = bar.querySelector(".trace-status-time");
        if (secs) {
          secs.dataset.since = String(panel._liveSince);
          secs.textContent = fmtTraceSecs(Date.now() - panel._liveSince);
        }
        bar.classList.remove("hidden");
      } else {
        bar.classList.add("hidden");
      }
    }
    if (!panel.dataset.manual) setTraceOpen(panel, o.open === undefined ? live : o.open);
  }

  /** 把一帧过程帧并进 holder.trace：返回是否改动过 trace。认不出的帧一律不炸。 */
  function accumulateTrace(holder, evt) {
    if (!holder || !evt || typeof evt.type !== "string") return false;
    const trace = holder.trace || (holder.trace = []);
    const mark = (i) => {
      (holder._traceDirty || (holder._traceDirty = new Set())).add(i);
    };
    if (evt.type === "thinking") {
      const text = String(evt.text || "");
      if (!text) return false;
      const last = trace[trace.length - 1];
      if (last && last.kind === "thinking") {
        // 同一轮思考是一段一段 flush 过来的（服务端 120 字/0.4 秒一帧）：并进最后一步，
        // 不然一次深回答能把面板刷成几十行"我在想"。
        last.text = String(last.text || "") + text;
        mark(trace.length - 1);
      } else {
        trace.push({ kind: "thinking", text });
        mark(trace.length - 1);
      }
      return true;
    }
    if (evt.type === "tool_call") {
      trace.push({ kind: "tool", id: String(evt.id || ""), name: String(evt.name || ""),
                   label: String(evt.label || evt.name || "工具调用"), pending: true });
      mark(trace.length - 1);
      return true;
    }
    if (evt.type === "tool_result") {
      const id = String(evt.id || "");
      let at = -1;
      for (let i = trace.length - 1; i >= 0; i -= 1) {
        const s = trace[i];
        if (s.kind !== "tool" || !s.pending) continue;
        if (s.id === id || !id) { at = i; break; }
      }
      if (at < 0) {
        trace.push({ kind: "tool", id, name: String(evt.name || "") });
        at = trace.length - 1;
      }
      // 换整条而不是逐字段改：面板重画这一步，落盘的步形状与服务端 step_tool 保持一致
      trace[at] = {
        kind: "tool", id,
        name: String(evt.name || trace[at].name || ""),
        label: trace[at].label || String(evt.name || "工具调用"),
        ok: !!evt.ok, summary: String(evt.summary || ""),
        elapsed_ms: Number(evt.elapsed_ms) || 0, truncated: !!evt.truncated,
      };
      mark(at);
      return true;
    }
    if (evt.type === "search") {
      const step = { kind: "search", id: String(evt.id || ""), query: String(evt.query || ""),
                     results: Array.isArray(evt.results) ? evt.results : [] };
      // 与服务端 step_search 同一先例：没有 source 就不出现这个键——回写会话时
      // 双端存回的步形状不许一端多一个空键。
      const src = String(evt.source || "");
      if (src) step.source = src;
      trace.push(step);
      mark(trace.length - 1);
      return true;
    }
    return false;   // start/content/done/error/cancelled 与看不懂的帧都不进面板
  }

  /** 流已经不会再有 tool_result 了：把还挂着"进行中"的那几步落成一句话，别让它永远闪。 */
  function closePendingTrace(holder) {
    const trace = Array.isArray(holder.trace) ? holder.trace : [];
    let changed = false;
    trace.forEach((s, i) => {
      if (!s || s.kind !== "tool" || !s.pending) return;
      s.pending = false; s.ok = false;
      s.summary = s.summary || "没等到这一步的结果";
      (holder._traceDirty || (holder._traceDirty = new Set())).add(i);
      changed = true;
    });
    return changed;
  }

  return Object.freeze({
    accumulateTrace, closePendingTrace, paintTrace, setTraceOpen, traceTickStart, traceTickStop,
  });
}

// 与 app.js 的工厂装配契约同时升级；防止旧缓存把不同接口的脚本混用。
createChatTrace.pageModuleVersion = 1;
