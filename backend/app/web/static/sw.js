/* PWA service worker：缓存应用外壳，接口请求一律走网络。
 * /v1/* 与 /app 下的 API 绝不被缓存，否则手机会读到上一次的会话与记忆数据。
 *
 * `__ASSET_TOKEN__` 由服务端在 sw.js 出门前替换（见 backend/app/web/web_router.py 的
 * rewritten_html）——这一份内容跟着构建变，缓存名也跟着变，所以下面的 activate 会
 * 把上一版整个清掉。以前那个 `-v9` 是手工 bump 的：忘了 bump 就是"改了但手机上
 * 还是旧的"，而它不报错。
 */
const V = "__ASSET_TOKEN__";
const CACHE = "ai-assistant-shell-" + V;

// 导航那两条不带水印：离线时浏览器发出去的就是 /app/ 这个裸地址，
// 带上 ?v= 的话这份兜底永远匹配不上。它的内容在出门前已经盖好当下水印。
const NAV = ["./", "index.html"];
const ASSETS = [
  "style.css",
  "app.js",
  "read-aloud.js",
  "readonly-display.js",
  "profile-avatar.js",
  "home-deck.css",
  "home-deck.js",
  "task-center.js",
  "chat-trace.js",
  "settings-feedback.js",
  "schedule-page.js",
  "device-context-page.js",
  "personal-usage-page.js",
  "api.js",
  "shell.js",
  "layers.js",
  "markdown.js",
  "manifest.webmanifest",
  "icon.png",
  "vendor/marked.min.js",
  "vendor/purify.min.js",
  "vendor/highlight.min.js",
  "vendor/hljs-github-dark.min.css",
];
const SHELL = NAV.concat(ASSETS.map((p) => p + "?v=" + V));

function immutableResponse(res) {
  return !!res && res.ok &&
    /(?:^|,\s*)immutable(?:,|$)/i.test(res.headers.get("cache-control") || "");
}

self.addEventListener("install", (evt) => {
  evt.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    // 导航页不能借 HTTP 的 30 秒旧缓存；安装可能正撞上服务端换包。
    await cache.addAll(SHELL.map(p => new Request(new URL(p, self.location.href), { cache: "reload" })));
    // 不同版本不能拼成一个可激活的离线包；不一致时让浏览器保留上一个 worker。
    for (const p of NAV) {
      const page = await cache.match(p);
      const stamp = page && (await page.text()).match(/window\.__ASSETS__\s*=\s*"([0-9]+)"/);
      if (!stamp || stamp[1] !== V) {
        throw new Error("shell page version mismatch");
      }
    }
    for (const p of ASSETS) {
      if (!immutableResponse(await cache.match(p + "?v=" + V))) {
        throw new Error("shell asset version mismatch");
      }
    }
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (evt) => {
  evt.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (evt) => {
  const req = evt.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.pathname.includes("/v1/")) return; // 接口永不缓存
  if (url.origin !== self.location.origin) return;

  const scope = new URL("./", self.location.href);
  const relative = url.pathname.slice(scope.pathname.length);
  if (!url.pathname.startsWith(scope.pathname)) return;

  // 导航联网时优先线上；离线时只回退到安装 worker 时与模块一同预缓存的那份页面。
  // 不能把新 HTML 写进旧 worker 的外壳缓存，否则下一次离线打开会引用未缓存的新版 URL。
  if (req.mode === "navigate" && NAV.includes(relative || "./")) {
    evt.respondWith(fetch(req).catch(async () => {
      const cache = await caches.open(CACHE);
      return await cache.match(req) || await cache.match("index.html") || Response.error();
    }));
    return;
  }

  // 只有本 worker 的精确水印资源才能用其预缓存；旧水印/裸地址/检查新版等请求
  // 交给浏览器正常联网，不把新版脚本存成旧版，也不拿 HTML 冒充缺失的 JS。
  if (!ASSETS.includes(relative) || url.search !== "?v=" + V) return;
  evt.respondWith(caches.open(CACHE).then(async (cache) => {
    const cached = await cache.match(req);
    if (cached) return cached;
    const res = await fetch(req);
    // 若源站已经升级，该旧水印地址会变成 no-cache：不可写入版本固定的缓存。
    if (immutableResponse(res)) {
      try { await cache.put(req, res.clone()); } catch (_) { /* 缓存写失败不影响联网读取 */ }
    }
    return res;
  }).catch(() => Response.error()));
});
