#!/usr/bin/env python3
"""`-Marker` 由**这一版要发的版本号**推导出来，不再由人在换包窗口里挑。

## 为什么这个文件存在

`deploy/swap-package.ps1` 在停进程之前把标记数**两次**：这一串必须出现在暂存包的
`_internal/app/web/static/app.js` 里，并且在装机包的那份里一次都不许出现（两侧计数闸，
`$stageMarkerLines` / `$liveMarkerLines` 那一段）。问题是**只改后端的一版**
（`backend/app/web/` 一字未动）本来没有任何天然满足这个条件的串。v0.34.2 之所以过得去，
是因为有人在 `app.js` 里手工补了一行 `release-marker-v0.34.2`。

手工挑串就是事故点，它有两种红法，而且**都是窗口打开之后才发现**：

1. 挑了两边都有的串 —— 预检被自己人盖章，换包后的 `ACCEPT` 成了一句空转验收
   （v0.34.1 那一次用的 `/changelog` 就是两边各 2 次）；
2. 挑了新包里根本没有的串 —— 预检当场拒绝，而看门狗已经被停、窗口已经开着。

`ff85ee0f` 补的是**产物**（那一行注释），不是机制：下一个人照样能挑一个两边都有的串。
本文件是机制那一半：标记是**算出来的**，不是选出来的。

## 规则（可机读，并且在打本地 tag / 构建之前就核得动）

    「这一版要发的是哪个号、是哪一形态」的权威 = docs/releases/<tag>.md 的 scope 行
        <!-- scope: server-only -->   ⇒ 本版只换服务端，安卓包不动（v0.34.1 就是这一形态）
        <!-- scope: android-only -->  ⇒ 本版只出安卓包，不换服务端包（tag 命名空间分家后的安卓线）
        没有这一行 / 写 installer      ⇒ 有可安装产物的那一版
    <VERSION>  = --expect 传进来的 tag；没有 --expect 时才是 build.gradle 的 versionName
                 （pre_tag_gate.py 第 1 条判据拿来跟 tag 比的就是那个**声明侧**，但它不是
                 "要切哪一版"的权威——只换服务端的一版根本不 bump 它）
    -Marker    必须逐字符等于 "release-marker-v<VERSION>"

    **有安装包那一版**：build.gradle 的 versionName 必须已经等于 <VERSION>（没追平就是
                 versionname-not-bumped，这是它本来就该拦的）；app.js 里这一串所在的行
                 必须**恰好一行**，而且 app.js 里最靠新的那枚标记必须就是这个版本
    **只换服务端那一版**：不许要求 bump versionName（它本来就不动，硬要求等于逼着发版的人
                 去宣布一个装不上的新安卓版本）。判据是一条**世界事实**、不是"开发者手边开着
                 哪个文件"：release-marker-v<VERSION> 此刻**不得出现在线上那份包里**
                 （`dist/run_backend/_internal/app/web/static/app.js` —— 就是 `swap-package.ps1`
                 数装机侧的那一份）。仓库的 app.js 里有没有这一行只说明走到哪一步，两种都**绿**，
                 token 写明是哪一刻：没有 ⇒ `server-only-moment=add-this-line`（把这一行补进
                 app.js 并提交，**先打本地 tag 再构建**——tag 必须先于构建存在，换包窗口里再补
                 就只能换出一份 tag 与内容对不上的包）；有了 ⇒
                 `server-only-moment=verified-ready-to-build`（暂存≥1 / 装机=0 的形状已经成立，
                 可以打本地 tag 并构建）。已经在**线上**了 ⇒ 无论仓库里有没有都拒绝
                 （`server-only-marker=already-present`）：两侧都数得到同一枚串 = v0.34.1 拿
                 `/changelog` 撞上的空转验收。并且 app.js 里不得有比它更新的标记
                 （`server-only-marker=newest-above`，标记是累积的，v0.34.2 那版就是两行）
                 **线上那份包读不到（新克隆 / CI / `dist/` 被清）⇒ 退 2 fail-closed**，
                 绝不当成"里面没有"——默认成 absent 等于在任何没有 `dist/` 的机器上把这一版事故
                 静默放成绿灯；要指认别的路径用 `--live-appjs <path>`（精确路径覆盖，
                 **不是**一个"跳过这一格"的布尔开关）。这个路径**必须是绝对路径**：
                 相对路径会按进程 CWD 解析，在生产机上可能正好指回真正在服务的那份包
                 （看起来指认了别的副本，实际读的是线上），所以相对 / 空一律退 2，
                 不按"没给"处理；本版判据不读装机侧时带了它同样退 2——一个不生效的
                 开关不许看起来像一条判据
    任意两枚标记之间**不得互为子串**：`Select-String -SimpleMatch` 数的是子串命中，
    `release-marker-v0.34.1` 会命中 `release-marker-v0.34.10` 那一行，于是"看起来是两枚
    不同的标记"其实是一枚两边都有的假判据

    docs/releases 里最高的那一版说明不得跑在 <VERSION> 前面，**除非它自己声明的是
    `<!-- scope: server-only -->`**：
    只换服务端的那一版不 bump versionName，所以"说明比声明侧新"正是它的预期形状（#71）——
    否则发版准备把说明落下来的那一刻，裸跑会常年红着，还顺手教人去 bump 一个装不上的版本号。
    读不出这一版的 scope（值不认识 / 读不出文本）就**不豁免**，照旧红

    **裸跑（不带 --expect）时 <VERSION> 与形态的来源**：versionName 只是其中一条线索，还要问
    "这一版正在路上的形状"。**最新那份说明若声明 android-only，裸跑直接退 2（UNKNOWN）**：
    本工具只推导服务端换包标记，安卓专用版不是服务端目标，也不许为它索要 app.js 标记——
    判不准就是不许，要核哪一版用 --expect 明示。下面几条同时成立，target 换成 docs/releases
    里最新那份说明的版本，
    判据随之变成「app.js 里最新 marker == 那个领先的版本」（等号右边取自说明，不是取自标记，
    所以一枚对不上说明的领先标记照旧红）：
        · 那份说明的版本号领先 versionName；
        · 那份说明自己声明 `<!-- scope: server-only -->`（值不认识 / 读不出文本 ⇒ 算没声明）；
        · app.js 里最新那枚标记也领先 versionName（还没补行的那一刻它不领先 ⇒ 回到原判据，
          那一刻"该领先的是哪一枚"由 --expect 那一路说）；
        · 那份说明的版本号是 versionName 的**紧邻下一版**：下一补丁、下一 minor 的 `.0` 或下一
          major 的 `.0.0`。跳号（v0.34.2 → v0.99.0）不换 target，报
          `bare-shape=version-jump`——裸跑只替"下一版"读形状，确要发跳号的一版就用 `--expect`
          把目标明示出来。这条是"标记行必须落在当前/紧邻的那一版上"，不是"app.js 里随便哪枚
          更大的标记都能当在途版本"。
    只换服务端的一版 marker 按设计就该领先（新包里有、线上包里绝没有），而它的 versionName
    按规矩不动，所以把裸跑的 target 焊死在 versionName 上 = 把这一版的正确形状判成红，还顺手
    印出上一版那枚已经躺在装机包里的串。
    这一支的**射程**：只读仓库里的 app.js 与那份说明，**不读装机侧那份包**（裸跑要在没有
    dist\\ 的机器上——CI、新克隆、清过盘——也能给结论；常驻锁就跑在那种机器上）。
    "这枚串线上是不是已经有了"只有 `--expect` 那一路判，见上。这一支判不了的：说明不存在、
    说明不领先 versionName、scope 行缺失或值不认识或读不出文本、标记还没补上、装机侧是否已有
    同一枚串、versionName 该不该追平（只换服务端的那一版不追）。

    版本号只认**规范三段号**（每段是 `0` 或非零开头的十进制数，无前导零）：`v0.34.03` 不是
    `v0.34.3` 的另一种写法，而是**认不出**——退 2，绝不先把它规范成 v0.34.3 再背书。
    docs/releases 里同值两形的文件名（`v0.34.3.md` 与 `v0.34.03.md`）并存时同样退 2，不按
    `os.listdir` 的返回顺序挑一份当权威：同一棵树在 CI 与本机必须给同一个结论。

发版准备那次一提交说明、一进版本，这里立刻给结论，并把**该用的那一串**直接打在消息里——
标记于是是抄机器的，不是挑的。说明缺 / 读不到 / scope 值不认识 ⇒ 退 2（fail-closed），
不放行，也**不许**顺手把 versionName 顶上去当替代判据。

## 为什么落在这里，而不是 pre_tag_gate.py 的第 6 条

`pre_tag_gate.py` 的第 3 条要求**线上 `/health` 的 build 已经等于这个 tag**，也就是说它
只有在上**线之后**才有绿灯；而标记缺不缺必须在上**线之前**就说，否则拦住的时刻正是它
最怕的时刻（窗口中间）。当前发版顺序是 `CI 全绿 → 本地全量复跑 → 本地打 tag → 构建
staging → swap-package → 线上验收 → pre_tag_gate → 推 tag`：tag 一打下去，构建烘进去的
就是那个提交，**换包窗口里再补或再改标记已经晚了**——只能换出一份 tag 与内容对不上的包。
所以判据的常驻位置是那两次复跑（锁在 `backend/tests/test_release_marker_derived_from_version.py`），
本文件的 CLI 是同一份判据的即时可读版：**发版准备时（补 app.js 那一行、打本地 tag 之前）**
跑一次，把该用的串抄进 app.js 并提交，再打 tag、构建；换包窗口里只核对，不在这里才决定标记。

## 用法

    python tools/release_marker.py                    # 自检并打印本版的 -Marker 串（发版准备时跑）
    python tools/release_marker.py --expect v0.35.0   # 打本地 tag 之前按目标版本核（tag 先于构建）
    # 只换服务端那一版才会读装机侧；仓库不在生产机上时用 --live-appjs 指到那份真在读的 app.js
    python tools/release_marker.py --expect v0.35.0 --live-appjs D:/old/run_backend/_internal/app/web/static/app.js

退出码：0 齐备；1 标记缺失/对不上号/那枚串已经在线上包里（上面那两种事故形状）；2 判据本身
拿不到（fail-closed，与 `pre_tag_gate.py` 同一档：证明不了就不许——**装机侧读不到也算拿不到**，
不放行、也不按"里面没有"处理）。
"""
import argparse
import os
import re
import sys

# 与 tools/pre_tag_gate.py 的 _VERSION_NAME_RE 必须是同一条（漂移由 tests 钉住）：
# 声明侧只有一份，否则第 1 条判据和这把锁会在两个不同的"版本"上各自点头。
VERSION_NAME_RE = re.compile(r'^\s*versionName\s+"([^"]+)"', re.M)
# 规范三段号：每段是 `0` 或非零开头的十进制数。`0.34.03` / `01.2.3` 不是同一版的另一种写法，
# 而是另一串字符——它们会和规范形在 version_key 上撞值，却会被 tag / 文件名 / 标记逐字符区分。
VERSION_CORE_RE = re.compile(r'^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$')
MARKER_RE = re.compile(r'release-marker-v([0-9][0-9A-Za-z_.+-]*)')
RELEASE_NOTE_RE = re.compile(r'^v(\d+\.\d+\.\d+)\.md$')
FULL_TAG_RE = re.compile(r'^v\d+\.\d+\.\d+$')
APP_JS_RELPATH = os.path.join("backend", "app", "web", "static", "app.js")
# 装机侧（线上那份包）的 app.js：`deploy/swap-package.ps1` 数 `$liveMarkerLines` 读的就是这一份，
# 本文件把它当同一份事实来读——判据的输入必须和它建模的那道闸的输入一致，否则"绿"只是两套
# 各算各的。仓库目录在这台机器上同时是生产机，所以缺省就在 repo_root 下面；读，**绝不写**。
LIVE_APP_JS_RELPATH = os.path.join(
    "dist", "run_backend", "_internal", "app", "web", "static", "app.js")
GRADLE_RELPATH = os.path.join("android-native", "app", "build.gradle")
RELEASES_RELPATH = os.path.join("docs", "releases")
# 与 tools/gen_changelog.py 的 _SCOPE_RE / SCOPE_SERVER_ONLY / SCOPE_INSTALLABLE 曾是各一份
# （#68 合并）：现在 `gen_changelog` 直接 import 本文件的常量与 `scope_from_text`，合法值只有
# 这一个元组、扫描只有这一份实现，否则"这一版到底是不是只换服务端"会长出第三种真相。
SCOPE_RE = re.compile(r"^\s*<!--\s*scope:\s*([A-Za-z0-9._-]+)\s*-->\s*$")
SECTION_RE = re.compile(r"^##\s+(.*)$")
SCOPE_SERVER_ONLY = "server-only"
SCOPE_INSTALLABLE = "installer"
# 安卓专用的一版：只出 APK、不换服务端包。它与 installer 的区别是"有没有服务端侧"，
# 不是"有没有安装包"——所以 note_scope 的 bool（是不是只换服务端）对它与 installer
# 同为 False，而需要区分两者的判据（闸门第 3 关、裸跑拒判）读 note_scope_value 的原始值。
SCOPE_ANDROID_ONLY = "android-only"
VALID_SCOPES = (SCOPE_SERVER_ONLY, SCOPE_INSTALLABLE, SCOPE_ANDROID_ONLY)
SCOPE_SERVER_ONLY_LINE = "<!-- scope: server-only -->"
NOTE_MISSING = "missing"
# Publication is independent of delivery scope. An installer draft is not a
# server-only release and never authorizes shipping. Old notes (no marker)
# retain their historical meaning.
PUBLICATION_DRAFT_LINE = "<!-- publication: draft -->"
_PUBLICATION_HINT_RE = re.compile(r"<!--\s*publication\b", re.I)
_PUBLICATION_DRAFT_RE = re.compile(r"^\s*<!--\s*publication:\s*draft\s*-->\s*$", re.I)


def note_is_draft(text):
    """Return explicit draft state; malformed, duplicated or misplaced markers fail closed."""
    seen = False
    in_intro = True
    for raw in text.splitlines():
        if SECTION_RE.match(raw):
            in_intro = False
        if not _PUBLICATION_HINT_RE.search(raw):
            continue
        if seen or not in_intro or not _PUBLICATION_DRAFT_RE.fullmatch(raw):
            raise ValueError("invalid release-note publication marker")
        seen = True
    return seen


class MarkerSourceError(Exception):
    """判据要读的东西读不到/形状不对——一律 fail-closed，退 2，不许当成"没问题"。"""


def _read_text(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError as exc:
        raise MarkerSourceError("%s: %s" % (path, exc.__class__.__name__))
    except UnicodeDecodeError as exc:
        raise MarkerSourceError("%s: not-utf8(%s)" % (path, exc.__class__.__name__))


def version_key(text):
    match = VERSION_CORE_RE.match(text or "")
    if not match:
        parts = (text or "").split(".")
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            raise MarkerSourceError("non-canonical-version:%s" % text)
        raise MarkerSourceError("bad-version:%s" % text)
    return tuple(int(p) for p in match.groups())


def normalize_version(raw):
    """`0.34.2` 与 `v0.34.2` 是同一个版本；统一成不带 v 的三段号，比较只看数值。

    只接受规范三段号：前导零（`0.34.03`）不在这里被"修好"，而是让调用方 fail-closed。
    把它悄悄规范成 `0.34.3` 就等于背书一个逐字符不同于 tag / 文件名的版本号。
    """
    value = (raw or "").strip()
    if value.startswith("v"):
        value = value[1:]
    version_key(value)
    return value


def is_next_version(declared, candidate):
    """`candidate` 是不是 `declared` 的紧邻下一版：下一补丁 / 下一 minor 的 .0 / 下一 major 的 .0.0。

    裸跑（没有 --expect）只替"下一版"读在途形状。跳号（v0.34.2 → v0.99.0）不是机器能替人
    猜的形状：它既可能是真的要发那一版，也可能是 app.js 里躺着一枚写错的标记。两种都不该由
    裸跑盖章——确要发跳号的一版，用 `--expect` 把目标明示出来。
    """
    major, minor, patch = version_key(declared)
    return version_key(candidate) in {
        (major, minor, patch + 1),
        (major, minor + 1, 0),
        (major + 1, 0, 0),
    }


def declared_version(repo_root):
    """发版三件套的声明侧：build.gradle 的 versionName（与 pre_tag_gate 同源）。"""
    path = os.path.join(repo_root, GRADLE_RELPATH)
    if not os.path.isfile(path):
        raise MarkerSourceError("gradle-missing:%s" % path)
    match = VERSION_NAME_RE.search(_read_text(path))
    if not match:
        raise MarkerSourceError("gradle-no-versionName")
    return normalize_version(match.group(1))


def marker_for(version):
    """唯一的合法标记串：它只能被算出来。"""
    return "release-marker-v%s" % normalize_version(version)


def marker_lines(app_js_text):
    """按 Select-String 的口径返回 [(行号, 该行的标记版本)]，一行只算第一次命中。"""
    found = []
    for index, line in enumerate(app_js_text.splitlines(), start=1):
        match = MARKER_RE.search(line)
        if match:
            found.append((index, normalize_version(match.group(1))))
    return found


def count_marker_lines(app_js_text, marker):
    """装机侧/暂存侧那条闸数的是**行数**（子串命中），这里必须用同一把尺子。"""
    return sum(1 for line in app_js_text.splitlines() if marker in line)


def released_note_versions(repo_root):
    """docs/releases/vX.Y.Z.md 里已写过的版本（发版说明侧，第 2 条判据的仓库镜像）。

    文件名先排序再解析，同值两形（`v0.34.3.md` 与 `v0.34.03.md`）并存时**退 2**，不按
    `os.listdir` 的顺序挑一份当"最新"：那会让同一棵树在 CI 与本机判出不同 target。
    非规范版本号（前导零）也不在这里被规范成规范形——那是背书，不是校对。
    """
    folder = os.path.join(repo_root, RELEASES_RELPATH)
    if not os.path.isdir(folder):
        raise MarkerSourceError("releases-dir-missing:%s" % folder)
    names = sorted(name for name in os.listdir(folder) if RELEASE_NOTE_RE.match(name))
    seen = {}
    for name in names:
        raw = RELEASE_NOTE_RE.match(name).group(1)
        value = tuple(int(part) for part in raw.split("."))
        if value in seen:
            raise MarkerSourceError(
                "duplicate-release-note-version:%s / %s" % (seen[value], name))
        seen[value] = name
    return [normalize_version(RELEASE_NOTE_RE.match(name).group(1)) for name in names]


def release_note_path(repo_root, version):
    return os.path.join(repo_root, RELEASES_RELPATH, "v%s.md" % normalize_version(version))


def scope_from_text(text):
    """从一段发版说明里读 scope 行：`(found, value)`，`value` 已 strip().lower()。

    只扫标题之后、第一个 `##` 之前的引言区：`##` 小节里的正文（比如 v0.34.1 那句"本版
    只换服务端"）是给人读的历史叙述，不该被第二次当成机器判据——一份说明有**一个**声明
    位置就够了。两行 scope 时**第一行**说了算，与两把闸原来的读法一致。

    **全仓只有这一份扫描**（#68）：本文件的 `note_scope` 与 `tools/gen_changelog.py` 的
    `_parse_scope` 都吃它，同一份说明不会在"换包闸"和"发版说明页"里读出两个结论。
    这里只负责认出原始值、**不判**它合不合法：调用方拿 `VALID_SCOPES` 判，认不出的值必须
    各自 fail-closed（本文件退 2，生成器抛 ValueError），不许回落成"有安装包"。
    """
    for raw in text.splitlines():
        if SECTION_RE.match(raw):
            break
        match = SCOPE_RE.match(raw)
        if match:
            return True, match.group(1).strip().lower()
    return False, None


def note_scope_value(repo_root, version, require_publishable=False):
    """这一版声明的 scope **原始值**：`(value_or_None, reason)`。

    与 `note_scope` 同一份扫描、同一套 fail-closed（#68 的单源纪律）：缺说明回
    `(None, NOTE_MISSING)`；读不出文本回 `(None, release-note-unreadable:…)`；没有
    scope 行回 `(None, None)`（缺省形态＝有安装包）；值不认识回
    `(None, release-note-scope-unknown:…)`——**绝不**回落成任何一个合法值。
    需要区分 installer 与 android-only 的判据（闸门第 3 关、裸跑拒判）吃这一份；
    只问"是不是只换服务端"的判据继续吃 `note_scope` 的 bool，两者不会读出两个结论。
    """
    path = release_note_path(repo_root, version)
    if not os.path.isfile(path):
        return None, NOTE_MISSING
    try:
        text = _read_text(path)
    except MarkerSourceError as exc:
        return None, "release-note-unreadable:%s" % exc
    # Marker derivation may examine an in-flight installer while development
    # is underway, but release authorization must explicitly require a
    # publishable note. Neither mode accepts a malformed publication marker.
    try:
        draft = note_is_draft(text)
    except ValueError:
        return None, "release-note-publication-invalid:%s" % path
    if draft and require_publishable:
        return None, "release-note-draft:%s" % path
    found, value = scope_from_text(text)
    if draft and value != SCOPE_INSTALLABLE:
        return None, "release-note-publication-invalid:%s (draft requires installer scope)" % path
    if not found:
        return None, None
    if value not in VALID_SCOPES:
        return None, "release-note-scope-unknown:%s=%s（只认 %s）" % (
            path, value, " / ".join(VALID_SCOPES))
    return value, None


def note_scope(repo_root, version):
    """这一版声明的是"只换服务端"吗？权威就是它自己那份发版说明的 scope 行。

    返回 `(server_only, reason)`：reason 为 None 表示读到了结论；否则是
    `NOTE_MISSING`（没有这份说明）/ 一段"读不到"的说明（不是 utf-8、是目录……）。
    扫描是 `scope_from_text`（`tools/gen_changelog.py` 吃同一份实现，#68）：只扫标题之后、
    第一个 `##` 之前的引言区。scope 值不认识 = 报错，不当"没标"处理——静默回落成"有安装包"
    就是把一个装不上的版本号播出去，正是这枚标记要防的事。
    读法委托 `note_scope_value`（同一份实现）：android-only 与 installer 在这里同为
    False——两者都出安装包，"是不是只换服务端"这个问题的答案对它们相同。
    """
    value, reason = note_scope_value(repo_root, version)
    if reason is not None:
        return False, reason
    return value == SCOPE_SERVER_ONLY, None


def collisions(marker_a, marker_b):
    """两枚标记互为子串就是假判据：-SimpleMatch 数不出区别。"""
    if marker_a == marker_b:
        return False
    return marker_a in marker_b or marker_b in marker_a


def live_appjs_path(repo_root, override=None):
    """装机侧 app.js 的路径：缺省是 `<repo_root>/dist/...`（**绝对化**），覆盖值原样返回。

    缺省路径绝对化是有意的：`--repo-root` 本人可以是相对路径，而紧跟着的 `os.path.isfile`
    会按进程 CWD 解析——那会让"读的是传进来的那棵树"这句承诺在换一个 CWD 后失效。
    覆盖值不在这里归一化：`read_live_appjs` 要先判它是不是绝对路径，归一化会把这条
    拒绝理由抹掉（#72）。
    """
    if override is not None:
        return str(override)
    return os.path.join(os.path.abspath(repo_root), LIVE_APP_JS_RELPATH)


def read_live_appjs(repo_root, override=None):
    """装机侧那份 app.js ——「这枚串是不是已经在线上」的唯一判得住的事实。

    返回 `(text, path, None)` 或 `(None, path, reason)`。**读不到绝不回落成"里面没有"**：
    默认成 absent 就等于在任何没有 `dist\\` 的机器（新克隆、CI、清过盘）上把两侧都有的空转
    验收静默放成绿灯——那正是本文件要拦的事故，不能由判据自己制造。调用方拿到 reason
    一律退 2（fail-closed）。只读，不写、不建目录、不碰网络。

    覆盖值的两条 fail-closed（#72）：
    - **相对路径一律拒绝**。`os.path.isfile` 按进程 CWD 解析，而本工具就常在生产机的
      仓库根跑：`--live-appjs dist/run_backend/...` 看起来是"另一份副本"，实际读到的
      正是线上那份包（判据于是把"线上已有这枚串"洗成"没有"）。拒绝的 token 与
      "文件不存在"分开（`live-appjs-relative-path` / `live-appjs-empty-override`），
      否则运维会照着 `live-appjs-missing` 去补一份根本不缺的文件。
    - 路径在、但不是普通文件（例如传了个目录）标成 `live-appjs-not-a-file`，不标 missing。
    """
    path = live_appjs_path(repo_root, override)
    if override is not None:
        if not str(override).strip():
            return None, path, "live-appjs-empty-override"
        if not os.path.isabs(str(override)):
            return None, path, "live-appjs-relative-path:%s" % path
    if os.path.isdir(path):
        return None, path, "live-appjs-not-a-file:%s" % path
    if not os.path.isfile(path):
        return None, path, "live-appjs-missing:%s" % path
    try:
        return _read_text(path), path, None
    except MarkerSourceError as exc:
        return None, path, "live-appjs-unreadable:%s" % exc


def evaluate(repo_root, expect=None, live_appjs=None):
    """返回 (rc, 机读行列表)。rc：0 绿 / 1 形状不对 / 2 判据拿不到。

    `live_appjs` 只换服务端那一版才会用到（装机侧路径覆盖，形状同 `swap-package.ps1` 读的
    那份）；有安装包那一版**不读** `dist\\`——它的 versionName 已经追平，标记天然就在已装的
    那份包里，把"不在装机侧"套到它头上就是把 v0.34.2 这种已上线的形状判成红。
    也正因为它只在那一支生效，**带了却不生效**（installer 形态、或裸跑的在途形状）要当场
    退 2 而不是静静忽略（#72）：操作者以为指认了装机包、判据却根本没读它，绿灯就是假的。
    """
    lines = []
    try:
        declared = declared_version(repo_root)
        app_js_path = os.path.join(repo_root, APP_JS_RELPATH)
        if not os.path.isfile(app_js_path):
            raise MarkerSourceError("appjs-missing:%s" % app_js_path)
        app_js = _read_text(app_js_path)
        # 先读说明目录：同值两形的文件要在解析 app.js 之前就判掉，否则标记侧的非规范写法
        # 会先报错，把"两份说明争同一个版本值"这个真正的原因盖住。
        notes = released_note_versions(repo_root)
        found = marker_lines(app_js)
    except MarkerSourceError as exc:
        return 2, ["RELEASE-MARKER verdict=UNKNOWN reason=%s —— 判据读不到就是不许" % exc]

    target = declared
    bare_marker_ahead = False
    bare_version_jump = None
    if expect:
        value = expect.strip()
        if not FULL_TAG_RE.match(value):
            return 1, ["RELEASE-MARKER verdict=FAIL token=expect-must-be-full-tag got=%s" % value]
        try:
            target = normalize_version(value)
        except MarkerSourceError as exc:
            return 1, ["RELEASE-MARKER verdict=FAIL token=expect-must-be-canonical got=%s "
                       "reason=%s —— tag 只认规范三段号（无前导零），不把 v0.34.03 当成 v0.34.3"
                       % (value, exc)]
    else:
        # 裸跑（不带 --expect）：target 与 scope 的权威不再只有 versionName。只换服务端的一版
        # 按规矩不 bump versionName，而它的 -Marker 按设计**就该**领先 versionName（新包里有、
        # 线上包里绝没有），所以只看 versionName 会把这一版在途的形状读成 installer，进而要求
        # app.js 里最新那枚标记停在上一版——恰好是把该领先的那一枚判成红。进到下面这一支要
        # 同时成立，任何一条不成立都回到原有判据、一字未改：
        #   · docs/releases 里最新那份说明的版本号领先 versionName；
        #   · 那份说明自己声明 SCOPE_SERVER_ONLY（值不认识、读不出文本都算**没声明**：读不出就
        #     不豁免，这是"照旧红"，不是"放行"）；
        #   · app.js 里最新那枚标记也领先 versionName。还没补行的那一刻它不领先，那一刻仓库里
        #     没有任何机器可读的东西说清"该领先的是哪一枚"，形态判读归 --expect 那一路；
        #   · 那份说明的版本号是紧邻的下一版（下一补丁 / 下一 minor 的 .0 / 下一 major 的
        #     .0.0）。基线取"机器已经声明过的最高版本"：versionName 与比候选更低的那些发版
        #     说明里最高的一个。只换服务端的版本可以连续发（0.35.1 之后还有 0.35.2），而
        #     versionName 按规矩一直停在 0.35.0；拿它当基线会把第二个服务端补丁误判成跳号。
        #     跳号不换 target：app.js 里任何一枚更大的标记都能让"最新"领先，但只有紧邻的
        #     那一版才是裸跑能替人读的在途形状；确要发跳号的一版用 --expect 明示。
        # 成立时 target = 那份说明的版本，判据随之变成「app.js 里最新 marker == 那个领先的版本」
        # ——等号右边取自**说明**而不是取自标记，所以一枚领先却对不上说明的标记（领先到别的版本
        # 号）在这里仍然是红的。"恰好一行""不得互为子串"由 installer 那一支原样复用。
        # **射程**：这一支只读仓库里的 app.js 与那份说明，**不读装机侧那份包**——
        # "这枚串线上是不是已经有了"只有带 --expect 的那一路判，裸跑在没有 dist\\ 的机器
        # （CI、新克隆、清过盘）上也必须给得出结论，否则常驻锁在 CI 里就是恒 rc=2。
        # 这一支判不了的：说明不存在、说明不领先 versionName、scope 行缺失或值不认识或读不出
        # 文本、标记还没补上、装机侧是否已有同一枚串、以及"versionName 该不该追平"（本版不追）。
        newest_note = max(notes, key=version_key) if notes else None
        if newest_note is not None:
            newest_scope_value, _ = note_scope_value(repo_root, newest_note)
            if newest_scope_value == SCOPE_ANDROID_ONLY:
                # 裸跑不许跨命名空间猜目标：最新那份说明是安卓专用版时，它既不是服务端
                # 换包目标，也不该为它索要 app.js 标记（安卓版不换服务端包，app.js 是
                # 服务端 web 资产）。判不准就是不许——与装机侧读不到同一档 fail-closed，
                # 要核哪一版由 --expect 明示。installer 那一支的判据一个字节不改。
                return 2, ["RELEASE-MARKER verdict=UNKNOWN token=bare-shape=android-only-note "
                           "note=v%s —— 最新那份说明是安卓专用版（只出 APK、不换服务端包），"
                           "本工具只推导服务端换包标记：不把它当服务端目标，也不为它索要 "
                           "app.js 标记；请用 --expect <服务端 tag> 明示目标" % newest_note]
        if newest_note is not None and version_key(newest_note) > version_key(declared):
            note_is_server_only, _ = note_scope(repo_root, newest_note)
            newest_marker = max((v for _, v in found), key=version_key, default=None)
            if note_is_server_only and newest_marker is not None \
                    and version_key(newest_marker) > version_key(declared):
                baseline = max(
                    [declared] + [n for n in notes if version_key(n) < version_key(newest_note)],
                    key=version_key,
                )
                if is_next_version(baseline, newest_note):
                    target = newest_note
                    bare_marker_ahead = True
                else:
                    bare_version_jump = newest_note

    # 形态判读：要切的这一版是不是"只换服务端"，权威是它自己的发版说明，不是 versionName。
    server_only, reason = note_scope(repo_root, target)
    if reason == NOTE_MISSING:
        # 缺说明只在"目标还没被声明侧追平"时才拦：那一刻除了那份说明，仓库里没有任何机器
        # 可读的东西说明这一版是什么形态，顺着操作者的嘴放行 = 把装不上的版本号播出去，
        # 而按旧判据逼他 bump versionName 是同一个错的另一种写法。
        if expect and version_key(target) != version_key(declared):
            return 2, ["RELEASE-MARKER verdict=UNKNOWN token=no-release-note-for-target "
                       "target=v%s declared=v%s —— docs/releases/v%s.md 还不存在，现在没有任何"
                       "机器可读的东西说明 v%s 是「只换服务端」还是「有安装包」，所以既不放行、"
                       "也不许去把 build.gradle 的 versionName 顶上来；先把这一版的发版说明落下来"
                       "（只换服务端的那一版在标题之后、第一个小节之前补一行 %s）"
                       % (target, declared, target, target, SCOPE_SERVER_ONLY_LINE)]
    elif reason:
        return 2, ["RELEASE-MARKER verdict=UNKNOWN reason=%s —— 判据读不到就是不许" % reason]

    # 输出标签读原始 scope 值：bool 分得清"是不是只换服务端"，分不清 installer 与
    # android-only——把安卓专用版印成 installer 是对操作者说假话。缺 scope 行时
    # 原始值为 None，标签沿用缺省形态 installer（与 bool 的读法一致）。
    raw_scope, _ = note_scope_value(repo_root, target)
    scope_label = raw_scope if raw_scope is not None else SCOPE_INSTALLABLE

    if not server_only and version_key(target) != version_key(declared):
        # 有安装包的那一版：这条判据是对的，留着——装不上的包不 bump versionName，能装的必须 bump。
        return 1, ["RELEASE-MARKER verdict=FAIL token=versionname-not-bumped "
                   "expect=v%s declared=v%s —— 本版说明没带 %s，那就是要出安卓包的一版，"
                   "而三件套的声明侧还没改到这个版本：确认说明的 scope 确实是 installer 之后，"
                   "把 build.gradle 的 versionName 追平到 v%s 再核标记；如果这一版其实只换服务端，"
                   "那就在 docs/releases/v%s.md 补 scope 标记，而不是 bump 版本号"
                   % (target, declared, SCOPE_SERVER_ONLY, target, target)]

    if live_appjs is not None and (not server_only or bare_marker_ahead):
        # `--live-appjs` 是给「带 --expect 的只换服务端版」那一支用的；其余形态下装机侧
        # 根本不进判据。静默忽略它等于让操作者以为"我已经指认了装机包、这一格核过了"，
        # 而实际上那枚路径一个字节都没被读过——一个不生效的开关比没有这个开关更危险（#72）。
        return 2, ["RELEASE-MARKER verdict=UNKNOWN token=live-appjs=unused scope=%s "
                   "target=v%s bare-shape=%s —— 带了 --live-appjs，但这一版的判据不读装机侧"
                   "（只有「带 --expect 的只换服务端版」会读）：这个开关在本版不生效，"
                   "不能让它看起来像一条已经核过的判据。去掉 --live-appjs 重跑；若这一版"
                   "其实只换服务端，先按它自己的发版说明核形态"
                   % (scope_label, target,
                      "server-only-marker-ahead" if bare_marker_ahead else "none")]

    marker = marker_for(target)
    lines.append("RELEASE-MARKER declared=v%s target=v%s scope=%s marker=%s"
                 % (declared, target, scope_label, marker))
    if bare_marker_ahead:
        # 把"这一支为什么换了 target"写在输出里：裸跑抄一行的人不该自己去猜这一版是不是
        # 只换服务端的那一形态，也不该猜这一枚串是怎么来的。
        lines.append("RELEASE-MARKER token=bare-shape=server-only-marker-ahead note=v%s "
                     "declared=v%s —— 本版按最新那份说明（只换服务端）判：target 取那份说明的版本"
                     "而不是 versionName（这一版按规矩不 bump 它），所以该用的是 %r，它得在 app.js "
                     "里恰好一行、且是最新的那枚；这一格只核仓库里的文本，线上是不是已经有这一串"
                     "要用 --expect v%s 另核" % (newest_note, declared, marker, target))
    problems = []
    if bare_version_jump is not None:
        # 跳号不是"最新"就能当在途版本：app.js 里任何一枚更大的标记都能把 newest 顶上去，
        # 但裸跑只该替紧邻的下一版读形状。这里不换 target（仍按声明侧判），把该明示的动作
        # 写出来——确要发这一版，--expect 是唯一入口。
        problems.append("token=bare-shape=version-jump note=v%s declared=v%s —— 最新那份说明要的是 "
                        "v%s，比声明侧 v%s 跳过了中间的版本；裸跑只认紧邻的下一版（下一补丁 / 下一 "
                        "minor 的 .0 / 下一 major 的 .0.0），不替跳号盖章。确要发这一版就用 "
                        "--expect v%s 把目标明示出来"
                        % (bare_version_jump, declared, bare_version_jump, declared,
                           bare_version_jump))

    if server_only and not bare_marker_ahead:
        # 只换服务端的一版不 bump versionName，所以"这一枚串能不能把两侧分开"跟开发者手上
        # 那个文件有没有改过无关（#65 把 app.js 里在不在当判据，于是补了行的那一版和该补行的
        # 那一版**都**红——现网不存在绿色状态，而这一刻恰恰是标记必须存在的时刻）。真正分得开的
        # 只有装机侧那一份事实：它在线上包里 = 两侧都数得到 = 空转验收；不在 = 形状成立。
        repo_lines = count_marker_lines(app_js, marker)
        live_text, live_path, live_reason = read_live_appjs(repo_root, live_appjs)
        if live_reason:
            lines.append("RELEASE-MARKER verdict=UNKNOWN token=live-appjs=unreadable %s —— "
                         "本版说明写的是 %s，判据要读装机侧那份 app.js 才能分清「合法的未来标记」"
                         "和「两边都有的盖章」；读不到**不能**当成「里面没有这一串」——那等于在每台"
                         "没有 dist\\ 的机器（新克隆 / CI / 清过盘）上把这次事故静默放成绿灯。"
                         "把包放回来，或 --live-appjs <path> 指到真在读的那份；本工具没有跳过"
                         "这一格的开关" % (live_reason, SCOPE_SERVER_ONLY))
            return 2, lines
        live_lines = count_marker_lines(live_text, marker)
        if live_lines:
            problems.append("token=server-only-marker=already-present marker=%s live-lines=%d "
                            "repo-lines=%d —— 本版说明写的是 %s（不出新安卓包），而 %r 已经出现在"
                            "**线上那份包**（%s）里：换包预检两侧都数得到它，这正是 v0.34.1 用 "
                            "/changelog 撞上的空转验收。从仓库里删掉这一行不解决问题——线上那份里"
                            "有它，这枚串对本版就不是判据；要么版本号真的往前走一版，要么本版其实"
                            "带了前端改动（那就不是 server-only）"
                            % (marker, live_lines, repo_lines, SCOPE_SERVER_ONLY, marker, live_path))
        above = [v for _, v in found if version_key(v) > version_key(target)]
        if above:
            problems.append("token=server-only-marker=newest-above newest=v%s target=v%s —— "
                            "app.js 里已经有比这一版更新的标记（标记是累积的，v0.34.2 那版就是"
                            "两行）：版本号错位的一刻正是数行数错的一刻"
                            % (max(above, key=version_key), target))
        if not live_lines and not above:
            # 两侧形状已经分得开了，但"补行"和"已补"是发版链上两个不同的时刻，token 必须说清
            # 现在站在哪一刻——否则下一个人还是只能猜（这正是 #65 猜错的地方）。
            if repo_lines:
                lines.append("RELEASE-MARKER verdict=OK token=server-only-moment="
                             "verified-ready-to-build marker=%s repo-lines=%d live-lines=0 —— "
                             "这一行已经在仓库的 app.js 里、线上那份包里没有：暂存侧≥1 / 装机侧=0 "
                             "正是换包闸要的两侧形状，可以打本地 tag 并构建了（tag 先于构建；"
                             "构建完再跑一次不会变红）"
                             % (marker, repo_lines))
            else:
                lines.append("RELEASE-MARKER verdict=OK token=server-only-moment=add-this-line "
                             "marker=%s repo-lines=0 live-lines=0 —— 线上那份包里没有这一串、仓库的 "
                             "%s 里也还没有：把 %r 原样补成一行并提交，先打本地 tag 再构建"
                             "（换包窗口里再补就晚了）；补完再跑这里会报 "
                             "verified-ready-to-build" % (marker, APP_JS_RELPATH, marker))
        for existing in sorted({v for _, v in found}, key=version_key):
            if version_key(existing) == version_key(target):
                continue
            if collisions(marker_for(existing), marker):
                problems.append("token=marker=prefix-collision v%s <-> v%s —— "
                                "Select-String 是按子串数行的，这一版该用的那枚和 app.js 里已有的"
                                "那枚互相命中，换包预检分不清新旧两侧，等于挑了一个两边都有的假判据"
                                % (existing, target))
                break
    elif not found:
        problems.append("token=marker=absent app.js 里一枚 release-marker-vX.Y.Z 都没有，"
                        "-Marker 就没有可推导的来源；补一行 %r" % marker)
    else:
        highest = max((v for _, v in found), key=version_key)
        if version_key(highest) != version_key(target):
            direction = "落后（拿它当标记就是空转验收）" if version_key(highest) < version_key(target) \
                else "跑在声明版本前面（标记指向一个还没被声明的版本）"
            problems.append("token=marker-newest=mismatch newest=v%s target=v%s —— %s；"
                            "这一版该用的那一串是 %r" % (highest, target, direction, marker))

        hit_lines = count_marker_lines(app_js, marker)
        if hit_lines != 1:
            problems.append("token=marker-lines=count expected=1 got=%d —— -Marker 靠数行判两侧，"
                            "%r 在 app.js 里必须是恰好一行" % (hit_lines, marker))

        for position, (_, earlier) in enumerate(found):
            for _, later in found[position + 1:]:
                if version_key(earlier) == version_key(later):
                    continue
                if collisions(marker_for(earlier), marker_for(later)):
                    problems.append("token=marker=prefix-collision v%s <-> v%s —— "
                                    "Select-String 是按子串数行的，这两枚标记互相命中，"
                                    "换包预检分不清新旧两侧，等于挑了一个两边都有的假判据"
                                    % (earlier, later))
                    break
            else:
                continue
            break

    if notes:
        newest_note = max(notes, key=version_key)
        if version_key(newest_note) > version_key(target):
            # #71：这一格吃的是 `:270` 同一把尺子（`note_scope`），不是第二套读法。
            # 只换服务端的一版**本来就不 bump** build.gradle 的 versionName（实测 v0.34.1：
            # build.gradle 停在 0.34.0/60，而 docs/releases/v0.34.1.md 存在并写着只换服务端），
            # 所以发版准备把 docs/releases/v0.35.0.md 落下来的那一刻，裸跑（target=声明侧）看到
            # "说明比声明侧新"就是这一形态的**预期形状**。照老写法它从这里开始常年红——同一版
            # 说明会一直领先，直到换包把版本号追平，而这一版根本不追——而且它印的"先核
            # versionName"正是 #65/#67 禁止的动作：逼着人把一个装不上的安卓版本声明出去。
            # 注意要读的是**最高那一版说明**自己的 scope（`server_only` 那个变量是 `:270` 按
            # target 判的，裸跑时 target 还是上一版，复用它会一点都不松）。读不出结论（scope 值
            # 不认识 / 说明读不出文本）就**不豁免**，照旧红：这条豁免只在真的读到
            # `scope: server-only` 时生效，其余情形一字未改。
            newest_server_only, _ = note_scope(repo_root, newest_note)
            if not newest_server_only:
                problems.append("token=release-note=ahead docs/releases/v%s.md 比目标版本 v%s 还新 —— "
                                "说明文档跑在声明侧前面：先看这一版的 scope 行——只换服务端的那一版"
                                "在 docs/releases/v%s.md 补一行 %s（不 bump versionName）；有安装包的"
                                "那一版才把 build.gradle 的 versionName 追平到 v%s"
                                % (newest_note, target, newest_note, SCOPE_SERVER_ONLY_LINE,
                                   newest_note))

    if problems:
        lines.extend("RELEASE-MARKER verdict=FAIL " + p for p in problems)
        lines.append("RELEASE-MARKER use-this-marker=%s" % marker)
        return 1, lines
    lines.append("RELEASE-MARKER verdict=PASS —— -Marker 就是这一串，不用挑：%s" % marker)
    return 0, lines


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="derive the swap -Marker from the version being released (never hand-pick it)")
    parser.add_argument("--repo-root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parser.add_argument("--expect", default=None,
                        help="the tag about to be cut, e.g. v0.35.0; its release note's scope line "
                             "decides whether versionName must have reached it; "
                             "default = build.gradle versionName")
    parser.add_argument("--live-appjs", default=None, dest="live_appjs",
                        help="ABSOLUTE path of the INSTALLED package's app.js, used only by a "
                             "server-only release checked with --expect to prove the marker is not "
                             "already live; default = <repo-root>\\dist\\run_backend\\_internal\\app\\web\\static\\app.js. "
                             "This is an exact-path override for reading a different package, "
                             "NOT a switch that skips the check: an unreadable live copy fails "
                             "closed with rc=2, and so do a relative/empty path (it would resolve "
                             "against the CWD, which on the production machine may be the live "
                             "package itself) and an override this release's verdict would not use.")
    args = parser.parse_args(argv)
    # 相对 --repo-root 也归一化：否则缺省装机侧路径会跟着进程 CWD 漂（#72）。
    root = os.path.abspath(args.repo_root)
    rc, lines = evaluate(root, args.expect, args.live_appjs)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
