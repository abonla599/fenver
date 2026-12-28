"""PWA 前端托管：让手机浏览器直接访问后端即可使用，无需单独的前端服务。

静态资源与 API 同源，因此前端一律使用相对路径调用 /v1/*，不再需要把
服务器地址硬编码进客户端——这正是此前 127.0.0.1 写法让手机端无法使用的根因。

缓存策略（2026-09-22 改）：外壳一次开门要发 11 个请求，每一个此前都必须完整回源
一趟。量过的数是源站 2~18ms、走隧道单趟 ttfb 300~430ms——慢的不是应用，是趟数。
所以带版本号的资源给一年 immutable，不带版本号的仍旧 no-cache。
"""
import base64
import hashlib
import os
import posixpath
import re
import sys
import threading
import time
import zlib
from collections import defaultdict
from datetime import timezone
from functools import lru_cache
from email.utils import formatdate, parsedate_to_datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse as StarletteFileResponse

from app.core import apk_cache, release_signature, releases
from app.core.auth_router import _client_ip

# APK 的 MIME 只写这一次；浏览器认的是它 + Content-Disposition，两样缺一就变成
# "下载已完成，但点开后系统问这是什么文件"。
APK_MEDIA_TYPE = "application/vnd.android.package-archive"


def _static_dir() -> str:
    """定位静态目录，兼容 PyInstaller 打包后的解包路径。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app", "web", "static")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


STATIC_DIR = _static_dir()


def _admin_dir() -> str:
    """管理员页的位置。与 PWA 同层但分目录：它不属于聊天前端，
    不该被 /app 那份 service worker 的作用域覆盖。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app", "web", "admin")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "admin")


ADMIN_DIR = _admin_dir()


# 一年 immutable。它之所以敢用，靠的是下面那个水印：文件一变水印就变、URL 就变。
IMMUTABLE = "public, max-age=31536000, immutable"

# HTML 只允许晚 30 秒。这是"重复打开"剩下最后那一趟回源的价钱：30 秒内可能拿到旧
# 页面配新脚本，所以页面自己带构建号去对一次、对不上就重载（见 static/index.html 里
# 的 window.__ASSETS__ 与 app.js 的 staleBuild）。测试里按这个数字钉，谁把它调大就红。
PAGE_CACHE = "public, max-age=30"

# 哪些引用要跟着水印走：按扩展名认，不另列清单——加一个新资源不需要想起来改第二处。
_REF = re.compile(r'\b(?:src|href)="[^"?]*\.(?:css|js|png|jpe?g|svg|webmanifest)"')

# `?v=` 只许长成这个样子：一串十进制数字，也就是 `asset_token()` 自己发得出去的那一枚
# （`f"{_newest_mtime():.0f}"`）。用 [0-9] 而不是 \d，因为 `\d` 认梵文/阿拉伯-印度数字，
# 而那些字符同样不该被拼进 JS 字面量。判据与理由见 _query_token。
_QUERY_TOKEN_RE = re.compile(r"[0-9]+")

_TOKEN = ""

# 页内会执行的内联脚本（CSP 哈希的射程）：`src=` 的由 `'self'` 管，不在此列。
_INLINE_SCRIPT_RE = re.compile(r"<script\b(?P<attrs>[^>]*)>(?P<body>.*?)</script\s*>",
                               re.IGNORECASE | re.DOTALL)
_SCRIPT_SRC_ATTR_RE = re.compile(r"\bsrc\s*=", re.IGNORECASE)
_SCRIPT_TYPE_RE = re.compile(
    r"""\btype\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.IGNORECASE)
_JS_SCRIPT_TYPES = {"", "text/javascript", "application/javascript", "module",
                    "text/ecmascript", "application/ecmascript"}


def _newest_mtime() -> float:
    newest = 0.0
    for root in (STATIC_DIR, ADMIN_DIR, SITE_DIR):
        for base, _, files in os.walk(root):
            for name in files:
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(base, name)))
                except OSError:      # 正好有人在替换文件：少看一个不丢正确性
                    continue
    return newest


def asset_token() -> str:
    """当下这一版静态资源的水印 = 三份静态目录里最新的修改时间。

    算一次就够：这些文件只随构建变化。每次请求重扫一遍目录，等于把拖慢首屏的那个瓶颈
    换个地方再放一遍。测试要换水印时改 `_TOKEN`——判据都从这里取，不存在第二份。
    """
    global _TOKEN
    if not _TOKEN:
        _TOKEN = f"{_newest_mtime():.0f}"
    return _TOKEN


def _query_token(scope) -> str:
    """`?v=` 里那一串：只认服务端自己发得出来的形状（纯数字），别的算"没有"。

    为什么必须校验（2026-10-08 安全收口）：这个值不是"用来比对的输入"，它是**要被拼进
    页面和 worker 的那段 JS 的字面量**。`rewritten_html` 把它原样 `replace` 到
    `__ASSET_TOKEN__` 的位置上，落点是 `static/index.html` 里的
    `window.__ASSETS__ = "…"` 与 `static/sw.js` 的 `const V = "…"`。取的是
    `scope["query_string"]` 的原始字节（不经 Starlette 解码，也就任何形状都可能进来），
    于是 `?v=A"B` 就把一行 `window.__ASSETS__ = "A"B";` 发到了别人浏览器里——一次查询
    参数反射。写这行的人当时只想"让带水印的 URL 走 immutable"，没意识到同一个值还有
    第二个用处，这条判据补的就是那处没说出口的假设。

    合格线就是 `asset_token()` 自己的形状：它算出来的那一句 `f"{_newest_mtime():.0f}"`
    ——纯十进制数字，没有引号、没有 `<`、没有空白。

    不合格时回空串，而**调用点 `token or asset_token()` 会把它回落到服务端那一枚**——
    这一档是特意选的，不是图省事：回空串会让 `window.__ASSETS__` 变成空字串，页面就
    拿不到自己的构建号，`app.js` 的 `staleBuild` 对账随之失效，人正好落进
    "旧 HTML 配新 JS" 那一档（缺元素、点了没反应）。缓存那一侧的行为不变且仍然保守：
    不认识的 `?v=` 不等于当下水印，所以拿不到 `IMMUTABLE`，照旧 no-cache。
    """
    for pair in (scope.get("query_string") or b"").split(b"&"):
        if pair.startswith(b"v="):
            raw = pair[2:].decode("utf-8", "replace")
            return raw if _QUERY_TOKEN_RE.fullmatch(raw) else ""
    return ""


def stamp_assets(html: str) -> str:
    """把 HTML 里对本地资源的引用换成带水印的那一个 URL。

    `sw.js` 刻意跳过：service worker 的注册地址是写死的那一个，给它换 URL 等于每次
    注册一个新 worker，而旧的那个永远等不到更新。
    已经带 `?` 的引用不匹配，所以这个替换是幂等的——重复盖不会叠出 `?v=1?v=2`。
    """
    token = asset_token()

    def one(match):
        whole = match.group(0)
        attr, _, value = whole.partition('="')
        path = value[:-1]
        if path.rsplit("/", 1)[-1] == "sw.js":
            return whole
        return f'{attr}="{path}?v={token}"'

    return _REF.sub(one, html)


def inline_script_hashes(html: str):
    """这一页每一段**会执行的内联脚本**的 CSP 哈希（sha256 → base64，按出现顺序去重）。

    必须对**每一页替换完水印之后**的正文调用：`/app` 的那段内联脚本里就写着
    `window.__ASSETS__ = "<水印>"`，水印一变，哈希就得跟着变。各页的段数不同，这里
    按每页自己的正文算，不在注释里数它们。量的是"这一次真要发出去的字节"，不是模板
    文件——写死哈希的那条路在换版时不会报错，只会让整页脚本在浏览器里一条拒绝、全哑。
    带 `src=` 的脚本由 `'self'` 管；`type` 不是 JS 的块（JSON-LD 之类）浏览器不执行，
    也不该混进 script-src。
    """
    found = []
    for match in _INLINE_SCRIPT_RE.finditer(html):
        attrs, code = match.group("attrs"), match.group("body")
        if _SCRIPT_SRC_ATTR_RE.search(attrs):
            continue
        type_match = _SCRIPT_TYPE_RE.search(attrs)
        if type_match:
            mime = next(g for g in type_match.groups() if g is not None)
            if mime.split(";", 1)[0].strip().lower() not in _JS_SCRIPT_TYPES:
                continue
        # 浏览器解析 HTML 时先把 CRLF/CR 统一成 LF，再按规范化后的脚本文本对 CSP
        # 哈希；服务端若按文件原始字节算，Windows 上 CRLF 的检出会让头里的哈希与
        # 浏览器算出的永远差一个 \r，整页内联脚本被拒（2026-10-21 更新日志页实测：
        # 页面停在“正在载入…”且 /site/changelog.json 一次都没发出）。这里必须用
        # 浏览器看到的那份文本，不是磁盘上的原始字节。
        code = code.replace("\r\n", "\n").replace("\r", "\n")
        digest = hashlib.sha256(code.encode("utf-8")).digest()
        found.append(base64.b64encode(digest).decode("ascii"))
    return list(dict.fromkeys(found))


# connect-src 的两档口径。全站页面里，浏览器要连的只有同源 /v1：`app.js` / `api.js`
# 里一个绝对 URL 都没有（grep `http://` `https://` 为零），旧的「直连搜索」`searchDirect()`
# 也已删除（`test_web_search_direct_contract.py` 钉它不许回来）⇒ 两个搜索源不需要
# 出现在全站这一档里，多列一条就是多开一条浏览器能往外发的路。
# 唯一的例外是连通性探测页（`/site/probe.html`）：它的目标地址由用户在页面里填
# （默认 https://api.deepseek.com），页面靠 fetch 直连供应商完成 1–6 项探测，第 7 项
# 还单独直连博查 / Tavily 看 CORS，所以那一页必须放开任意 https。放开 https 是本页的
# 既定用途，不是全站口径；http/ws 不放开。
CONNECT_SRC_STRICT = "'self'"
CONNECT_SRC_PROBE = "'self' https:"
PROBE_PAGE_PATH = "/site/probe.html"


def content_security_policy(script_hashes=(), page_path: str = "/") -> str:
    """CSP 的拼装点只此一处；`script_hashes` 是当前文档内联脚本的 sha256。

    `page_path` 只影响 `connect-src`：探测页（`PROBE_PAGE_PATH`）用放开 https 的那一档，
    其余所有页面只有同源 `'self'`。按路径分档只分这一条指令，别的指令
    两档一字不差——别把 `page_path` 扩成"按页面各自配策略"的口子。

    为什么是"运行时算哈希"而不是 nonce：HTML 允许缓存 30 秒（`PAGE_CACHE`）。nonce
    若每响应随机，头与身虽在**同一次**渲染里一致，但"缓存里的头/身"这种边角要把
    一致性寄在浏览器与边缘的缓存实现上；而这里的内联脚本只随水印变，水印又是进程内
    算一次（`asset_token()` 的 `_TOKEN` 缓存），于是"进程内稳定的 sha256"既满足
    缓存，也满足换版：重启后 mtime 变 → 水印变 → 正文变 → 哈希在同一趟渲染里重算。
    每一条指令的代价见 `site_headers` 的注释。
    """
    scripts = " ".join(["'self'", *[f"'sha256-{h}'" for h in script_hashes]])
    # #278 (2026-11-29): `page_path` 是浏览器送来的**原始**路径，不是 StaticFiles 解析出的
    # 目标文件。os.path.normpath 把 `/site/probe.html/`、`/site//probe.html`、`/site/./probe.html`
    # 都收敛到那一个文件——StaticFiles.get_path 用的正是同一把尺子。不归一化时，这些变体
    # 拿到的是**同一份 probe.html**（里面有 fetch 的探测脚本），却落进裸 `'self'` 档：探测
    # 在浏览器里全红，而 changelog 还在教用户跑它，屏幕上没有任何“这是路径写错了”的提示。
    # 归一化只在这里做：其余指令两档一字不差，page_path 不许扩成按页面配策略的口子。
    # posixpath（不是 os.path）：URL 路径永远是正斜杠；os.path.normpath 在这台 Windows
    # 上会把 `/site/probe.html` 变成 `\site\probe.html`，连精确路径都匹配不上——
    # 第一版就是这么把探测页自己判红的。
    normalized = posixpath.normpath(page_path) if page_path else page_path
    connect_src = CONNECT_SRC_PROBE if normalized == PROBE_PAGE_PATH else CONNECT_SRC_STRICT
    return (
        "default-src 'self'; "
        f"script-src {scripts}; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        f"connect-src {connect_src}; "
        "frame-src 'none'; "
        "frame-ancestors 'none'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )


def rewritten_html(source: StarletteFileResponse, token: str,
                   if_none_match: str = "", page_path: str = "/") -> Response:
    """HTML（以及要盖水印的 sw.js）出门前的那一次改写，连带把条件请求保住。

    HTML 允许缓存 `PAGE_CACHE` 这么久：它是"重复打开"这条路上剩下的最后那一趟回源。
    代价要说明白——这几十秒里可能拿到旧 HTML 配新 JS，界面会缺元素、点不动。所以同
    一次改写把 `__ASSET_TOKEN__` 也填进页面（`window.__ASSETS__`），app.js 拿它跟服务
    端当下那一版对一次，对不上就自己重载一次（只重载一次，见 app.js 的 `staleBuild`）：
    "改版后有一小会儿是坏的"从等人刷新变成自己好回来。
    `sw.js` 继续 no-cache：它是注册的入口，晚一步发现新版就等于再等一次开页面。
    自己算 ETag 是为了条件请求：整页 HTML 三十多 KB，丢了它每次导航都全量重发。

    CSP（#143）也挂在这一趟里：`script-src` 的 sha256 量的是**替换完水印之后**的
    内联脚本文本，且与正文同一次渲染产出。`asset_token()` 进程内只算一次，所以同一
    进程里每一响应的哈希稳定；重启后水印变、正文变、哈希跟着重算，头与身不会拆家。
    `page_path` 原样转给 `site_headers`，用来选 `connect-src` 那一档（只有探测页与
    其余页面不同）。
    """
    with open(source.path, "rb") as fh:
        raw = fh.read().decode("utf-8")
    is_page = source.path.endswith(".html")
    text = stamp_assets(raw).replace("__ASSET_TOKEN__", token)
    hashes = inline_script_hashes(text) if is_page else ()
    body = text.encode("utf-8")
    etag = f'"st-{zlib.crc32(body):08x}-{len(body):x}"'
    cache = PAGE_CACHE if is_page else "no-cache"
    if etag in if_none_match:
        return site_headers(Response(status_code=304, headers={"ETag": etag}),
                            cache=cache, script_hashes=hashes, page_path=page_path)
    return site_headers(Response(content=body, media_type=source.media_type,
                                 headers={"ETag": etag}),
                        cache=cache, script_hashes=hashes, page_path=page_path)


def site_headers(response, cache: str = "no-cache", script_hashes=(),
                 page_path: str = "/"):
    """全站响应共用的一组头，CSP 拼装只走 `content_security_policy()` 一处（其中
    `connect-src` 按路径分探测页/其余两档，见下）：/app、/admin、/site 的静态资源走
    RevalidatingStaticFiles，官网 index.html 走 FileResponse，两头都收口在这里。

    不抽出来的话就有第二份缓存字面量，改一份漏一份——和 _PROTECTED_PREFIXES
    在测试里"不抄第二份清单"是同一个道理。

    调用方传进来的 `cache` 只有三种取值，每一种对应一笔说得出名字的取舍：
    - `IMMUTABLE`：URL 里已经写明是哪一版的资源（带当下水印）；
    - `PAGE_CACHE`：HTML，允许晚 30 秒，且页面带着自己的水印去对账、不对就自己重载；
    - `"no-cache"`：裸地址与旧水印的资源、以及 `sw.js`。宁可多问一趟也不把人钉在一份
      旧文件上——旧 URL 一旦被允许长缓存，就直接复刻 2026-09-17 那次"改了没生效"。

    CSP 自 #143 起是一整组（此前只有 frame-src/object-src，等于对"页面里被塞进一段
    <script>"一个字都没说）。`connect-src` 有两档，除此之外每页一字不差；每一条都是
    取舍，不是模板抄来的：
    - `default-src 'self'`：兜住 manifest / 字体 / 媒体这些没单列的取处；前端不引任何 CDN。
    - `script-src 'self' 'sha256-…'`：页面引用的外链脚本全部同源；每一页内联脚本的哈希
      由 `rewritten_html` 对该页替换水印后的正文现算（见 `inline_script_hashes`，各页
      按自己的正文算）。**没有 'unsafe-inline'**——有它，哈希就等于白算。
    - `style-src 'self' 'unsafe-inline'`：PWA 页本身没有内联 style，但头是全站共用的：
      /admin/index.html 有 `style=` 属性、/site/probe.html 有 `<style>` 块。把它们迁进
      CSS 之前这条只能留着（为兼容 admin/probe 保留，收紧不在本票射程）。
    - `img-src 'self' data: blob:`：附件预览与聊天图片走 objectURL（app.js / api.js 的
      `URL.createObjectURL`），没有 `blob:` 预览就整片空白；`data:` 留给粘贴的 data URI。
      模型回复里的外链图片会被挡掉——有意为之（挡追踪像素），要放开得先有人明确同意。
    - `connect-src 'self'`：页面里的请求一律 /v1 同源——`app.js` / `api.js` 里一个绝对
      URL 都没有，搜索走服务端代理 `POST /v1/search/source`（key 因此不进浏览器，见
      `test_web_search_direct_contract.py`）。这一档原先还列着博查 / Tavily 两个源站，
      那是给已删除的浏览器直连函数 `searchDirect()` 留的位子：函数没了、白名单还开着，
      等于防线比需要的宽（安全单 S3 摘掉）。今天真从浏览器直连那两个源的只有探测页。
    - 探测页（`/site/probe.html`）是唯一例外，单独一档 `connect-src 'self' https:`：
      它的 endpoint 由用户在页面里填（默认 https://api.deepseek.com），页面靠 fetch
      直连供应商完成 1–6 项探测。这是连通性探测页的既定用途，不是全站口径；只放开
      https，不放开 http/ws，其余页面照旧严格。
    - `frame-src 'none'`：全站零 iframe（2026-09-19 grep 确认），它挡的是"WebView 里
      @JavascriptInterface 会挂到每个 frame"这条路。
    - `frame-ancestors 'none'`：没人能把这几个页面嵌进自己的 iframe（点击劫持）。
      它管的方向与 `frame-src` 相反：一个管"我们嵌别人"，一个管"别人嵌我们"，
      两条都要有。`/health`、`/v1/*`、框架 404 没有 CSP，由 main.py 的全局
      `X-Frame-Options: DENY` 兜住同一件事。
    - `object-src 'none'`：没有插件/内嵌 PDF 需求，堵 <object>/<embed> 这条执行面。
    - `base-uri 'self'`：被注入的 <base> 不能把相对脚本地址挪去别处。
    - `form-action 'self'`：表单全是同源 JS 提交，注入一个外站 action 也送不出去。
    service worker 的注册走 script-src 的回落（同源 sw.js），因此不需要单列 worker-src。
    """
    response.headers["Cache-Control"] = cache
    response.headers["Content-Security-Policy"] = content_security_policy(
        script_hashes, page_path=page_path)
    return response


class RevalidatingStaticFiles(StaticFiles):
    """带当下水印的资源 → 一年 immutable；HTML → 30 秒；裸地址、旧水印、sw.js → no-cache。

    HTML 与 sw.js 出门前还要盖一次水印（见 `stamp_assets`），所以"页面引用的资源是
    上一版"这件事不会悄悄发生：引用和它指向的文件由同一个水印绑在一起，而页面带着
    自己的水印去对账（`window.__ASSETS__`）。

    这一套换掉的是一条更贵的旧规则：源站原先对 /app 与 /admin 完全不表态，缓存策略由
    别人代填（Cloudflare 给 .css/.js 注入 max-age=14400），2026-09-17 重建重启之后
    公网拿到的仍是 80 分钟前那份 `style.css`（`cf-cache-status: HIT`），界面改版在
    用户那边成了"改了没生效"。当天的解法是一律 no-cache——正确，但一次开门那 11 个
    请求每一个都要完整回源一趟，实测单趟 ttfb 300~430ms，代价最后落在首屏上。
    """

    async def get_response(self, path: str, scope):
        # 这一趟请求的东西一律走局部变量：一个 StaticFiles 实例服务所有并发请求，
        # 把 If-None-Match 存在 self 上就是"下一个请求看见上一个请求的头"。
        token = _query_token(scope)
        incoming = next((v.decode("latin-1") for k, v in scope.get("headers") or ()
                         if k == b"if-none-match"), "")
        response = await super().get_response(path, scope)
        target = getattr(response, "path", "") or ""
        if isinstance(response, StarletteFileResponse) and target.endswith((".html", "sw.js")):
            # 这里必须留 `or asset_token()`：`token` 为空串的两种来源（没带 `?v=`、
            # 带了但不是纯数字）都要回落成服务端自己那一枚，页面与 worker 才拿得到构建号
            # （判据见 _query_token 那段：占位符落点是 index.html 的 `window.__ASSETS__`
            # 与 sw.js 的 `const V`，两处都是 JS 字符串字面量，所以"发出去的字面量"只有
            # 经过校验的这一种形状）。
            # 完整请求路径一并交给 rewritten_html：探测页与其余页面的 connect-src 分两档
            # （判据与理由见 CONNECT_SRC_PROBE 那段），别的指令不按路径分。
            return rewritten_html(response, token or asset_token(), incoming,
                                  page_path=scope.get("path", ""))
        # 认不出当下水印（包括压根不合格）的一律 no-cache：给一个 URL 上带任意查询参数的
        # 响应发一年 immutable，等于让人存进书签的那条旧地址被钉死一年。
        return site_headers(response, cache=IMMUTABLE if token == asset_token() else "no-cache")


def mount_pwa(app: FastAPI) -> None:
    """把 PWA 挂到 /app。

    必须直接 mount 到 app 上：include_router 无法携带子 Mount 路由。
    html=True 使 /app/ 直接返回 index.html；service worker 与页面同目录，
    作用域自然收敛在 /app 下，不会拦截 /v1/* 接口请求。
    """
    app.mount("/app", RevalidatingStaticFiles(directory=STATIC_DIR, html=True), name="pwa")


def mount_admin(app: FastAPI) -> None:
    """把管理员页挂到 /admin。

    这个地址是公开的——有意为之：页面是个不含任何数据的空壳，用户数据只能
    经 /v1/admin/* 那套 require_admin 接口取到。鉴权中间件的保护前缀只有
    /v1/、/docs 等，所以这里不需要动 PUBLIC_PATHS。
    """
    app.mount("/admin", RevalidatingStaticFiles(directory=ADMIN_DIR, html=True), name="admin")


def _site_dir() -> str:
    """官网文件的位置。和 PWA 同层、分目录：它是给人看的一页,不是聊天前端,
    不该被 /app 那份 service worker 的作用域覆盖。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app", "web", "site")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")


SITE_DIR = _site_dir()


# ---------- 「安卓版」那颗按钮的闸门（审查 #8，2026-09-23） ----------
# 免鉴权 + 一次点击最多搬 16MB 过内存、还要替来客朝 GitHub 跑一趟——原先没有任何
# 并发/频率闸门：一个人写个循环就能把出口带宽和内存按住，全站陪着他卡。
# 三样东西，各挡一种形状：
# ① 按来源 IP 限频：一小时 6 次够真人"换了手机再下一次"和一次失败后的重试，脚本则要
#    每 6 次换一枚真 IP；来源取 auth_router._client_ip 那一个口径（必经 Cloudflare 时
#    才认 CF-Connecting-IP），不在此处重写第二份取 IP 的逻辑——两边一漂移，闸门就挡错人。
#    **每一次真回字节都扣格子，包括从下面③的接力里拿到的**：这一格量的是"这个来源
#    从我们这儿搬走了多少出口字节"，不是"GitHub 被打了几趟"。
# ② 单飞行代取：同一时刻最多一个人真正朝 GitHub 跑。槽位被占时**只多等一小段**
#    （APK_SLOT_RETRIES × APK_SLOT_WAIT_SECONDS，默认 2×3s）再退——不是排队：那等于把
#    攻击者的积压搬进线程池；但 0.23.x 老壳的自动更新恰恰是从自家出口取字节，一次
#    浏览器下载把它撞成 302（HTML）就是一次白失败的尝试，而这一等只在"真的有人在途"
#    时发生，攻击者想让我们多睡 3 秒也得先花掉自己的格子。
# ③ 60 秒接力缓存：把刚取回的那一版字节留给紧跟其后的第二台设备。它同时消掉
#    ②的等待与一次 GitHub 往返，键是版本号而不是 URL：新版一发布键就变，旧字节自然
#    作废，不可能把上一版递给这一版的人（HTTP 侧照旧 no-cache，浏览器不许自己留）。
# 只有真开了代取才扣格子的老口径改成了"真回了字节就扣"：退路（没有快照、拿不到槽）
# 依旧一格不扣，所以 ①③ 各自的红线都没动。
# v0.28 起这三样前面还站着一档**磁盘**：验过发布校验值的最新包常驻本地
# （core/apk_cache.py），命中就既不占槽也不朝 GitHub 跑——②③ 两档从"每次下载都要
# 赌一把 GitHub"降级成"缓存还没捂热时的过渡"；①照旧，因为它量的是出口带宽。
APK_WINDOW_SECONDS = 3600
APK_MAX_PER_SOURCE = 6
MAX_TRACKED_APK_SOURCES = 4096
_APK_DOWNLOADS = defaultdict(list)
_APK_SLOTS = threading.Semaphore(1)
APK_SLOT_RETRIES = 2
APK_SLOT_WAIT_SECONDS = 3.0
APK_RELAY_TTL_SECONDS = 60.0
_APK_RELAY: dict = {}              # version -> (monotonic, name, bytes)
_APK_RELAY_LOCK = threading.Lock()


# ---------- 「安卓版」这颗按钮的 HTTP 缓存口径（2026-11-13 修「下载太慢」） ----------
# 修复前的现场（公网 https://ai.fenever.xyz 实测，同一分钟内三次整包）：7917507 字节
# 分别用了 8.2s / 9.1s / 12.1s，三次响应头都是 `cache-control: no-cache` +
# `cf-cache-status: EXPIRED`；同一条端点在 127.0.0.1:8000 上只要 10~30ms。
# 判读：字节其实**在** Cloudflare 边缘（EXPIRED 的意思就是"存着、但过期了"），慢的是
# 每个访问者都让边缘经隧道把整包**再传一遍**——家用上行 6~8Mbps，正好对上 8~12s。
# 而边缘之所以每次都只得整包重拉，是因为这条响应从来答不出 304：`Response(content=data)`
# 只认完整 GET，代理带着 If-None-Match / If-Modified-Since 来问"还是不是那一份"，
# 它一律回 200 + 整包。
# 同一台机器同一时刻的对照：/site/site.css 带 `no-cache` + ETag，第二次请求是
# `cf-cache-status: REVALIDATED`、0.97s、源站回 304——边缘**能**替源站省掉字节，
# 前提是源站答得上条件请求。
# 所以这里三件事一起做：
#   ① 出盘改 FileResponse：流式 + Range/断点续传白送，7.9MB 也不再整份进内存；
#   ② 校验值按版本钉死：ETag = 版本号 + 发布摘要（见 apk_etag），版本一换就换，
#      边缘上那份旧字节当场失效；
#   ③ 答条件请求：校验值对得上回 304（几百字节的往返），对不上回整包。
# `max-age=0, must-revalidate` 是刻意的，不是"缓存没开"：这条 URL 指的就是"最新那一版"，
# 而版本快照 30 秒一换，任何正数保鲜期都可能把上一版发给下一个人（既有纪律，见
# 下面那颗按钮的注释与 _relay_put）。0 秒 + must-revalidate 的含义是——边缘**可以**存，
# 但每次使用前必须拿这枚版本钉死的校验值回来核一次：核对了就 304，核不对就重下。
# **永远不会**在没有核对的情况下把旧包发出去，而每趟回源从 7.9MB 降到几百字节。
APK_CACHE_CONTROL = "public, max-age=0, must-revalidate"


def apk_etag(version: str, sha256: str = "") -> str:
    """这一版字节的**强**校验值：版本号 + 发布摘要前 16 位。

    强（不带 `W/`）是 Range 要求的：`If-Range` 只认强校验值，弱校验值会让断点续传
    退化成"从头再下一遍"。摘要进 ETag 是为了让"版本号没动、字节被人换掉"也换校验值
    ——边缘下一次重验证就会把它认成另一份，而不是继续端旧字节。
    """
    tail = (sha256 or "")[:16]
    return f'"{version}-{tail}"' if tail else f'"{version}"'


def _apk_headers(name: str, etag: str, last_modified: str = "") -> dict:
    """官网那颗按钮的响应头：附件名 + 可缓存口径 + 版本钉死的校验值 + 允许 Range。"""
    headers = {
        "Content-Disposition": f'attachment; filename="{name}"',
        "Cache-Control": APK_CACHE_CONTROL,
        "ETag": etag,
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
    }
    if last_modified:
        headers["Last-Modified"] = last_modified
    return headers


def _http_date(value: str):
    """把 HTTP 日期串读成带时区的 datetime；读不懂就抛（调用方当"没带条件"处理）。"""
    parsed = parsedate_to_datetime(value.strip())
    if parsed is None:
        raise ValueError(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _apk_not_modified(request: Request, etag: str, last_modified: str = "") -> bool:
    """这次请求能不能只用校验值答完（304），一个字节的包都不出。

    `If-None-Match` 优先于 `If-Modified-Since`（RFC 7232）：带了前者却对不上时，即使
    后者对得上也必须回 200——反过来会让"我们换了包"这件事被一个过期的日期掩盖。
    """
    inm = (request.headers.get("if-none-match") or "").strip()
    if inm:
        for raw in inm.split(","):
            tag = raw.strip()
            if tag == "*" or tag == etag or (tag.startswith("W/") and tag[2:] == etag):
                return True
        return False
    ims = (request.headers.get("if-modified-since") or "").strip()
    if not ims or not last_modified:
        return False
    try:
        since = _http_date(ims)
        modified = _http_date(last_modified)
    except (TypeError, ValueError):
        # 日期读不懂就当"没带条件"：宁可多下一趟整包，也不许因为一句坏日期把人
        # 判成"你已经有了"。这条判据的错法必须是"更保守"，不是"更省"。
        return False
    return modified <= since


class ApkFileResponse(StarletteFileResponse):
    """FileResponse，但校验值是**按版本钉死**的那一枚（流式与 Range 由父类提供）。

    为什么要派生这一层：父类自己算的 ETag 是 `mtime-size` 的 md5——它一换版本当然也换，
    但它换的理由只是"文件被重写过"，与"这是哪一版"无关；更要紧的是父类的 `If-Range`
    判据（`_should_use_range`）写死成它自己算的那一枚，不跟着改的话：客户端拿着我们
    发给它的 ETag 来做断点续传，`If-Range` 永远对不上，Range 会被忽略、整包从头再来
    ——看起来"支持 Range"，实际每次续传都退化成重下。
    """

    def __init__(self, path: str, *, etag: str, last_modified: str, **kwargs):
        super().__init__(path, **kwargs)
        self.pinned_etag = etag
        self.pinned_last_modified = last_modified

    def _should_use_range(self, http_if_range, stat_result) -> bool:
        return http_if_range in (self.pinned_etag, self.pinned_last_modified)


def apk_file_response(request: Request, path: str, *, name: str, version: str,
                      sha256: str = "") -> Response:
    """盘上那份包的响应：流式 + Range，校验值按版本钉死；对得上校验值就回 304。

    `stat_result` 先在这里取一次再交给父类：一来 `Last-Modified` 要用它，二来父类拿到
    它就不再自己 stat——同一份字节在"判定"与"发送"之间被换掉的窗口因此只剩打开文件那
    一瞬（apk_cache 刚刚整份核过摘要，这个窗口本来就是"加速器故障"级别）。
    """
    stat_result = os.stat(path)
    last_modified = formatdate(stat_result.st_mtime, usegmt=True)
    etag = apk_etag(version, sha256)
    headers = _apk_headers(name, etag, last_modified)
    if _apk_not_modified(request, etag, last_modified):
        return Response(status_code=304, headers=headers)
    return ApkFileResponse(path, etag=etag, last_modified=last_modified,
                           media_type=APK_MEDIA_TYPE, headers=headers,
                           stat_result=stat_result)


# 单区间 Range（`bytes=0-1023` / `bytes=1024-` / `bytes=-512`）。多区间按 RFC 允许忽略
# （回整包），不另造 multipart 编码——那条路的读者（下载器/壳）从来只发单区间。
_APK_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def apk_bytes_response(request: Request, data: bytes, *, name: str, version: str,
                       sha256: str = "") -> Response:
    """内存里那份字节的响应（接力档 / 上游实时代取档）：同一套缓存口径 + 单区间 Range。

    内存档今天只在上游实时代取的那一趟才会被走到，但它回的仍是"官网那颗按钮的字节"。
    两条路给出两套 HTTP 语义的话，断点续传会以"有时能用有时不能用"的样子坏掉——那正是
    最难查的一类。
    """
    etag = apk_etag(version, sha256)
    headers = _apk_headers(name, etag)
    if _apk_not_modified(request, etag):
        return Response(status_code=304, headers=headers)
    size = len(data)
    raw_range = (request.headers.get("range") or "").strip()
    if request.headers.get("if-range", etag) != etag or len(raw_range) > 128:
        raw_range = ""
    m = _APK_RANGE_RE.match(raw_range) if raw_range else None
    if m and (m.group(1) or m.group(2)):
        if not m.group(1):                            # bytes=-512：末尾那一段
            start, end = max(0, size - int(m.group(2))), size - 1
        else:
            start = int(m.group(1))
            end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
        if start >= size or start > end:
            return Response(status_code=416,
                            headers={**headers, "Content-Range": f"bytes */{size}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return Response(content=data[start:end + 1], media_type=APK_MEDIA_TYPE,
                        status_code=206, headers=headers)
    return Response(content=data, media_type=APK_MEDIA_TYPE, headers=headers)


def _apk_throttled(ip: str) -> int:
    """还让不让这个来源再搬一次；让则返回 0，否则返回 Retry-After 秒数。"""
    now = time.monotonic()
    recent = [t for t in _APK_DOWNLOADS[ip] if now - t < APK_WINDOW_SECONDS]
    _APK_DOWNLOADS[ip] = recent
    if len(_APK_DOWNLOADS) > MAX_TRACKED_APK_SOURCES:
        for key in [k for k, v in _APK_DOWNLOADS.items() if not v]:
            _APK_DOWNLOADS.pop(key, None)
    if len(recent) >= APK_MAX_PER_SOURCE:
        return max(1, int(APK_WINDOW_SECONDS - (now - min(recent))) + 1)
    return 0


def _relay_get(version: str):
    """这一版刚取回来的字节还在不在；返回 (name, data) 或 None。"""
    with _APK_RELAY_LOCK:
        hit = _APK_RELAY.get(version)
    if not hit:
        return None
    bought_at, name, data = hit
    if time.monotonic() - bought_at >= APK_RELAY_TTL_SECONDS:
        return None
    return name, data


def _relay_put(version: str, name: str, data: bytes) -> None:
    """只留最新那一版：留着旧版就是白占 16MB，而没有任何人会再要它。"""
    with _APK_RELAY_LOCK:
        _APK_RELAY.clear()
        _APK_RELAY[version] = (time.monotonic(), name, data)


_PINNED_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _pinned_bytes(path: str, size: int, digest: str) -> bytes:
    """Keep one verified snapshot. A delayed FileResponse could reopen a replaced path."""
    with open(path, "rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("APK changed during admission")
    return data


def _website_apk_plan():
    """Resolve on every click and origin miss, independent of the updater's 30s snapshot."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    try:
        manifest, _, _ = releases.load_manifest()
        if not manifest or not manifest.get("signature"):
            return None
        version = manifest["version"]
        if (not isinstance(version, str) or version != releases.normalize_version(version)
                or manifest["url"] not in {"https://" + host + releases.SELF_APK_PATH
                                          for host in releases.SELF_HOST_DOMAINS}):
            return None
        key = serialization.load_der_public_key(bytes.fromhex(release_signature.PUBLIC_KEY_HEX))
        key.verify(bytes.fromhex(manifest["signature"]),
                   release_signature.canonical_for_manifest(manifest), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        return None
    return {"version": version, "name": manifest["apk_name"],
            "sha256": manifest["sha256"], "size": manifest["size"]}


def _pinned_path(plan):
    return f'/site/apk/{plan["version"]}/{plan["sha256"]}.apk'


def reset_apk_gates_for_tests() -> None:
    """把三样闸门的进程级状态一次清空（测试用它等价于"换一台刚起来的机器"）。"""
    with _APK_RELAY_LOCK:
        _APK_RELAY.clear()
    _APK_DOWNLOADS.clear()
    _pinned_bytes.cache_clear()


def install_site(app: FastAPI) -> None:
    """官网:`GET /` 出 index.html,静态资源挂 `/site`。

    为什么不是 app.mount("/", ...)：根 Mount 的 .path 是空串,而它会部分匹配一切
    路径,让 Starlette 的 redirect_slashes 不再运行——/health/、/docs/ 一起变 404,
    未匹配的 POST 从 404 变 405。backend/tests/test_auth_endpoints.py 里带斜杠变体的
    那条安全测试钉的正是尾斜杠语义,不该为一个落地页付账。
    """
    @app.get("/", include_in_schema=False)
    async def site_index():
        # 和 /app、/admin 的 HTML 同一个出口：先盖水印再出门，且这一页自己不缓存。
        return rewritten_html(FileResponse(os.path.join(SITE_DIR, "index.html")), asset_token())

    # 更新日志页：与首页同一套页面口径（rewritten_html + asset_token），缓存头也就与
    # /、/app/ 一致（见 rewritten_html 里 PAGE_CACHE 那条）。页面自己去读同目录下那份
    # changelog.json（由 tools/gen_changelog.py 从 docs/releases/*.md 渲染、随包发布，
    # 因为 docs/ 不进 EXE）。
    # 这条同样必须注册在 /site 那个 Mount **之前**：Mount 按前缀匹配，排在后面的精确
    # 路由永远轮不到——症状不是报错，是"点了更新日志 404"。
    @app.get("/changelog", include_in_schema=False)
    async def site_changelog():
        return rewritten_html(FileResponse(os.path.join(SITE_DIR, "changelog.html")), asset_token())

    # 这条必须注册在 /site 那个 Mount **之前**：Mount 是按前缀匹配的，排在后面的
    # 精确路由永远轮不到——症状不是报错，是"点了安卓版 404"。
    @app.get("/site/download/android.apk", include_in_schema=False)
    def website_android_apk(request: Request):
        # Native navigation works without scripts. Only the final digest URL can be cached.
        headers = {"Cache-Control": "no-store"}
        if retry := _apk_throttled(_client_ip(request)):
            return Response(status_code=429, headers={**headers, "Retry-After": str(retry)})
        plan = _website_apk_plan()
        if plan:
            path = apk_cache.cached_file(plan["version"], plan["sha256"])
            try:
                if path and os.path.getsize(path) == plan["size"]:
                    return RedirectResponse(_pinned_path(plan), status_code=307, headers=headers)
            except OSError:
                pass
        return Response(status_code=503, headers={**headers, "Retry-After": "30"})

    @app.get("/site/apk/{version}/{digest}.apk", include_in_schema=False)
    def versioned_android_apk(request: Request, version: str, digest: str):
        # Never use a request component as a filesystem path or fall back to latest.
        if not re.fullmatch("[0-9a-f]{64}", digest):
            return Response(status_code=404, headers={"Cache-Control": "no-store"})
        return serve_apk(request, (version, digest))

    @app.get("/site/android.apk", include_in_schema=False)
    def site_android_apk(request: Request):
        return serve_apk(request, None)

    def serve_apk(request: Request, pinned):
        """官网那颗「安卓版」：服务端替访问者把这一版的 APK 取回来，一次点击直接落盘。

        为什么不 302 到 GitHub：那正是这颗按钮原本把人丢去的地方。取不到就退回发布页
        ——那是本次改动之前的行为，所以最坏情况不比以前差；但绝不回 200 空文件，
        那在手机上长成"下载完成了，点开却没反应"。

        必须是**同步 def**：这条要朝 GitHub 搬一百来 KB 的字节，写成 async 就是占着
        事件循环干活（判据在 tests/test_event_loop_not_blocked.py 的名单里）。
        reason 一律打进日志：EXE 是隐藏窗口起的，不打印就只剩人猜是哪一层坏了。

        2026-09-23（审查 #8）起带闸，2026-10-01 补齐第三档：按来源限频 + 有界的
        单飞行等待 + 60 秒同版接力，见 _APK_DOWNLOADS 上面那段。2026-10-02（v0.28）
        又在最前面加了磁盘那一档：验过发布校验值的最新包落在本地盘上，命中就不出网
        （判据与纪律在 core/apk_cache.py）。退路不变：拿不到真
        字节一律 302 发布页或 429，绝不回 200 空文件。这一条同时是 0.23.x 老壳
        「检查更新」的字节出口（`releases.SELF_APK_PATH`），所以那两档闸撞到它时
        的代价被特意压低：一次撞闸只是慢一点或多扣一格，不再是一次必然失败的下载。

        2026-11-13（「下载安卓版太慢」）：出盘那一路从"整包读进内存再回 200"改成
        FileResponse 流式 + 单区间 Range，并**答得上条件请求**——校验值按版本钉死
        （见 `apk_etag`），对得上就回 304。根因与实测数据见 APK_CACHE_CONTROL 上面那段：
        慢的不是源站（本机 10~30ms），是 Cloudflare 边缘每趟都得把 7.9MB 经家庭上行
        再传一遍，而这个端点过去从不回 304，边缘无从省掉那趟传输。
        """
        if pinned:
            plan = _website_apk_plan()
        else:
            plan, why = releases.download_plan()
        if pinned and (not plan or pinned != (plan["version"], plan.get("sha256"))):
            return Response(status_code=404, headers={"Cache-Control": "no-store"})
        if not plan:
            print(f"[site] 代取 APK 失败，退回发布页：{why}", flush=True)
            return RedirectResponse(releases.releases_page(), status_code=302)
        ip = _client_ip(request)
        if (retry_after := _apk_throttled(ip)):
            raise HTTPException(status_code=429, detail="下载尝试过于频繁，请稍后再试",
                                headers={"Retry-After": str(retry_after)})

        # 响应口径（缓存头 / 校验值 / Range / 304）统一在 apk_file_response 与
        # apk_bytes_response 里，理由见 APK_CACHE_CONTROL 上面那段实测记录。
        # 这里只留一件事：**校验值必须按这一版的版本号钉死**——用"最新那一版"当键，
        # 边缘上那份旧字节就会在下一次版本切换后继续被当成新的发出去。
        def charge(response: Response) -> Response:
            """扣格子后原样返回。量的是**真出盘的字节**：304 一个字节都不出，不计费。

            这一格一小时只有 6 格，量的是"这个来源搬走了多少出口带宽"。把校验请求也
            计进去的话，一次缓存复核（304）或一次断点续传的定位就会占掉真人额度——
            而它们连一个包都没下。字节照出（200/206）的每一趟仍然照扣，红线条寸不动。
            """
            if not pinned and plan.get("sha256") and response.status_code in (200, 206, 304):
                response.headers["Link"] = f'<{_pinned_path(plan)}>; rel="alternate"'
            if response.status_code in (200, 206):
                _APK_DOWNLOADS[ip].append(time.monotonic())
            return response

        def served_bytes(name: str, data: bytes):
            return apk_bytes_response(request, data, name=name,
                                      version=plan["version"],
                                      sha256=plan.get("sha256") or "")

        # 磁盘那一档（v0.28）：上一版发布时验过摘要的字节就在本地盘上，直接从磁盘
        # 出去——不占槽、不朝 GitHub 跑，也就没有"GitHub 慢或正忙"这一种失败。
        # 格子照扣：它量的是出口字节，不是 GitHub 往返。读文件失败（被手删/磁盘问题）
        # 不 500，退回下面的接力档：缓存是加速器，不是单点。
        cached = apk_cache.cached_file(plan["version"], plan.get("sha256") or "")
        if pinned:
            if not cached:
                return Response(status_code=503, headers={"Cache-Control": "no-store"})
            try:
                # Serialize concurrent misses so they share one bounded allocation.
                with _PINNED_LOCK:
                    data = _pinned_bytes(cached, plan["size"], pinned[1])
            except (OSError, ValueError):
                return Response(status_code=503, headers={"Cache-Control": "no-store"})
            response = served_bytes(plan["name"], data)
            response.headers["Cache-Control"] = (
                "public, max-age=31536000, immutable" if response.status_code in (200, 206, 304)
                else "no-store")
            return charge(response)
        if cached:
            # 整份读进内存改成由 FileResponse 流出去：7.9MB 不再每个下载者各占一份堆，
            # 断点续传与 304 也由同一份实现提供（见 ApkFileResponse）。
            try:
                return charge(apk_file_response(request, cached, name=plan["name"],
                                                version=plan["version"],
                                                sha256=plan.get("sha256") or ""))
            except OSError as e:
                # 读文件失败（被手删/磁盘问题）不 500，退回下面的接力档：
                # 缓存是加速器，不是单点。判据在打开文件那一刻，所以 try 包住整条构造。
                print(f"[site] APK 缓存读取失败，退回接力档：{type(e).__name__}", flush=True)

        # 接力那一档：60 秒内第二个人（同屋第二台设备、老壳失败后的重试）不再占槽、
        # 不再朝 GitHub 跑，字节直接从这里出去；格子照扣——它量的是出口字节。
        relay = _relay_get(plan["version"])
        if relay and (not plan.get("sha256") or hashlib.sha256(relay[1]).hexdigest() == plan["sha256"]):
            return charge(served_bytes(relay[0], relay[1]))

        got = False
        for _ in range(APK_SLOT_RETRIES):
            if _APK_SLOTS.acquire(timeout=APK_SLOT_WAIT_SECONDS):
                got = True
                break
        if not got:
            print("[site] 代取 APK 已有他人在途且等不到，退回发布页", flush=True)
            return RedirectResponse(releases.releases_page(), status_code=302)
        try:
            _APK_DOWNLOADS[ip].append(time.monotonic())
            data, why = releases.fetch_asset(plan["url"])
        finally:
            _APK_SLOTS.release()
        if data is None:
            print(f"[site] 代取 APK 失败，退回发布页：{why}", flush=True)
            return RedirectResponse(releases.releases_page(), status_code=302)
        # 这一趟搬到的字节顺手落盘（只代管带发布校验值的那一版，判据见
        # core/apk_cache.py）：下一个访问者、以及点「立即更新」的那台手机，
        # 都不必再替 GitHub 的可用性买单。落盘失败不影响本次响应。
        ok, cache_why = apk_cache.store(plan["version"], data, plan.get("sha256") or "")
        if not ok:
            print(f"[site] APK 未落盘代管：{cache_why}", flush=True)
        _relay_put(plan["version"], plan["name"], data)
        # 这一档上面已经扣过格了（那一行在朝上游跑之前：来回都是这个来源的账）。
        return served_bytes(plan["name"], data)

    app.mount("/site", RevalidatingStaticFiles(directory=SITE_DIR), name="site")
