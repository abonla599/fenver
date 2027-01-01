/* 后端接口封装。一律使用相对路径：页面与 API 同源，
 * 手机通过任何地址（局域网 IP、隧道域名）访问都无需改前端配置。
 */
"use strict";

/* 断网提醒（与安卓 NetMinder.kt 同判据同文案，2026-09-28 真机反馈第 3 轮）：
 * fetch 抛 TypeError = 请求根本没出设备（没互联网 / 连不上服务端 / DNS 挂了）；
 * 4xx/5xx 是服务端正常回话，业务错误走状态条，不算断网、不弹这个。
 * 顶部居中小卡片悬浮，不占布局不挡操作；「今日不再显示」按本地日期存
 * localStorage，隔天自动恢复提醒。任何一次成功通信把卡片收起来。 */
const NetMinder = {
  _el: null,
  _today() {
    const d = new Date(), p = (n) => String(n).padStart(2, "0");
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
  },
  _muted() {
    try { return localStorage.getItem("netminder_mute") === this._today(); } catch (_) { return false; }
  },
  _ensure() {
    if (this._el && document.body.contains(this._el)) return this._el;
    const el = document.createElement("div");
    el.id = "netMinder";
    el.innerHTML = '<span class="nm-text">⚠ 连不上网络了，消息暂时发不出去</span>'
      + '<button type="button" class="nm-btn nm-ok">知道了</button>'
      + '<button type="button" class="nm-btn nm-mute">今日不再显示</button>';
    el.querySelector(".nm-ok").addEventListener("click", () => this.hide());
    el.querySelector(".nm-mute").addEventListener("click", () => {
      try { localStorage.setItem("netminder_mute", this._today()); } catch (_) {}
      this.hide();
    });
    document.body.appendChild(el);
    this._el = el;
    return el;
  },
  note(e) { if (e instanceof TypeError && !this._muted()) this._ensure().classList.remove("hidden"); },
  ok() { this.hide(); },
  hide() { if (this._el) this._el.classList.add("hidden"); },
};

const API = (() => {
  // Keep display metadata outside raw rows used for strict history checks and PUTs.
  const historyDisplays = new WeakMap();
  function indexHistoryDisplays(path, data) {
    const cards = data.readonly_displays;
    if (cards && typeof cards === "object" && !Array.isArray(cards) && Array.isArray(data.messages)
        && path === "/v1/sessions/" + encodeURIComponent(data.session_id)) {
      for (const row of data.messages) {
        const card = cards[row?.message_ref];
        if (row?.role === "assistant" && row.message_id && row.message_id === card?.message_id)
          historyDisplays.set(row, card.readonly_display);
      }
    }
  }
  const taskPageSize = 20;
  /* 方案 C：页面不再持有任何凭据明文。
   * 会话身份来自服务端签发的 httpOnly Cookie（authz.SESSION_COOKIE），浏览器对
   * 同源请求自动附带——下面每个 fetch 都显式写 credentials:"same-origin"，是把
   * 意图钉死，不让哪个引擎的默认值替我们做主。authHeaders() 保留成空对象是历史
   * 形状的墓碑：谁再往这里塞 Authorization，就是在重新把令牌喂回 JS 可读的内存。
   *
   * 仅剩两处显式带凭据的请求头，都是"凭据在调用处参数里"的一次性语义：
   * adopt(token)——把刚拿到手的明文收编成 Cookie；logout(token)——替清单里的
   * 另一个人撤销他那一枚。除此之外任何请求都不该有 Authorization。
   *
   * CSRF：不安全方法（POST/PUT/PATCH/DELETE）一律带 X-CSRF:1。后端只在
   * "没有请求头凭据而凭据出自 Cookie"时才检查它（见 authz.py），带上了对
   * 头认证客户端无害。
   */
  const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
  function authHeaders() { return {}; }
  function csrfHeaders(method) {
    return UNSAFE_METHODS.has(String(method || "").toUpperCase()) ? { "X-CSRF": "1" } : {};
  }

  /* ---------------- v0.34.0 续期阶梯（判据 1、9；PRD 第四节 Web 那一行） ----------------
   *
   * 页面依旧不持有任何凭据：会话在 httpOnly Cookie 里，所以续期就是**用 Cookie 打**
   * /v1/auth/renew。响应体里的新令牌只活在这一次调用的局部作用域，当场交给 adopt 收编
   * 成新 Cookie——adopt 仍然是全服务端唯一 Set-Cookie 的地方，会话固定那道缝不开。
   *
   * 触发口径是**服务端告诉我们的**：每个 2xx 已鉴权响应带 X-Token-Expires-In，值是
   * min(滑动剩余, 绝对剩余)。客户端自己不猜时间——本机时钟偏一点就能把"还剩 8 天"
   * 算成"还剩 6 天"，那是一条只有服务端知道答案的问题。
   *
   * renewSession 把全部依赖收在 deps 里、兜底值写字面量，是为了这份控制流能被单独取出
   * 来用 node 真跑（test_v0340_web_renew_ladder）："剩余还多就不许动手"与"有流在跑就
   * 绝不动手"读源码读不出对错，只有拿运行时说话（沿用 runResilientStream 的规矩）。
   */
  const TOKEN_EXPIRES_HEADER = "X-Token-Expires-In";
  const RENEW_TRIGGER_SECONDS = 7 * 24 * 3600;    // 与后端 RENEW_ALLOWED_BELOW_SECONDS 同一个数
  const RENEW_COOLDOWN_SECONDS = 6 * 3600;        // 失败不追着敲：限速器不吃自杀式重试

  const SESSION = { remaining: null, streams: 0, renewing: false, lastRenewAt: 0, lastReauthAt: 0 };

  async function renewSession(deps) {
    // 兜底值写字面量而不是引用上面那两个模块作用域的常量：这份函数要能被单独取出来
    // 用 node 真跑（沿用 runResilientStream 的同一条规矩），引用体外名字会炸 ReferenceError。
    // 数字的唯一出处仍是 RENEW_TRIGGER_SECONDS / RENEW_COOLDOWN_SECONDS 那两行。
    const threshold = deps.threshold === undefined ? 7 * 24 * 3600 : deps.threshold;
    const cooldown = deps.cooldown === undefined ? 6 * 3600 : deps.cooldown;
    const now = deps.now || (() => Date.now() / 1000);
    // 没有头条 = 这次响应没告诉我们还剩多久（未鉴权、bootstrap、或老版本服务端）。
    // 不猜：续期这件事的判据在服务端，这里缺输入就什么都不做。
    if (deps.remaining === null || deps.remaining === undefined) return "no-header";
    if (deps.remaining > threshold) return "not-due";        // 判据 1：还早，别把续期当心跳
    if (deps.streamBusy) return "deferred";                   // 判据 9：在途 SSE 一个字都不碰
    if (deps.renewing) return "already-running";
    const moment = now();
    if (moment - deps.lastRenewAt < cooldown) return "cooling-down";
    deps.setRenewing(true);
    deps.setLastRenewAt(moment);
    try {
      const data = await deps.renew();
      if (!data || !data.token) return "failed";     // 没拿到新明文就不动现有 Cookie
      await deps.adopt(data.token);
      return "renewed";
    } catch (e) {
      // 判据原文：renew 失败**什么都不做**。老令牌还能用到绝对上限，界面照常可用；
      // 真到上限那一次 401 由 needsAuth 落登录页——那是最后一层，不是这一层的事。
      return "failed";
    } finally {
      deps.setRenewing(false);
    }
  }

  function noteSessionExpiry(res) {
    // 只从 2xx 取头：401/403/429 的头条（如果有）说的不是"你这个会话还剩多久"。
    try {
      if (!res || !res.ok || !res.headers) return;
      const raw = typeof res.headers.get === "function"
        ? res.headers.get(TOKEN_EXPIRES_HEADER) : null;
      if (raw === null) return;
      const n = Number(raw);
      if (Number.isFinite(n) && n >= 0) SESSION.remaining = n;
    } catch (_) { /* 读头这件事永远不许把业务打停 */ }
  }

  /* 真正的续期动作：fire-and-forget。调用点不 await 它——一次后台续期不该让
     用户等，更不该因为它炸了就把这轮的正文弄丢。 */
  function sessionTick() {
    return renewSession({
      remaining: SESSION.remaining,
      streamBusy: SESSION.streams > 0,
      renewing: SESSION.renewing,
      lastRenewAt: SESSION.lastRenewAt,
      threshold: RENEW_TRIGGER_SECONDS,
      cooldown: RENEW_COOLDOWN_SECONDS,
      renew: async () => {
        const res = await fetch("/v1/auth/renew", {
          method: "POST",
          credentials: "same-origin",
          headers: csrfHeaders("POST"),
        });
        if (!res.ok) throw await parseError(res);
        noteSessionExpiry(res);          // 续完立刻用服务端给的头条重新校准
        return res.json();
      },
      adopt,
      setRenewing: (v) => { SESSION.renewing = v; },
      setLastRenewAt: (t) => { SESSION.lastRenewAt = t; },
    }).catch(() => "failed");
  }

  /* ---------------- v0.35.0 #143②：续命凭据收编进 httpOnly Cookie ----------------
   *
   * v0.34 把 device_secret 按 userId 存在 localStorage（浏览器没有 Keystore，
   * 那一格是 JS 可读的明文）。本版把 Web 端这一格整个搬进 httpOnly + Secure +
   * SameSite=Strict Cookie：服务端在注册、登录、reauth 三处种，每次 reauth 轮换，
   * 退出/改密/找回清。JS 从此读不到这把 400 天寿命的凭据，XSS 偷不走它。
   *
   * 原生没有 Cookie 通道（Prefs.kt / SecretStore.kt），服务端仍收 JSON body 里的
   * device_secret 作为回落；Web 这一侧不再走那条路，也不再往 body 里放它。
   *
   * 升级清理：老版本留在本机的 fenver.deviceSecret.* 是 JS 可读的明文凭据，
   * 页面加载时扫一遍全删。这是 api.js 唯一还会碰这一格的地方，除此之外不读不写。
   *
   * S1 追加第二族：v0.32 L-1 之前的「本机直连搜索源」把源站 key 明文写在 sdkey.*
   * 那一族键里（static/index.html 搜索源那段的注释就是这一族的出处）。设置页早已
   * 不写它，但**没有任何代码清理过这一族**——老浏览器里那格明文会一直躺着，一条 XSS
   * 或一台与人共用的电脑都读得走。所以它并进同一份名单、同一个函数、同一次扫描，
   * 不另起第二个清理函数：两族共用下面那条"清理失败不许打断页面"的纪律。
   */
  const LEGACY_DEVICE_SECRET_PREFIXES = ["fenver.deviceSecret.", "sdkey."];

  function purgeLegacyDeviceSecrets() {
    // 隐私模式 / 配额 / 禁用存储会让访问 localStorage 抛异常：清理失败不许把
    // 页面打停（与 NetMinder 的静音格同一条纪律）。
    let store = null;
    try { store = window.localStorage || null; } catch (_) { return 0; }
    if (!store || typeof store.length !== "number" || typeof store.key !== "function") return 0;
    const doomed = [];
    try {
      for (let i = 0; i < store.length; i += 1) {
        const key = store.key(i);
        if (key && LEGACY_DEVICE_SECRET_PREFIXES.some((p) => key.indexOf(p) === 0)) {
          doomed.push(key);
        }
      }
      for (const key of doomed) store.removeItem(key);
    } catch (_) { return 0; }
    return doomed.length;
  }

  purgeLegacyDeviceSecrets();

  /* 阶梯第三层：会话过了绝对上限之后的那一次 401，用 **Cookie 里的续命凭据**
   * 换一段全新会话。凭据来源只有服务端知道——JS 读不到，也就不必读，更不必猜
   * 本机有没有这一格；没有 Cookie 时服务端回 401，冷却窗负责别再追着敲。
   * 判据顺序保留 v0.34 的形状：冷却窗 → 是不是已经在敲（两条腿共用一把闸）。
   * 依赖全从 deps 进来、兜底写字面量：这份控制流要被单独取出来用 node 真跑。 */
  async function reauthSession(deps) {
    const cooldown = deps.cooldown === undefined ? 6 * 3600 : deps.cooldown;
    const now = deps.now || (() => Date.now() / 1000);
    const moment = now();
    if (moment - (deps.lastReauthAt || 0) < cooldown) return "cooling-down";
    if (deps.busy) return "already-running";       // 与 renew 共用一把闸：同一时刻只敲一次
    deps.setBusy(true);
    deps.setLastReauthAt(moment);
    try {
      const out = await deps.reauth();
      // 410 = 服务端判这把死了（400 天没用 / 已被轮换掉）；响应同时会清 Cookie。
      if (out && out.status === 410) return "gone";
      // 连不上服务端（fetch 抛错）≠ 凭据失效：这一次什么都不动，冷却过后再试。
      if (!out || out.status < 200 || out.status > 299) return "failed";
      const token = (out.data && out.data.token) || "";
      if (!token) return "failed";                 // 没拿到新明文就不动现有 Cookie
      await deps.adopt(token);                     // 新会话仍走唯一那道签发门
      return "reauthed";
    } catch (e) {
      return "unreachable";
    } finally {
      deps.setBusy(false);
    }
  }

  /* 真正的自愈动作：给 request() 用，返回 true 才允许把原来那一枪重打一次。
   * 走的是裸 fetch，不经 request()——不然 401 会顺着 request() 再敲一次自己，
   * 那就是这条端点限速账要抓的形状。 */
  function reauthOnce() {
    return reauthSession({
      busy: SESSION.renewing,
      lastReauthAt: SESSION.lastReauthAt,
      cooldown: RENEW_COOLDOWN_SECONDS,
      reauth: async () => {
        // 空 body：凭据只在 httpOnly Cookie 里。原生/老 web 的 JSON body 回落由
        // 服务端保留，但这一侧不再把任何明文放进请求体。
        const res = await fetch("/v1/auth/reauth", {
          method: "POST",
          credentials: "same-origin",
          headers: csrfHeaders("POST"),
        });
        const data = res.ok ? await res.json() : null;
        if (res.ok) noteSessionExpiry(res);
        return { status: res.status, data };
      },
      adopt,
      setBusy: (v) => { SESSION.renewing = v; },
      setLastReauthAt: (t) => { SESSION.lastReauthAt = t; },
    }).catch(() => "unreachable");
  }

  /* 记忆检索的条数上限，与后端 SearchMemoryRequest.top_k 的 le=20 同源
   * （test_web_pwa 会把这两个数字对一次）。越过上限不是"少给几条"，而是整个
   * 请求 422：搜索框看上去就是坏的。所以在这里夹回来，宁可少给也要有结果。
   */
  const MEMORY_TOP_K_MAX = 20;
  function clampTopK(want) {
    const n = Number(want) || 10;
    return Math.min(MEMORY_TOP_K_MAX, Math.max(1, n));
  }

  async function parseError(res) {
    let detail = res.statusText || ("HTTP " + res.status);
    try { detail = (await res.json()).detail || detail; } catch (_) {}
    const err = new Error(detail);
    err.status = res.status;
    return err;
  }

  /* 撤销**指定那一枚**令牌（不是当前这枚）。从本机清单里移除一个人时可以不
     带参数——只靠 Cookie 退当前会话。先把他切成当前身份再退出，等于为了删除
     而把他的会话加载到共用设备的屏幕上，所以历史上的显式 token 形参保留。 */
  async function logout(token) {
    const res = await fetch("/v1/auth/logout", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        ...(token ? { Authorization: "Bearer " + token } : {}),
        ...csrfHeaders("POST"),
      },
    });
    if (!res.ok) throw await parseError(res);
    /* 退出在服务端会连带清掉这个人全部续命凭据，响应同时刮掉浏览器里那枚
       device_secret Cookie（auth_router.logout 的 _clear_device_secret）；
       JS 这边没有第二份本机副本要清。 */
    return res.json();
  }

  /* 把一枚刚拿到手的令牌明文收编成 httpOnly 会话 Cookie（全页面唯一发
     Authorization 头的常规路径）。成功后明文就该被丢掉——app.js 里它只作为
     局部变量活过这一次调用。 */
  async function adopt(token) {
    const res = await fetch("/v1/auth/adopt", {
      method: "POST",
      credentials: "same-origin",
      headers: { Authorization: "Bearer " + token, ...csrfHeaders("POST") },
    });
    if (!res.ok) throw await parseError(res);
    return res.json();
  }

  /* 401 有两种含义，自愈只服务其中一种：
   * "会话过期"（业务请求）→ 拿续命凭据换一段新会话再重打；
   * "口令/答案不对"（下面这四条）→ 这就是正常的失败文案，绝不能顺手再签一发新会话。
   * 不排掉它们会同时踩两个坑：猜错一次密码 = 白得一个可用会话 + 失败账被记两格
   * （重打那一枪又戳一次），而限速预算本来就只有几次。原生 Api.kt 里的
   * SELF_HEAL_EXEMPT 是同一份名单，test_v0340_web_device_vault 逐字比两边。 */
  const HEAL_EXEMPT_PATHS = new Set(["/v1/auth/login", "/v1/auth/register",
    "/v1/auth/reset", "/v1/auth/change-password"]);

  /* H-1 二次验证：页内 password input。移动浏览器对 window.prompt 的输入框
     有长度上限（MIUI 实测 15 字），32 位 ACCESS_TOKEN 会被无声截断。 */
  function askAdminReauth() {
    return new Promise((resolve) => {
      const modal = document.getElementById("reauthModal");
      const input = document.getElementById("reauthPw");
      const go = document.getElementById("reauthGo");
      const cancel = document.getElementById("reauthCancel");
      const hint = document.getElementById("reauthHint");
      if (!modal || !input || !go || !cancel) { resolve(null); return; }
      const done = (value) => {
        modal.classList.add("hidden");
        go.onclick = null;
        cancel.onclick = null;
        input.onkeydown = null;
        resolve(value);
      };
      input.value = "";
      if (hint) hint.textContent = "";
      modal.classList.remove("hidden");
      setTimeout(() => input.focus(), 0);
      go.onclick = () => done(input.value.trim());
      cancel.onclick = () => done(null);
      input.onkeydown = (e) => {
        if (e.key === "Enter") { e.preventDefault(); done(input.value.trim()); }
        if (e.key === "Escape") { e.preventDefault(); done(null); }
      };
    });
  }

  async function request(path, { method = "GET", body, signal, expectedOwner } = {}, healed = false,
                         reauthTried = false) {
    // A displayed task is bound to the account which saw the request. Do not replay a
    // mutation under a newly adopted Cookie, or forward its answer/approval across redirects.
    const taskWrite = method === "POST" && (path === "/v1/tasks"
      || path === "/v1/agent/orchestrate" || /^\/v1\/tasks\/[^/]+\/(resume|cancel|followups)$/.test(path));
    const historyWrite = method === "PUT" && /^\/v1\/sessions\/[^/]+\/messages$/.test(path);
    const historyRead = method === "GET" && /^\/v1\/sessions\/[^/]+$/.test(path);
    const scopedWrite = taskWrite || historyWrite || (method === "PUT" && path === "/v1/schedule")
      || (method === "POST" && (path === "/v1/me/providers/default" || path === "/v1/feedback/scoped"))
      || (method === "PUT" && /^\/v1\/sessions\/[^/]+\/messages\/[^/]+\/reaction$/.test(path));
    // A device status read and revoke must never be retried under a newly adopted Cookie.
    const deviceContext = path === "/v1/device/context" && (method === "GET" || method === "DELETE");
    // The Cookie may have changed in another tab. A new Web request must carry
    // the authenticated owner's captured scope; never omit it on a retry.
    const composerRequest = expectedOwner !== undefined && (
      (method === "POST" && (path.startsWith("/v1/sessions?model=") || path === "/v1/chat/summarize" || path === "/v1/chat/suggestions")) ||
      historyRead || (method === "GET" && path === "/v1/sessions"));
    const followupScope = expectedOwner !== undefined && (
      (method === "GET" && /^\/v1\/tasks\/[^/]+$/.test(path))
      || (method === "POST" && /^\/v1\/tasks\/[^/]+\/followups$/.test(path)));
    const automationChat = (method === "GET" &&
      (path.startsWith("/v1/automations/proposals?session_id=") ||
       path.startsWith("/v1/automations?session_id=") ||
       /^\/v1\/automations\/[0-9a-f-]{36}$/.test(path))) ||
      (method === "POST" && /^\/v1\/automations\/proposals\/[0-9a-f-]{36}\/confirm$/.test(path));
    const memoryScope = (method === "GET" && path.startsWith("/v1/memory/list?limit=")) ||
      (method === "POST" && (path === "/v1/memory/search" || path === "/v1/memory/add")) ||
      (method === "DELETE" && path === "/v1/memory/delete");
    const personalUsage = method === "GET" && (path === "/v1/me/usage" || path.startsWith("/v1/me/usage?day="));
    const exportScope = method === "POST" && /^\/v1\/sessions\/[^/]+\/export-ticket$/.test(path);
    const sessionSearch = method === "POST" && path === "/v1/session-search";
    const sessionArchive = (method === "GET" || method === "PUT") && path === "/v1/session-archive";
    const ownerBound = deviceContext || composerRequest || followupScope || automationChat || memoryScope || personalUsage || exportScope || sessionSearch || sessionArchive;
    if ((deviceContext && (typeof expectedOwner !== "string" || !expectedOwner
        || expectedOwner !== expectedOwner.trim())) ||
        ((composerRequest || followupScope || automationChat || memoryScope || personalUsage || exportScope || sessionSearch || sessionArchive) && (typeof expectedOwner !== "string" || !/^[!-~]{1,256}$/.test(expectedOwner)))) {
      throw Object.assign(new Error("无法确认当前账号身份"), { status: 409 });
    }
    let res;
    try {
      res = await fetch(path, {
        method,
        signal,
        ...(scopedWrite || ownerBound || historyRead ? { redirect: "error" } : {}),
        ...(ownerBound || historyRead ? { cache: "no-store" } : {}),
        credentials: "same-origin",
        headers: {
          ...(body ? { "Content-Type": "application/json" } : {}),
          ...authHeaders(),
          ...csrfHeaders(method),
          ...(historyRead ? { "X-Fenver-Readonly-Display": "calculator-v1" } : {}),
          ...(ownerBound ? { "X-Fenver-Expected-Owner": expectedOwner } : {}),
        },
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) { NetMinder.note(e); throw e; }
    if (res.status === 428 && !scopedWrite && !ownerBound) {
      if (reauthTried) throw await parseError(res);
      const pw = await askAdminReauth();
      if (!pw) throw new Error("已取消二次验证");
      const rr = await fetch("/v1/auth/admin-reauth", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", ...csrfHeaders("POST") },
        body: JSON.stringify({ password: pw }),
      });
      if (!rr.ok) {
        let detail = "HTTP " + rr.status;
        try {
          const data = await rr.json();
          if (data && data.detail) detail = data.detail;
        } catch (e) { /* 空响应体 */ }
        throw new Error("二次验证失败：" + detail);
      }
      return request(path, { method, body, signal }, healed, true);
    }
    if (res.status === 401 && !scopedWrite && !ownerBound && !healed && !HEAL_EXEMPT_PATHS.has(path)) {
      /* 绝对上限到点的那一次 401：先试阶梯第三层，成了就把原来这一枪原样重打一次。
       * `healed` 是递归闸门——重打那一枪再 401 就照老路抛给 needsAuth 落登录页，
       * 一次失败最多两发请求，绝不在这条缝里循环。 */
      const outcome = await reauthOnce();
      if (outcome === "reauthed") return request(path, { method, body, signal }, true);
    }
    if (!res.ok) throw await parseError(res);
    if (automationChat && method === "GET") {
      if (res.status !== 200 || !String(res.headers?.get("Cache-Control") || "")
          .split(",").some(v => v.trim().toLowerCase() === "no-store")) {
        throw Object.assign(new Error("计划读取结果未核对"), { status: 502 });
      }
      return res.json();
    }
    if (automationChat) {
      if (res.status !== 202) throw Object.assign(new Error("计划确认结果未核对"), { status: 502 });
      return res.json();
    }
    if (memoryScope) {
      // Do not paint a response from a legacy server that ignored the owner guard.
      const cacheControl = res.headers?.get("Cache-Control") || "";
      if (res.status !== 200 || res.headers?.get("X-Fenver-Memory-Scope") !== "owner-bound-v1" ||
          !cacheControl.split(",").some(v => v.trim().toLowerCase() === "no-store")) {
        throw Object.assign(new Error("记忆操作结果未核对，请刷新后重试"), { status: 502 });
      }
      NetMinder.ok();
      return res.json();
    }
    if (sessionArchive) {
      const cc = (res.headers?.get("Cache-Control") || "").split(",").map(v => v.trim().toLowerCase());
      if (res.status !== 200 || !cc.includes("private") || !cc.includes("no-store"))
        throw Object.assign(new Error("归档状态未核对"), { status: 502 });
      const data = await res.json();
      if (method === "PUT") {
        if (data?.session_id !== body?.session_id || typeof data?.archived !== "boolean" ||
            data.archived !== body?.archived)
          throw Object.assign(new Error("归档操作结果未核对"), { status: 502 });
        NetMinder.ok();
        return data;
      }
      const ids = data?.archived_session_ids;
      if (!Array.isArray(ids) || ids.some(id => typeof id !== "string" || !id.trim()) ||
          new Set(ids).size !== ids.length)
        throw Object.assign(new Error("归档状态未核对"), { status: 502 });
      NetMinder.ok();
      return ids;
    }
    if (sessionSearch) {
      const cc = (res.headers?.get("Cache-Control") || "").split(",").map(v => v.trim().toLowerCase());
      if (res.status !== 200 || !cc.includes("private") || !cc.includes("no-store")) {
        throw Object.assign(new Error("会话搜索结果未核对"), { status: 502 });
      }
      const data = await res.json();
      if (typeof data?.complete !== "boolean" || !Array.isArray(data.sessions) || data.sessions.length > 50 ||
          data.sessions.some(row => typeof row?.session_id !== "string" || !row.session_id.trim()) ||
          new Set(data.sessions.map(row => row.session_id)).size !== data.sessions.length) {
        throw Object.assign(new Error("会话搜索结果未核对"), { status: 502 });
      }
      NetMinder.ok();
      return { sessions: data.sessions, complete: data.complete };
    }
    if (exportScope) {
      const cc = (res.headers?.get("Cache-Control") || "").split(",").map(v => v.trim().toLowerCase());
      if (res.status !== 200 || res.headers?.get("X-Fenver-Export-Owner") !== expectedOwner ||
          !cc.includes("no-store") || cc.some(v => !["no-store","private","no-cache","must-revalidate"].includes(v))) {
        throw Object.assign(new Error("导出链接未核对，请重试"), { status: 502 });
      }
      NetMinder.ok();
      return res.json();
    }
    if (personalUsage) {
      const cc = (res.headers?.get("Cache-Control") || "").split(",").map(v => v.trim().toLowerCase());
      if (res.status !== 200 || res.headers?.get("X-Fenver-Usage-Owner") !== expectedOwner ||
          !cc.includes("no-store") || cc.some(v => !["no-store","private","no-cache","must-revalidate"].includes(v))) {
        throw Object.assign(new Error("无法核对本人用量响应"), { status: 502 });
      }
      NetMinder.ok();
      return res.json();
    }
    if (deviceContext) {
      // Without an explicit no-store receipt, the guarded metadata protocol
      // is not established. Do not adopt a stale or intermediary-cached answer.
      const cacheControl = res.headers && res.headers.get("Cache-Control");
      if (res.status !== 200 || !cacheControl || !cacheControl.split(",").some(v => v.trim().toLowerCase() === "no-store")) {
        throw Object.assign(new Error("无法确认设备快照响应"), { status: 502 });
      }
      NetMinder.ok();
      return res.json();
    }
    NetMinder.ok();
    noteSessionExpiry(res);
    sessionTick();                       // 续期在后台发生，不占这一请求的时间
    if (historyWrite) {
      // Only the session router's completed replacement acknowledges this edit.
      const ack = res.status === 200 ? await res.json() : null;
      if (ack?.status !== "updated" || ack.count !== body.messages.length)
        throw Object.assign(new Error("历史写入未确认"), { status: 502 });
      return ack;
    }
    if (historyRead) {
      const data = await res.json();
      const revision = res.headers?.get("X-Fenver-History-Revision");
      // Never trust a revision embedded in the JSON or synthesize a token for older servers.
      const historyRevision = /^[0-9a-f]{64}$/.test(revision || "") ? revision : null;
      const regenerationStream = res.status === 200 && historyRevision &&
        res.headers?.get("X-Fenver-Regeneration-Stream") === "plain-text-v1";
      const answerReplacementStream = res.status === 200 && historyRevision &&
        res.headers?.get("X-Fenver-Answer-Replacement-Stream") === "plain-text-sse-v2";
      const userEditStream = res.status === 200 && historyRevision &&
        res.headers?.get("X-Fenver-User-Edit-Stream") === "plain-text-edit-sse-v1";
      const currentChatStream = res.status === 200 && historyRevision &&
        res.headers?.get("X-Fenver-Current-Chat-Text-Stream") === "current-chat-text-sse-v1";
      const historyRevisionRequired = res.headers?.get("X-Fenver-History-Write-Policy") === "revision-required";
      if (data.readonly_displays) indexHistoryDisplays(path, data);
      return { ...data, historyRevision, historyRevisionRequired, regenerationStream: !!regenerationStream,
        answerReplacementStream: !!answerReplacementStream, userEditStream: !!userEditStream,
        currentChatStream: !!currentChatStream };
    }
    return res.status === 204 ? null : res.json();
  }

  /* 断线不重跑整轮的可续播内核（v0.25 web · T2.4/T2.8）。
   *
   * 老行为：流尾没拿到 done 就抛 retryable=true，上层据此整段 POST 回 /v1/chat 重发
   * 这一轮——用户一关页面/断线就是重复计费 + 重复入库。后端已把协议定稿（每帧带
   * `id: <run_id>:<seq>`、续播走 Last-Event-ID、续不上回 410、被停的流以旧解析器认得的
   * done 收尾），这里把网页这一侧接上去：断线先带游标重开同一条流端点续播剩下的帧；
   * 服务端说续不上（410）或试到次数上限，就交一句"去会话里取回"的实话
   * （err.needHistory=true、retryable=false），绝不回头重发生成。
   *
   * 刻意把 open/sleep/onChunk/onEvent/onStatus/onRun/onUnknown/maxAttempts/resumeStatus
   * 全从 deps 进来，只为了让测试能用 node 真跑这份控制流（见 test_web_pwa 的 _run_stream_js）：
   * "断线到底走了续播还是重发、退避有没有真在退、410 是不是转取历史"读源码读不出对错。
   *
   * v0.29.0 加 onEvent：过程帧（thinking/tool_call/tool_result/search）连同 start/done
   * 这些非内容帧都从这一条缝交出去，**onChunk 仍只吃 content 文本**——老调用点一个字没变。
   */
  const STREAM_RESUME_STATUS = "连接断了，正在接着上次的进度取回…";
  // 重连次数上限。这不是"省钱旋钮"：宽限期长短与花销由服务端的轮次边界钱闸决定，和这里
  // 试几次无关；上限存在的意义只是"别无限期敲一条已经续不上的门"，到点转取历史。
  const STREAM_RESUME_MAX_ATTEMPTS = 5;

  function defaultSleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

  async function runResilientStream(deps) {
    const open = deps.open;
    const onChunk = deps.onChunk;
    const onEvent = deps.onEvent;
    const onStatus = deps.onStatus;
    const onRun = deps.onRun;
    const onUnknown = deps.onUnknown;
    // 全部依赖收在这一处，runResilientStream 因此能被单独取出来用 node 真跑（见测试）：
    // 兜底值都写死在这里，不引用模块作用域的名字，否则单独执行它会在提取体外炸出 ReferenceError。
    const sleep = deps.sleep || ((ms) => new Promise((r) => setTimeout(r, ms)));
    // 兜底值写成字面量而不是引模块作用域的常量：runResilientStream 要能被单独取出来
    // 用 node 跑，引用体外名字会让单独执行时炸出 ReferenceError（那句话的唯一出处仍是上面
    // 的 STREAM_RESUME_STATUS，由调用方 streamChat 传进来，这里不复制第二份）。
    const maxAttempts = deps.maxAttempts === undefined ? 5 : deps.maxAttempts;
    const resumeStatus = deps.resumeStatus;
    const BACKOFF_BASE_MS = 500;

    const decoder = new TextDecoder("utf-8");
    const unknown = [];
    const regeneration = deps.regeneration; // Only the versioned regeneration API opts in.
    const strictCursor = (id) => {
      const m = typeof id === "string" && /^([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}):([1-9][0-9]*)$/.exec(id);
      return m && m[0] === id && Number.isSafeInteger(Number(m[2])) ? { run: m[1], seq: Number(m[2]) } : null;
    };
    const initialCursor = regeneration && strictCursor(regeneration.lastEventId);
    let runId = initialCursor ? initialCursor.run : "";
    let lastEventId = initialCursor ? regeneration.lastEventId : "";       // "<run_id>:<seq>"，续播时放进 Last-Event-ID
    let strictSeq = initialCursor ? initialCursor.seq : 0;
    let strictMessageId = null;
    const answerReplacement = ["plain-text-sse-v2","plain-text-edit-sse-v1","current-chat-text-sse-v1","current-chat-edit-text-sse-v1"].includes(regeneration?.version);
    let replacementText = "", replacementCancelled = false;
    let resumable = true;       // 收到 cannot_resume 置 false：这一轮续不上了
    let attempt = 0;            // 已经续播过几次
    const scopedQuote = deps.scopedQuote === true;
    const scopedSession = !!regeneration || scopedQuote || deps.scopedSession === true;
    const scopeCurrent = () => !scopedSession || (typeof deps.scopeCurrent === "function" && deps.scopeCurrent());
    const quoteCursor = () => !!runId && lastEventId.startsWith(runId + ":")
      && /^\d+$/.test(lastEventId.slice(runId.length + 1));
    const scopeError = () => Object.assign(new Error("会话已切换，这条消息不会重发"), {
      kind: "need-history", needHistory: true, retryable: false,
    });

    const protocolError = () => Object.assign(new Error("无法确认重生成结果，请刷新会话；不要重发。"), {
      kind: "need-history", needHistory: true, retryable: false,
    });
    if (answerReplacement && initialCursor) throw protocolError(); // only live in-call resume
    if (regeneration && regeneration.lastEventId != null && regeneration.lastEventId !== "" && !initialCursor) throw protocolError();
    for (;;) {
      if (!scopeCurrent()) throw scopeError();
      let buf = "";
      let res;
      try {
        res = await open(lastEventId || null);
      } catch (e) {
        // open 抛出 = 这一枪根本没到服务端（断网 / DNS / 连不上）。
        // 从没握手成功 = 还没开这一轮，退避后重开一次同一条流端点是安全的；
        // 已经拿到过 run_id = 服务端正在跑这一轮，只能带游标续播，不能重发生成。
        if (!scopeCurrent()) throw scopeError();
        if (attempt < maxAttempts && (!scopedSession || quoteCursor())) {
          attempt += 1;
          if (runId && onStatus) onStatus(resumeStatus);
          await sleep(BACKOFF_BASE_MS * Math.pow(2, attempt - 1));
          continue;
        }
        const err = new Error("连不上服务端，这一轮没能接上：不用重发原文，结果会写进会话历史，刷新会话取回");
        err.kind = "need-history";
        err.needHistory = true;
        err.retryable = false;
        throw err;
      }

      if (!scopeCurrent()) throw scopeError();
      if (!res.ok || !res.body) {
        // 410 是明确的"续不上，别重发，去会话里取"；其它非 2xx 是这一轮请求本身的问题。
        // 两种都不回头重发生成；有 run_id 且没到上限的意外状态，当作断线退避后重试。
        const status = res.status;
        if (!regeneration && status !== 410 && runId && resumable && attempt < maxAttempts && (!scopedSession || quoteCursor())) {
          attempt += 1;
          if (onStatus) onStatus(resumeStatus);
          await sleep(BACKOFF_BASE_MS * Math.pow(2, attempt - 1));
          continue;
        }
        const err = new Error(status === 410
          ? "这一轮接不上了：不用重发原文，结果会写进会话历史，刷新会话取回"
          : "这一轮没能开始：服务端没有接受这次请求");
        err.kind = "need-history";
        err.needHistory = true;
        err.retryable = false;
        err.status = status;
        throw err;
      }

      if (regeneration && !/^text\/event-stream(?:\s*;|\s*$)/i.test(res.headers?.get("Content-Type") || ""))
        throw protocolError();
      const reader = res.body.getReader();
      const streamDecoder = regeneration ? new TextDecoder("utf-8") : decoder;
      let terminal = null;
      try {
        // A cursor is acknowledged only after its frame has been dispatched successfully.
        function dispatchEvent(evt) {
          const type = evt && evt.type;
          // 非内容帧一律先交 onEvent 这一条缝（v0.29.0 的过程帧：thinking/tool_call/
          // tool_result/search，以及 start/done）。两种情况都不能把流弄断：没传回调等于
          // 没有这件事；回调自己炸了（界面在画一个已经摘掉的节点）也只是这一帧没画上，
          // 正文与终帧照走下面的分发。
          if (type !== "content" && onEvent) {
            try { onEvent(evt); } catch (_) { /* 渲染失败不杀流 */ }
          }
          if (regeneration && !scopeCurrent()) throw scopeError();
          if (type === "content") {
            if (onChunk) onChunk(evt.text || "");
          } else if (type === "done") {
            terminal = evt;              // completed / cancelled / cannot_resume 都以 done 收尾
          } else if (type === "cancelled") {
            // 停止或宽限到点：半句已产出，后面紧跟一条 done 收尾，这里不单独终结。
          } else if (type === "cannot_resume") {
            resumable = false;
          } else if (type === "error") {
            const err = new Error(evt.message || "模型返回错误");
            err.kind = regeneration ? "need-history" : "error";
            if (regeneration) err.needHistory = true;
            err.retryable = false;       // 原因已给出：不该再重发整轮去二次付费
            throw err;
          } else if (type === "start") {
            // 带 message_id/model/run_id；run_id 已在上面捕获。
          } else if (type === "thinking" || type === "tool_call"
                     || type === "tool_result" || type === "search"
                     || type === "approval_request") {
            // v0.29.0 的过程帧与 v0.31 审批帧：上面那条 onEvent 缝已经把整帧交出去了，
            // 这里只是别让它们掉进下面的 else——unknown 那一笔的语义是「契约之外冒出
            // 的东西」，把已知帧记进去等于给上报加噪声。
          } else {
            // 认不出的帧：不静默丢——记下来上报，同时不打断正常收尾。
            unknown.push(evt);
            if (onUnknown) onUnknown(evt);
          }
        }

      readLoop:
      for (;;) {
        let read;
        try { read = await reader.read(); }
        catch (e) {
          if (!regeneration) throw e;
          if (!scopeCurrent()) throw scopeError();
          break; // Only a validated cursor can reopen the same operation.
        }
        const { value, done } = read;
        if (!scopeCurrent()) { await reader.cancel().catch(() => {}); throw scopeError(); }
        if (done) break;
        buf += streamDecoder.decode(value, { stream: true });
        let idx;
        while ((idx = buf.indexOf("\n\n")) >= 0) {
          const frame = buf.slice(0, idx);
          buf = buf.slice(idx + 2);
          const lines = frame.split("\n");
          const idLine = lines.find((l) => l.startsWith("id:"));
          const dataLine = lines.find((l) => l.startsWith("data:"));
          if (!regeneration && idLine) lastEventId = idLine.slice(3).trim();
          if (!dataLine) continue;
          if (answerReplacement && (lines.filter(l=>l.startsWith("id:")).length !== 1 ||
                lines.filter(l=>l.startsWith("data:")).length !== 1)) throw protocolError();
          let evt;
          try { evt = JSON.parse(dataLine.slice(5).trim()); }
          catch (_) { if (regeneration) throw protocolError(); continue; }
          if (regeneration) {
            if (!scopeCurrent()) throw scopeError();
            if (!evt || evt.type === "cannot_resume" || (evt.type === "done" && evt.status === "cannot_resume"))
              throw protocolError();
            if (evt.type === "content" && typeof evt.text !== "string") throw protocolError();
            const frameId = idLine && idLine.slice(3).trim();
            const cursor = strictCursor(frameId);
            if (!cursor || cursor.run !== evt.run_id || cursor.seq !== evt.seq ||
                (runId && cursor.run !== runId) || cursor.seq <= strictSeq) throw protocolError();
            if (!runId && (evt.type !== "start" || cursor.seq !== 1)) throw protocolError();
            if (evt.type === "start") {
              if (runId || evt.user_message_ref !== regeneration.userMessageRef ||
                  !strictCursor(evt.message_id + ":1")) throw protocolError();
              strictMessageId = evt.message_id;
            }
            if (evt.type === "done" &&
                (!["completed", "cancelled"].includes(evt.status) || !strictCursor(evt.message_id + ":1") ||
                 (strictMessageId && strictMessageId !== evt.message_id) || typeof evt.full_text !== "string"))
              throw protocolError();
            if (answerReplacement) {
              if (!["start", "content", "cancelled", "done"].includes(evt.type) ||
                  cursor.seq !== strictSeq + 1 || (replacementCancelled && evt.type !== "done"))
                throw protocolError();
              if (evt.type === "content") replacementText += evt.text;
              if (evt.type === "cancelled") {
                if (evt.message_id !== strictMessageId || evt.full_text !== replacementText)
                  throw protocolError();
                replacementCancelled = true;
              }
              if (evt.type === "done" && (evt.full_text !== replacementText ||
                  (evt.status === "completed" && (!replacementText.trim() || replacementCancelled))))
                throw protocolError();
            }
            strictSeq = cursor.seq;
            lastEventId = frameId;
          }
          // run_id 从 id 行或帧里的 run_id 字段拿，拿到一次就交给上层做"停止"的目标。
          if (evt && evt.run_id && !runId) { runId = evt.run_id; if (onRun) onRun(runId); }
          else if (!runId && idLine) {
            runId = idLine.slice(3).trim().split(":")[0];
            if (onRun) onRun(runId);
          }
          if (regeneration && !scopeCurrent()) throw scopeError();
          dispatchEvent(evt);
          if (regeneration) {
            if (!scopeCurrent()) throw scopeError();
            if (regeneration.onCursor) regeneration.onCursor(lastEventId);
          }
          if (terminal) break readLoop;
        }
      }
      } finally {
        if (regeneration) await reader.cancel().catch(() => {});
      }

      if (terminal) {
        if (regeneration && !scopeCurrent()) throw scopeError();
        return { done: terminal, unknown };
      }

      // 连接关闭却没有终帧 = 断线。拿不到 run_id、或服务端已说续不上，就没有可续播的东西：
      // 转取历史，绝不重发生成。否则带游标退避重开续播，试到上限同样转取历史。
      if (!runId || !resumable || (scopedSession && !quoteCursor())) {
        const err = new Error("这一轮接不上了：不用重发原文，结果会写进会话历史，刷新会话取回");
        err.kind = "need-history";
        err.needHistory = true;
        err.retryable = false;
        throw err;
      }
      if (attempt >= maxAttempts) {
        const err = new Error("试了几次都没能接上这一轮：不用重发原文，结果会写进会话历史，刷新会话取回");
        err.kind = "need-history";
        err.needHistory = true;
        err.retryable = false;
        throw err;
      }
      attempt += 1;
      if (onStatus) onStatus(resumeStatus);
      await sleep(BACKOFF_BASE_MS * Math.pow(2, attempt - 1));
      // 回到 for(;;)：下一次 open 带上 lastEventId 续播
    }
  }

  /* 流式对话。POST 无法用 EventSource，故手工读流并按空行分帧（分帧/续播/退避在上面的
   * 内核里）。open 把"重开同一条流"封成一个函数：首次带原文 body 开轮，续播带 Last-Event-ID
   * 头重开——服务端据此只补缓冲帧，不叫模型、不重记账。onStatus/onRun/onUnknown 由界面传入，
   * 分别用于人话状态、记住 run_id（给"停止"打 cancel）、上报看不懂的帧。
   *
   * 第三个形参 onEvent 是 v0.29.0 加的那条缝：只吃非内容帧，onChunk 照旧只管 content
   * 文本，所以 `streamChat(opts, onChunk)` 这一句老写法一个字节都还是对的。写成可选、
   * 且 opts.onEvent 也算同一条缝（与 onStatus/onRun 那一组同风格），界面两种挂法都行。
   */
  async function streamChat(opts, onChunk, onEvent) {
    const scopedQuote = typeof opts.replyTo === "string" && !!opts.replyTo;
    const scopedSession = scopedQuote || (!!opts.sessionId && typeof opts.scopeCurrent === "function") ||
      opts.expectedOwner !== undefined;
    const open = async (lastEventId) => {
      const headers = { "Content-Type": "application/json", ...authHeaders(), ...csrfHeaders("POST") };
      if (opts.expectedOwner !== undefined) {
        if (typeof opts.expectedOwner !== "string" || !/^[!-~]{1,256}$/.test(opts.expectedOwner))
          throw Object.assign(new Error("无法确认当前账号身份"),{status:409});
        headers["X-Fenver-Expected-Owner"] = opts.expectedOwner;
      }
      if (lastEventId) headers["Last-Event-ID"] = lastEventId;   // 续播凭据：<run_id>:<seq>
      const body = {
        model: opts.model, provider: opts.provider, messages: opts.messages,
        attachments: opts.attachments || [],
        session_id: opts.sessionId,
      };
      // Task 13A：思考档位这一格**只在调用方给出一个非空标签时才存在**。
      // 语义差别是服务端定的：整格省略="这一轮不参与"，带一格空值="填了但空着"，
      // 那是两件事。所以这里不写 `opts.thinkingLevel` 直接进对象字面量的形状——
      // 那种写法会把 undefined / null / 空串 / 0 一路发出去，而这一格的键从今天起
      // 在源码里只有一个赋值出处，判据在 test_v0391_web_cockpit_ui.py。
      if (typeof opts.replyTo === "string" && opts.replyTo) body.reply_to = opts.replyTo;
      if (typeof opts.thinkingLevel === "string" && opts.thinkingLevel !== "") {
        body.thinking_level = opts.thinkingLevel;
      }
      let res;
      try {
        res = await fetch("/v1/chat/stream", {
          method: "POST",
          signal: opts.signal,
          ...(scopedSession ? { redirect: "error" } : {}),
          credentials: "same-origin",
          headers,
          body: JSON.stringify(body),
        });
      } catch (e) { NetMinder.note(e); throw e; }
      if (res.ok && res.body) NetMinder.ok();
      noteSessionExpiry(res);
      return res;
    };
    /* 这一轮流在跑的时候，续期一律不动手（判据 9）：renew 一成功，老 digest 就进
       60 秒排水窗，超过 60 秒还在用老令牌的流会被硬拒——而"回答正在一个字一个字
       往外冒"时把令牌换掉，症状就是输出当场断。计数在 finally 里减：正常收尾、
       报错、被停止都算流没了，被推迟的那一次续期在流尾补上。 */
    SESSION.streams += 1;
    let out;
    try {
      out = await runResilientStream({
        open, onChunk, onEvent: onEvent || (opts && opts.onEvent),
        scopedQuote, scopedSession, scopeCurrent: opts.scopeCurrent,
        onStatus: opts.onStatus, onRun: opts.onRun, onUnknown: opts.onUnknown,
        sleep: defaultSleep, maxAttempts: STREAM_RESUME_MAX_ATTEMPTS,
        resumeStatus: STREAM_RESUME_STATUS,
      });
    } finally {
      SESSION.streams -= 1;
      if (SESSION.streams < 0) SESSION.streams = 0;
      sessionTick();                     // 流尾补做被推迟的那一次续期
    }
    return out.done;   // 兼容旧调用点：done 里有 message_id/model/full_text/status
  }

  /* Versioned, opt-in regeneration transport. Do not call ordinary streamChat,
     whose payload includes a user turn. The caller supplies the retained
     operation ID and authoritative history revision; no automatic new ID. */
  function regenerationRequest(opts, replacement = false) {
    const uuid4 = v => typeof v === "string" && v.length === 36 &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(v);
    const scopeError = () => Object.assign(new Error("无法确认重生成的会话，请刷新；不要重发。"), {
      status: 409, kind: "need-history", needHistory: true, retryable: false,
    });
    if (!opts) throw scopeError();
    const { sessionId, expectedOwner, operationId, userMessageRef, baseRevision, scopeCurrent, signal } = opts;
    if (!uuid4(sessionId) || !uuid4(operationId) || !uuid4(userMessageRef) ||
        typeof expectedOwner !== "string" || expectedOwner.trim() !== expectedOwner || !/^[!-~]{1,256}$/.test(expectedOwner) ||
        typeof baseRevision !== "string" || baseRevision.length !== 64 || !/^[0-9a-f]{64}$/.test(baseRevision) ||
        typeof scopeCurrent !== "function" ||
        (replacement && (!uuid4(opts.assistantMessageRef) || opts.assistantMessageRef === userMessageRef))) throw scopeError();
    const current = () => {
      try { return !signal?.aborted && scopeCurrent(expectedOwner, sessionId) === true; }
      catch (_) { return false; }
    };
    if (!current()) throw scopeError();
    const fresh = replacement === "current" || replacement === "current-edit";
    const edit = replacement === "edit" || replacement === "current-edit";
    const content = opts.content;
    const contextPolicy = "current-transcript-no-tools-no-memory";
    if (fresh ? opts.contextPolicy !== contextPolicy : opts.contextPolicy !== undefined) throw scopeError();
    if (edit && (typeof content !== "string" || !content || content !== content.trim() ||
        [...content].length > 32000 || content.includes("[附件]") ||
        /[\uD800-\uDFFF]/u.test(content))) throw scopeError();
    const version = fresh ? (edit ? "current-chat-edit-text-sse-v1" : "current-chat-text-sse-v1")
      : edit ? "plain-text-edit-sse-v1" : replacement ? "plain-text-sse-v2" : "plain-text-v1";
    const path = "/v1/sessions/" + encodeURIComponent(sessionId) + "/regeneration/" + version + "/stream";
    const body = JSON.stringify({ operation_id: operationId, user_message_ref: userMessageRef,
      ...(replacement ? {assistant_message_ref: opts.assistantMessageRef} : {}), base_revision: baseRevision,
      ...(edit ? {content} : {}), ...(fresh ? {context_policy:contextPolicy} : {}) });
    return { current, scopeError, userMessageRef, version, async open(lastEventId, cancel = false) {
      if (!current()) throw scopeError();
      const headers = { "Content-Type": "application/json", ...csrfHeaders("POST"),
        "X-Fenver-Expected-Owner": expectedOwner, Accept: cancel ? "application/json" : "text/event-stream" };
      if (lastEventId) headers["Last-Event-ID"] = lastEventId;
      const res = await fetch(path + (cancel ? "/cancel" : ""), {
        method: "POST", signal, credentials: "same-origin", redirect: "error", cache: "no-store", headers, body,
      });
      if (!current()) {
        if (res.body) await res.body.cancel().catch(() => {});
        throw scopeError();
      }
      return res;
    } };
  }

  async function streamRegeneration(opts, onChunk, onEvent, replacement = false) {
    const binding = regenerationRequest(opts, replacement);
    const { lastEventId, onCursor, onRun, onStatus, onUnknown } = opts;
    SESSION.streams += 1;
    try {
      const out = await runResilientStream({
        open: cursor => binding.open(cursor), onChunk, onEvent: onEvent || opts.onEvent,
        onRun, onStatus, onUnknown, scopeCurrent: binding.current,
        sleep: defaultSleep, maxAttempts: STREAM_RESUME_MAX_ATTEMPTS,
        resumeStatus: STREAM_RESUME_STATUS,
        regeneration: { userMessageRef: binding.userMessageRef, lastEventId, onCursor,
          ...(replacement ? {version: binding.version} : {}) },
      });
      return out.done;
    } catch (e) {
      throw Object.assign(e instanceof Error ? e : Error("重生成结果未知，请刷新；不要重发。"),
        { kind: "need-history", needHistory: true, retryable: false });
    } finally {
      SESSION.streams -= 1;
      // Do not start a fresh auth request on this isolated mutation's behalf.
      // Other explicit application requests retain their existing renewal policy.
    }
  }

  async function cancelRegeneration(opts, replacement = false) {
    const binding = regenerationRequest(opts, replacement);
    const lastEventId = opts.lastEventId; // immutable while the cancellation is in flight
    if (lastEventId != null && lastEventId !== "" && (typeof lastEventId !== "string" ||
        !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}:[1-9][0-9]*$/.test(lastEventId) ||
        lastEventId.trim() !== lastEventId)) throw binding.scopeError();
    try {
      const res = await binding.open(null, true);
      if (!res.ok) throw await parseError(res);
      const out = await res.json();
      if (!binding.current()) throw binding.scopeError();
      if (!out || typeof out.status !== "string" || !out.status ||
          (replacement && !["cancelled","warning"].includes(out.status)) || typeof out.run_id !== "string" ||
          out.run_id.length !== 36 || !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(out.run_id) ||
          (lastEventId && !lastEventId.startsWith(out.run_id + ":")))
        throw Error("无法确认取消结果，请刷新会话");
      return out;
    } catch (e) {
      throw Object.assign(e instanceof Error ? e : Error("取消结果未知，请刷新会话"),
        { kind: "need-history", needHistory: true, retryable: false });
    }
  }

  // No auth healing/redirect or ordinary chat on these owner-bound reads.
  async function answerReplacementRead(opts, eligibility, edit = false, fresh = false) {
    const uuid4 = v => typeof v === "string" &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(v);
    const {sessionId, expectedOwner, baseRevision, signal, scopeCurrent} = opts || {};
    const invalid = () => Object.assign(Error("回答重生成资格未确认，请刷新会话"), {
      kind:"need-history", needHistory:true, retryable:false,
    });
    const current = () => !signal?.aborted && scopeCurrent?.(expectedOwner, sessionId) === true;
    if (!uuid4(sessionId) || typeof expectedOwner !== "string" || !/^[!-~]{1,256}$/.test(expectedOwner) ||
        (eligibility && !/^[0-9a-f]{64}$/.test(baseRevision || "")) || !current()) throw invalid();
    const version = fresh ? (edit ? "current-chat-edit-text-sse-v1" : "current-chat-text-sse-v1")
      : edit ? "plain-text-edit-sse-v1" : "plain-text-sse-v2";
    const path = "/v1/sessions/" + encodeURIComponent(sessionId) + (eligibility
      ? "/regeneration/" + version + "/eligibility?base_revision=" + encodeURIComponent(baseRevision) : "");
    const res = await fetch(path, {method:"GET", signal, credentials:"same-origin", redirect:"error",
      cache:"no-store", headers:{"X-Fenver-Expected-Owner":expectedOwner, Accept:"application/json",
        ...(!eligibility && opts.includeDisplays === true ? {"X-Fenver-Readonly-Display":"calculator-v1"} : {})}});
    if (!current() || res.status !== 200) throw invalid();
    if (eligibility && !(res.headers.get("Cache-Control") || "").split(",")
          .some(v=>v.trim().toLowerCase()==="no-store")) throw invalid();
    const data = await res.json();
    if (!current() || !data || typeof data !== "object" || Array.isArray(data)) throw invalid();
    if (eligibility) {
      const keys = ["version","eligible","base_revision"];
      if (fresh) {
        keys.push("context_policy");
        if (data.context_policy !== "current-transcript-no-tools-no-memory") throw invalid();
      }
      if (data.eligible === true) keys.push("user_message_ref","assistant_message_ref");
      if (Object.keys(data).sort().join(",") !== keys.sort().join(",") ||
          data.version !== version || typeof data.eligible !== "boolean" ||
          data.base_revision !== baseRevision || (data.eligible &&
          (!uuid4(data.user_message_ref) || !uuid4(data.assistant_message_ref) ||
           data.user_message_ref === data.assistant_message_ref))) throw invalid();
      return data;
    }
    const revision = res.headers.get("X-Fenver-History-Revision");
    if (data.session_id !== sessionId || !Array.isArray(data.messages) || !/^[0-9a-f]{64}$/.test(revision || ""))
      throw invalid();
    if (opts.includeDisplays === true && data.readonly_displays) indexHistoryDisplays(path, data);
    return {...data, historyRevision:revision,
      regenerationStream:res.headers.get("X-Fenver-Regeneration-Stream")==="plain-text-v1",
      answerReplacementStream:res.headers.get("X-Fenver-Answer-Replacement-Stream")==="plain-text-sse-v2",
      userEditStream:res.headers.get("X-Fenver-User-Edit-Stream")==="plain-text-edit-sse-v1",
      currentChatStream:res.headers.get("X-Fenver-Current-Chat-Text-Stream")==="current-chat-text-sse-v1"};
  }

  /* 图片预览：改用 Cookie 会话后 <img> 那条老问题换了答案——fetch 带
   * credentials 就能认身份，blob 转本地 URL 的做法保留（它同时挡掉
   * "URL 里露凭据"的另一类泄露）。
   */
  async function fileBlobUrl(uploadId) {
    const res = await fetch(`/v1/uploads/${encodeURIComponent(uploadId)}/file`,
      { headers: authHeaders(), credentials: "same-origin" });
    if (!res.ok) throw await parseError(res);
    return URL.createObjectURL(await res.blob());
  }

  async function upload(file, { expectedOwner, signal } = {}) {
    if (expectedOwner !== undefined && (typeof expectedOwner !== "string" ||
        !expectedOwner.trim() || expectedOwner !== expectedOwner.trim())) throw new Error("附件所属账号未确认");
    const fd = new FormData();
    fd.append("file", file, file.name);
    const res = await fetch("/v1/uploads", {
      method: "POST", body: fd, credentials: "same-origin", redirect: "error", signal,
      headers: { ...authHeaders(), ...csrfHeaders("POST"),
        ...(expectedOwner === undefined ? {} : { "X-Fenver-Expected-Owner": expectedOwner }) },
    });
    if (!res.ok) throw await parseError(res);   // 不设 Content-Type，交给浏览器带 boundary
    return res.json();
  }

  return {
    /* 身份：注册与登录的响应体里仍有一次性的 token（对外契约没动），但它在页面
     * 里的正确用法是当场交给 adopt() 换成 httpOnly Cookie，然后让明文自生自灭。
     * me() 是前端唯一的"我到底是谁"来源——角色不能靠猜，猜错就把 403 按钮留在页面上。
     * 密码只出现在注册/登录/改密这几个请求的 body 里，绝不进任何其它请求头。
     *
     * 这里不再有 recovery 封装：找回的三道题是全站固定常量（app.js 里那份
     * RECOVERY_QUESTIONS，test_web_pwa 会拿后端 auth.RECOVERY_QUESTIONS 逐字比一次），
     * 界面自己渲染，不必问服务器要。服务器上一次"报出问题"的响应，本质上是一份
     * "这个用户名存在吗"的名单，所以那条路由连同这个封装一起删了。
     */
    register: (username, password, security_answers) =>
      request("/v1/auth/register", { method: "POST",
        body: { username, password, security_answers } }),
    login: (username, password) =>
      request("/v1/auth/login", { method: "POST", body: { username, password } }),
    /* 三条答案 + 新密码一次提交：分开验答案就给外人一个"这个答案对不对"的 oracle。
     * new_answers（轮换找回答案）是可选的，界面不提供，于是也不该发一个 undefined 出去。
     * 成功只回 {"status": "password_reset"} 且不发令牌——该人名下所有令牌同时作废。
     */
    resetPassword: (username, answers, new_password) =>
      request("/v1/auth/reset", { method: "POST",
        body: { username, answers, new_password } }),
    /* 首登强制改密（v0.24 T3.3）：管理员建号/重置发出的初始密码没有配套的找回答案，
     * 答案通道救不了这种号——持旧密换新密是它唯一的自救路径，后端只认当前会话。 */
    changePassword: (old_password, new_password) =>
      request("/v1/auth/change-password", { method: "POST",
        body: { old_password, new_password } }),
    me: () => request("/v1/auth/me"),
    logout: (token) => logout(token),
    // 定义在上面的 adopt()：注册/登录拿到明文后的第一步就是把它收编成 Cookie，
    // 漏了这一行，app.js 里那三处 API.adopt 会在手机上炸成"API.adopt is not a
    // function"（2026-09-23 v0.19 首发注册实测）。锁见 test_web_pwa。
    adopt,

    models: () => request("/v1/models"),
    upload,
    fileBlobUrl,

    /* 模型服务配置（管理员面）：改的是**所有人**的上游，后端要求管理员。
     * 普通用户拿 403；他们的自助面在下面 /v1/me/providers 那一组。
     */
    providers: () => request("/v1/providers"),
    addProvider: (rec) => request("/v1/providers", { method: "POST", body: rec }),
    updateProvider: (id, rec) => request("/v1/providers/" + encodeURIComponent(id), { method: "PUT", body: rec }),
    deleteProvider: (id) => request("/v1/providers/" + encodeURIComponent(id), { method: "DELETE" }),
    setDefaultProvider: (id) => request(`/v1/providers/${encodeURIComponent(id)}/default`, { method: "POST" }),
    testProvider: (id) => request(`/v1/providers/${encodeURIComponent(id)}/test`, { method: "POST" }),
    testProviderDraft: (rec) => request("/v1/providers/test", { method: "POST", body: rec }),

    /* 个人模型服务面：所有登录用户可用，作用域由服务端按身份圈定——
     * 这里不传也不需要传任何 user_id；别人的私有条目在这里等于不存在。
     * 「我的默认」持久化在服务端，换设备不再回到站级默认。
     */
    myProviders: () => request("/v1/me/providers"),
    addMyProvider: (rec) => request("/v1/me/providers", { method: "POST", body: rec }),
    updateMyProvider: (id, rec) => request("/v1/me/providers/" + encodeURIComponent(id), { method: "PUT", body: rec }),
    /* 模型卡的能力写口（v0.39.1 Task 9）：改的是「这个模型能吃多少上下文、会不会思考」，
     * 与上面两个 update 是同一批路由——差别只在**调用方必须交一份完整记录**。
     * PUT 是全量语义（服务端整条替换），所以 body 由 app.js 的 providerCapabilityBody
     * 从 state.providerRecords 里那份完整记录合并 patch 得到，不拿 /v1/models 的目录项凑
     * （那里没有 base_url，凑上去等于把上游洗掉）。
     * scope 分流只认服务端给的 can_edit：admin = 管理员改共享条目（真门在 RequireAdmin），
     * 其余走个人面（属主闸）。界面从来不是边界，这里选的是"打哪扇门"，不是"能不能打"。 */
    updateProviderCapabilities: (scope, id, patch) =>
      request((scope === "admin" ? "/v1/providers/" : "/v1/me/providers/")
              + encodeURIComponent(id), { method: "PUT", body: patch }),
    deleteMyProvider: (id) => request("/v1/me/providers/" + encodeURIComponent(id), { method: "DELETE" }),
    setMyDefaultProvider: (id) => request("/v1/me/providers/default", { method: "POST", body: { provider_id: id } }),
    testMyProvider: (id) => request(`/v1/me/providers/${encodeURIComponent(id)}/test`, { method: "POST" }),
    testMyProviderDraft: (rec) => request("/v1/me/providers/test", { method: "POST", body: rec }),

    /* 搜索源密钥（v0.32 W2，管理员面）：明文只在这一个请求体里过一趟，
     * 任何响应都不回显它（后端只给「末四位」掩码）。普通用户拿到 403——
     * 这把 key 服务全站降级链，边界与上面 /v1/providers 管理员面同一条。
     */
    searchKeys: () => request("/v1/search-keys"),
    setSearchKey: (source, api_key) =>
      request("/v1/search-keys/" + encodeURIComponent(source), { method: "PUT", body: { api_key } }),
    deleteSearchKey: (source) =>
      request("/v1/search-keys/" + encodeURIComponent(source), { method: "DELETE" }),
    /* 服务端搜索（v0.39 L-1）：浏览器不再保存源站 key；查询经本站代理，
     * key 只在服务端由 search_api_sources 取用，响应只有 rows/reason。 */
    searchSource: (source, query, max_results = 5) =>
      request("/v1/search/source", { method: "POST",
        body: { source, query, max_results } }),

    /* 日程（v0.23 R3 · T2.6）：一天一份清单。day 留空 = 让服务端说今天是哪天，
     * 客户端自己不猜：手机改了系统时间、或跨天 0 点后才打开这一页，问出的"今天"
     * 都该是服务端那一份（R3-AC-3）。保存是整天 PUT 幂等替换，不是逐条增删——
     * 界面手里本来就握着全天那份，一次 PUT 重放结果相同，逐条的口子留给工具侧。
     */
    getSchedule: (day) => request("/v1/schedule" +
      (day ? "?day=" + encodeURIComponent(day) : "")),
    putSchedule: (day, items) => request("/v1/schedule",
      { method: "PUT", body: { day, items } }),

    // Metadata only. Web does not upload snapshots or read screen content.
    personalUsage: (expectedOwner, day, signal) => request("/v1/me/usage" +
      (day ? "?day=" + encodeURIComponent(day) : ""), { expectedOwner, signal }),
    deviceContextStatus: (expectedOwner) => request("/v1/device/context", { expectedOwner }),
    revokeDeviceContext: (expectedOwner) => request("/v1/device/context", { method: "DELETE", expectedOwner }),

    createSession: (model, expectedOwner) => request("/v1/sessions?model=" + encodeURIComponent(model), { method: "POST", expectedOwner }),
    listSessions: expectedOwner => request("/v1/sessions", { expectedOwner }),
    searchSessionContent: (query, expectedOwner, signal) => request("/v1/session-search",
      { method: "POST", body: { query }, expectedOwner, signal }),
    listSessionArchive: (expectedOwner, signal) => request("/v1/session-archive", { expectedOwner, signal }),
    setSessionArchive: (sessionId, archived, expectedOwner, signal) => request("/v1/session-archive",
      { method: "PUT", body: { session_id: sessionId, archived }, expectedOwner, signal }),
    historyDisplay: row => historyDisplays.get(row),
    getSession: (id, expectedOwner) => request("/v1/sessions/" + encodeURIComponent(id), { expectedOwner }),
    setMessageReaction: (sid, ref, emoji) => request(
      `/v1/sessions/${encodeURIComponent(sid)}/messages/${encodeURIComponent(ref)}/reaction`,
      { method: "PUT", body: { emoji } }),
    deleteSession: (id) => request("/v1/sessions/" + encodeURIComponent(id), { method: "DELETE" }),
    /* 导出：换一张一次性下载票据。壳里的 WebView 收不到 blob 下载、也不会给下载
       请求带 Authorization，所以文件必须由服务端给一个真实的 https 链接。 */
    exportTicket: (id, expectedOwner) => request(`/v1/sessions/${encodeURIComponent(id)}/export-ticket`, { method: "POST", expectedOwner }),
    replaceMessages: (id, messages, baseRevision) => {
      if (!/^[0-9a-f]{64}$/.test(baseRevision || ""))
        return Promise.reject(Object.assign(Error("历史版本未确认"), { status: 409 }));
      return request("/v1/sessions/" + encodeURIComponent(id) + "/messages",
        { method: "PUT", body: { messages, base_revision: baseRevision } });
    },
    chat: (payload) => request("/v1/chat", { method: "POST", body: payload }),
    // v0.40 自动压缩：把一段对话压成前情摘要。**不是** chat 的别名——
    // /v1/chat 有 session_id 就往会话历史里落两条消息，而这个动作必须无副作用：
    // 摘要请求本身不该变成用户"说过的话"。判据见 main.py 的 chat_summarize。
    summarize: (payload, expectedOwner) => request("/v1/chat/summarize", { method: "POST", body: payload, expectedOwner }),
    followUpSuggestions: (payload, expectedOwner, signal) => {
      // Only the captured, authenticated owner and canonical revision may opt in.
      if (typeof expectedOwner !== "string" || !/^[!-~]{1,256}$/.test(expectedOwner)
          || !/^[0-9a-f]{64}$/.test(payload?.base_revision || "")
          || !payload.session_id || !payload.message_ref)
        return Promise.reject(new Error("无法确认追问建议范围"));
      return request("/v1/chat/suggestions", { method: "POST", body: payload, expectedOwner, signal });
    },
    streamChat,
    streamRegeneration,
    cancelRegeneration,
    answerReplacementEligibility: opts => answerReplacementRead(opts, true),
    getAnswerReplacementHistory: opts => answerReplacementRead(opts, false),
    streamAnswerReplacement: (opts,onChunk,onEvent) => streamRegeneration(opts,onChunk,onEvent,true),
    cancelAnswerReplacement: opts => cancelRegeneration(opts,true),
    userEditEligibility: opts => answerReplacementRead(opts,true,true),
    streamUserEdit: (opts,onChunk,onEvent) => streamRegeneration(opts,onChunk,onEvent,"edit"),
    cancelUserEdit: opts => cancelRegeneration(opts,"edit"),
    currentChatEligibility: opts => answerReplacementRead(opts,true,false,true),
    currentChatEditEligibility: opts => answerReplacementRead(opts,true,true,true),
    streamCurrentChat: (opts,onChunk,onEvent) => streamRegeneration(opts,onChunk,onEvent,"current"),
    streamCurrentChatEdit: (opts,onChunk,onEvent) => streamRegeneration(opts,onChunk,onEvent,"current-edit"),
    cancelCurrentChat: opts => cancelRegeneration(opts,"current"),
    cancelCurrentChatEdit: opts => cancelRegeneration(opts,"current-edit"),
    /* "停止"是一个显式动作，不再只是关页面的副作用：带 run_id 打服务端取消，翻标志、
     * 尽力当场关上游、下一个付费轮不发生（见 core/stream_runs.py + main.py 的 cancel 端点）。
     * 归属判定在服务端：不是你的/不存在的 run_id 都是同一句 404，cancel 不是探测信道。 */
    cancelStreamRun: (runId) =>
      request("/v1/chat/stream/" + encodeURIComponent(runId) + "/cancel", { method: "POST" }),

    /* 记忆：身份仍只由凭据决定。expectedOwner 是服务器核对 Cookie 的前置条件，
     * 不属于请求体，不能选择目标账号。 */
    addMemory: (content, expectedOwner) =>
      request("/v1/memory/add", { method: "POST", body: { content, summarize: false }, expectedOwner }),
    listMemory: (limit = 50, expectedOwner) =>
      request(`/v1/memory/list?limit=${limit}`, { expectedOwner }),
    searchMemory: (query, topK = 10, expectedOwner) =>
      request("/v1/memory/search", { method: "POST", body: { query, top_k: clampTopK(topK) }, expectedOwner }),
    deleteMemory: (memoryIds, expectedOwner) =>
      request("/v1/memory/delete", { method: "DELETE", body: { memory_ids: memoryIds }, expectedOwner }),
    // 全库统计是管理员端点：调用前先看角色（app.js 的 isAdmin），
    // 别把一个"你没权限"报成"服务挂了"。
    memoryStats: () => request("/v1/memory/stats"),
    feedback: (messageId, rating, comment) =>
      request("/v1/feedback", { method: "POST", body: { message_id: messageId, rating, comment } }),
    feedbackScoped: (sid, ref, messageId, rating) =>
      request("/v1/feedback/scoped", { method: "POST", body: {
        session_id: sid, message_ref: ref, message_id: messageId, rating } }),
    /* 意见反馈 → 管理员收集页（v0.27，与安卓 submitUserFeedback 同一条链路）。
       图片走「先传后附」：每张先 upload() 换成 upload id，再连正文/邮箱一起提交。
       编号在服务端分配（FB-0000NN），这一版起反馈不再跳去仓库 issue。 */
    submitUserFeedback: (text, email, images) =>
      request("/v1/user-feedback", { method: "POST",
        body: { text, email: email || null, images: images && images.length ? images : null } }),

    /* v0.31 审批层：一次性票据确认。decision 只接受 "allow" / "reject"。
     * 票据超时或已消费时服务端返回 404，UI 据此判定卡片失效（不重复弹）。 */
    confirmApproval: (ticketId, decision) =>
      request("/v1/approval/confirm", { method: "POST",
        body: { ticket_id: ticketId, decision: decision } }),
    automationChatProposals: (sessionId, expectedOwner, signal) =>
      request("/v1/automations/proposals?session_id=" + encodeURIComponent(sessionId), { expectedOwner, signal }),
    automationChatList: (sessionId, expectedOwner, signal) =>
      request("/v1/automations?session_id=" + encodeURIComponent(sessionId), { expectedOwner, signal }),
    automationChatDetail: (id, expectedOwner, signal) =>
      request("/v1/automations/" + encodeURIComponent(id), { expectedOwner, signal }),
    automationChatConfirm: (proposalId, sessionId, expectedOwner, decision) =>
      request("/v1/automations/proposals/" + encodeURIComponent(proposalId) + "/confirm",
        { method: "POST", expectedOwner, body: { expected_user_id: expectedOwner, session_id: sessionId, decision } }),
    getApprovalStatus: (ticketId) =>
      request("/v1/approval/" + encodeURIComponent(ticketId)),

    /* 任务面（v0.35 #133）：读侧只有一个真相源。卡片状态一律由 GET /v1/tasks/{id} 现读，
     * 流里的帧最多算"去读一次"的提示——stream_runs 的缓冲随进程没，只有"读"才让
     * 「服务重启后这张卡片还在」成为用户自己验得了的事。
     *
     * answerTask 走的是**一次长阻塞 POST**：/v1/agent/orchestrate 在服务端是同步 def
     * （跑完、或再次挂回断点才回话，这一枪不许改成 async），断连时服务端照跑，所以
     * 它不收 signal——没有任何客户端动作该掐掉一个已经在花钱的执行。
     *
     * goal 必填（task_router.py 的 OrchestrateRequest 里 goal 那一格没有默认值，缺它整枪 422），
     * 续跑判定认的却是 task_id：恢复分支从头到尾不读形参 goal。于是这里把任务自己那条
     * goal 原样带回去——留空串也能过校验，但那会把"这一枪在续哪件事"从服务端的日志与
     * Task 记录里抹掉，而它恰好是排查重复付费时唯一想看的那一行。
     */
    taskPageSize,
    listTasks: (page) => {
      if (!page || !Number.isInteger(page.offset)) return request("/v1/tasks");
      const status = page.status ? "&status=" + encodeURIComponent(page.status) : "";
      return request("/v1/tasks?mine=true&limit=" + taskPageSize + "&offset=" + page.offset + status);
    },
    startTask: (goal, requestId, providerId, owner, sessionId) => request("/v1/tasks", {
      method: "POST", body: { goal, request_id: requestId, provider_id: providerId || null,
                              expected_user_id: owner,
                              ...(sessionId === undefined ? {} : { session_id: sessionId }) },
    }),
    resumeTask: (id, body) =>
      request("/v1/tasks/" + encodeURIComponent(id) + "/resume", { method: "POST", body }),
    stopTask: (id) => request("/v1/tasks/" + encodeURIComponent(id) + "/cancel", { method: "POST" }),
    getTask: (taskId) => request("/v1/tasks/" + encodeURIComponent(taskId)),
    getFollowupTask: (taskId, owner) => {
      if (!owner) return Promise.reject(Object.assign(new Error("无法确认当前账号身份"), { status: 409 }));
      return request("/v1/tasks/" + encodeURIComponent(taskId), { expectedOwner: owner });
    },
    addTaskFollowup: (taskId, owner, body) => {
      if (!owner || body?.expected_user_id !== owner || body?.association !== "explicit")
        return Promise.reject(Object.assign(new Error("无法确认任务补充输入身份"), { status: 409 }));
      return request("/v1/tasks/" + encodeURIComponent(taskId) + "/followups",
        { method: "POST", body, expectedOwner: owner });
    },
    answerTask: (goal, taskId, userAnswer, waitingSince) =>
      request("/v1/agent/orchestrate", { method: "POST",
        body: { goal, task_id: taskId, user_answer: userAnswer,
                expected_waiting_since: waitingSince } }),
  };
})();
