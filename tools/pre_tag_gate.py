#!/usr/bin/env python3
"""打 tag 之前的闸门：线上正在被服务的那一版，必须就是准备发版的那一版。

## 为什么这把锁存在

`docs/安装部署指南.md` 第六节写的顺序是

    CI 全绿 → 本地全量复跑 → 构建 staging → 换包上线 → 线上验收 → 打 tag → 发 Release → 播报

**"换包在前、打 tag 在后"不是洁癖**：tag 一推出去，`release-apk.yml` 立刻生成公开
Release 和固定下载链接，用户装的是**那个 tag 号**，而设备上真正跑的东西由线上
`/health` 说了算。两者一旦错位，就会出现"Release 写着 v0.29.0，服务器还在跑
v0.28.1"——事后谁也说不清用户装的是哪一版，而这恰好是最需要一条可信记录的时刻。

**这条顺序连着被违反两次**（v0.29.0、v0.33.0，两次的换包执行记录里都写了同一段
"流程没有机制"的检讨）。提醒不是机制：提醒依赖"当时那个人记得"，而人被催着发版时
最先跳过的就是最后一步验收。所以把判据写成脚本，由**发版人在生产机上敲 `git tag`
之前**跑一次——#90b 起 `release-apk.yml` 不再跑这把全量闸门（那两格在 CI 的 checkout
里结构上取不到，见下面「用法」），这道闸漏跑没有任何东西替你兜住。

## 判据为什么取 `/health` 的 build 字段

冻结包里的版本戳由构建时写入（`_internal/version.txt`），`/health` 把它原样报出来。
也就是说这个值来自**正在应答的那个进程自己的包**，不是来自 git、不是来自人的转述。
这正是错位要防的那个位置：仓库里的声明和机器上的现实，只有后者能证明"用户现在
访问到的就是这一版"。

## fail-closed

线上取不到、返回的不是 JSON、没有 build 字段——一律按**不放行**处理。
"网络抖了一下"和"服务器跑的是上一版"在证据上是同一件事：你无法证明线上是这一版，
那就别打 tag。确实要在离线环境放行，必须显式带 `--allow-unreachable`，脚本会把
这件事打印成一条 WARNING 留痕，而不是安静地放行。

这面旗的射程只有"线上（与本机）build 取不到"这一种状态：**发版说明缺失不是"取不到"**
（#75）。`docs/releases/<tag>.md` 不在树里时，带不带 `--allow-unreachable` 都红——
否则一棵连说明都没有的树也能拿到 `verdict=PASS`，而 Release 正文是空的。

## 发版物料顺序（第 5 条判据，#22）

**清单宣告在前、包落盘在后 = 不发版。** v0.34.2 收尾那次出的正是这个形状：自托管
更新通道被指向一个当时在盘上还验不出摘要的版本，宣告只能回滚。手机侧的症状不是
"温柔地留在旧版"，而是「检查更新失败」——`/v1/update/info` 在清单摘要与盘上字节
对不上时整条 502（判据 `releases._fetch_manifest` + `apk_cache.cached_file_state`）。

**运行时是 fail-closed 的，所以案发时运行时一声不吭**：它每次都正确地拒绝端出对不上
号的字节，红的是手机，而发版那一刻没有任何东西变红。缺的那一格是**发版时的顺序闸**，
所以补在这里。它问的是一个机器问题：「这份清单此刻可以宣告这一版吗？」——清单解析与
优先级照抄运行时（`$RELEASE_MANIFEST_PATH` > `data/version.json`，没有才回落打包内
种子；运行时那份存在但读不动/形状不对时**不回落**），包的位置照抄 `apk_cache`
（`$APK_CACHE_DIR` > `data/apk/<版本>.apk`），摘要用同一个 sha256 现算。

纯后端的一版（本版不发新 APK，v0.35.x 就可能是）是合法的，跳过它必须是**操作者显式
带的 `--backend-only`**，闸门绝不自己推断"清单没宣告这一版 = 大概是不发 APK 吧"——
推断就是这次事故的重演入口。选了会打印 `apk-materials=SKIPPED` 留痕。反过来它也**不
授权事故本身**：清单已经把这一版宣告出去、盘上却没有那串字节时，带了这个开关照样红。
它与说明里显式声明安卓专用（只出 APK）的版本互斥：一个说只出 APK、一个说不发 APK，
两个声明矛盾，同时出现当场拒，不静默忽略任何一面旗。

## 第 1 条判据的形态豁免（#67）

**只换服务端的一版根本不 bump `build.gradle` 的 versionName**，实测 v0.34.1：
`git show v0.34.1:android-native/app/build.gradle` 是 `versionCode 60 / versionName "0.34.0"`，
而 `docs/releases/v0.34.1.md` 第 3 行写着 `<!-- scope: server-only -->`。旧写法在这里先于
第 2 条判据红（`versionname-mismatch`），唯一的出路是 `--no-versionname-check`，而那面旗的
help 自己写明只给"一份本机 checkout 真的没有 android-native/"用（不是 CI：每次 CI checkout
都带着 `android-native/`，`release-apk.yml` 也不再跑这把闸门）。
把"这一版是什么形态"的判断权交回人的嘴 = #65/#69/#71 在另一把锁上刚修掉的同一个错误，
而同一脚本的第 5 条判据早就接受形态声明（`--backend-only` 的 help 还写着"纯后端版，
v0.35.x 就可能是"）——一把锁两种说法。

现在第 1 条判据**读这一版自己那份发版说明**：
- `scope: server-only` ⇒ 不要求 `versionName == tag`，打印 `versionname=waived-scope` 留痕，
  并且反过来核**逆命题**：`versionName` 已经等于这个 tag 时拒绝（`versionname-bumped-without-package`）——
  只换服务端的一版把 versionName 顶上去，等于对外宣布一个盘上根本不存在的可安装安卓版本，
  违反"只播最新**装得上**的那一版"（#17/#18）；
- 缺说明 / 说明读不动 / scope 值不认识 ⇒ **不豁免**，第 1 条照旧要求 `versionName == tag`，
  与改动前逐字一致（默认成 server-only 就是把这条锁静默放成绿灯）；
- 其余形态一字未改，`--no-versionname-check` 的语义仍是"一份本机 checkout 真的没有 android-native/"。

scope 的读法**不在这里重写**：直接吃 `tools/release_marker.py` 的 `note_scope`（同目录、
`!/tools/release_marker.py` 保证 CI checkout 里有；那个文件的路径检查由契约测试钉住），
否则"这一版是不是只换服务端"会长出第三份真相。`tools/gen_changelog.py` 那一处副本归 #68。

## 第 6 条判据：泄露隔离闸（这把锁上唯一没有开关的一条）

**只要任何一个还可能被推出去的 ref 能走到那个含过凭据的提交，这一版就不许被打 tag。**
被推走的是 ref，不是"当前分支"——所以"泄露提交不在 develop 的历史上"不构成放行理由：
一次 `git push --tags`、一次把旧 tag 顺手补推的 `git push fenver <name>`，都足以把那串字节
重新带回公开仓库，而那一刻没有任何东西变红。判据因此问一个世界事实：本地 tag 与分支头
这个集合里，有没有谁的祖先链上躺着 `QUARANTINED` 中的哪一个。

对一个**还在库里**的对象，三档按 `git merge-base --is-ancestor` 的**退出码**分，逐档的理由见
`_ref_reaches_quarantined`：0 = 确实到了 → 拒绝，并把 offending 的 ref 名单原样打出来（那份
名单就是"该删哪些"）；1 = 证明没到 → 这一格放行；**其余（128：ref 解析不了、目录不是仓库）
= 判不出来 → 也拒绝**。"验不出问题"在这把锁里从来不是"没问题"——#74 咬的就是把 128 当 1。

**对象不存在本身是正面证明，不是判不出来**：一个 ref 若真能走到那个提交，提交对象就必须在
库里。于是"这个提交对象不存在"与"每一个可推送 ref 都能解析成提交"两条同时成立时，没有任何
ref 能把它推出去——这正是 `git filter-repo` + `git gc` 把泄露对象清掉之后的形状，也是
`absent` 那一档放行的依据（`_commit_object_exists` + ref 可解析预检）。反过来，只要有一个
ref 解析不成提交（悬空 ref、指向 blob 的 tag、目录不是仓库），"到不了"就失去依据，仍按
`probe-undecidable` 拒绝：坏 ref 与 merge-base 的 128 都还是 fail-closed。名单里若误放了
tree/blob，`<sha>^{commit}` 的 128 **不是**"对象不存在"——不带后缀的 `cat-file -e` 会退 0
证明对象还在，这一档同样按 `probe-undecidable` 拒绝，不许借 absent 的证明放行。

这一格**没有旗子、没有环境变量、没有 warn-only 模式**，是有意的：本文件另外三面旗能做的
都只是把"取不到"降级，而"要不要放过一个含泄露的 ref"不属于任何操作者当场能授权的事。
让它变绿有两个办法：把名单里那些 ref 删掉，或者让那个对象真的从库里消失（`filter-repo` /
`gc`）并确认每个可推送 ref 都还解析得成提交。删干净之后 `QUARANTINED` 里那一项**继续留着**
（这一格要的是"没有任何 ref 能到它"，不是"那个提交还躺在库里"）；真要把它从隔离清单里摘掉，
那是改代码、过一次 review 的事，不是手边一面旗的事。

## 构建前的产源预检（`--pre-build`，#113）

包里的版本戳是构建时烘进去的，所以"包上写着 vX"与"包里的字节来自 vX 那一笔"是两件事：
在一棵脏树或一个落后于 tag 的 HEAD 上构建，产出的包照样自称 vX。打 tag 只保证那个 ref
存在，不保证**正在构建的这棵树**就是它。

    python tools/pre_tag_gate.py --expect v0.35.0 --pre-build

判据两条，都问 git 要：`git rev-parse HEAD` 必须等于 `git rev-parse v<tag>`（annotated
tag 按 `^{commit}` 剥到提交），并且 `git status --porcelain` 必须为空（含未跟踪文件）。
它只跑这一格——线上 build 与发版物料那几格在换包之后才有意义；而这一格必须在构建
**之前**跑，换包窗口里再发现已经晚了。

**没有跳过开关**：不接受与 `--allow-unreachable` / `--backend-only` / `--check-local` /
`--no-versionname-check` 合用（argparse 当场退 2），也没有"忽略脏树"之类的旗。判不出来
（不是 git 仓库、git 读不出 HEAD/状态）退 2；证明是反的（tag 不存在、HEAD 不在 tag 上、
工作树脏）退 1。

## 用法

本机（打 tag 之前，推荐连本地 8000 一起核）：

    python tools/pre_tag_gate.py --expect v0.33.1 --check-local

构建之前（打本地 tag 之后、构建 staging 之前）：

    python tools/pre_tag_gate.py --expect v0.33.1 --pre-build

CI —— **#90b 起不再由 `release-apk.yml` 跑这把全量闸门**：那一步换窄成只核本版发版说明
`docs/releases/<tag>.md` 在不在。线上 build 与物料顺序这两格 CI 判不到（#57：`/health` 是对岸
进程，`data/` 与 `version.json` 被 .gitignore 排除），**这两格只剩上面那条本机命令这一道闸**。

退出码：0 放行；1 已经证明它是反的（versionName 与 tag 不符、清单宣告跑在了落盘的包前面、
某个可推送 ref 的祖先链上躺着被隔离的提交；`--pre-build` 下则是 tag 不存在 / HEAD 不在
tag 上 / 工作树脏）；2 判据拿不到（fail-closed，含"祖先关系判不出来"、"连 ref 清单都
列不出来"与"git 读不出 HEAD/状态"）。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

# ---- 形态判读复用 `tools/release_marker.py` 的那把尺子（#67），不写第三份 scope 正则 ----
# 两个文件同在 `tools/` 下，`!/tools/release_marker.py` 保证它在 CI 那次 checkout 里
# （这条前提由 backend/tests/test_v0350_pre_tag_gate_scope_waiver.py 用 git check-ignore
# 钉住，与 test_v0331_pre_tag_gate_contract.py 对闸门自己做的事同一手法）。
# `release_marker.py` 的 argparse 全在 `main()` 内、模块级只有 `if __name__ == "__main__"`
# 守卫（实测该文件 :419/:441），import 它不会顺手解析本闸门的 argv。
# 按脚本跑时 sys.path[0] 就是 tools/，被测试用 importlib 加载时不是，所以补一句。
_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
from release_marker import (  # noqa: E402
    MarkerSourceError,
    NOTE_MISSING,
    SCOPE_ANDROID_ONLY,
    SCOPE_SERVER_ONLY,
    SCOPE_SERVER_ONLY_LINE,
    note_scope,
    note_scope_value,
)

DEFAULT_HEALTH_URL = "https://ai.fenever.xyz/health"
DEFAULT_LOCAL_HEALTH_URL = "http://127.0.0.1:8000/health"

# build.gradle 里那一行的形状由发版三件套自己钉死（见版本锁测试），这里只做宽松
# 抓取：抓不到时报错而不是猜一个，"读不到"在这把锁里永远等于不放行。
_VERSION_NAME_RE = re.compile(r'^\s*versionName\s+"([^"]+)"', re.M)

# ---- 第 5 条判据用的三格常量：与运行时**同名同义**，不是新写的一套规矩 ----
# 清单落点的环境变量口子（backend/app/core/releases.py:69 MANIFEST_ENV_VAR）。
MANIFEST_ENV_VAR = "RELEASE_MANIFEST_PATH"
# 包在盘上的落点的环境变量口子（backend/app/core/apk_cache.py:66 cache_dir）。
APK_CACHE_ENV_VAR = "APK_CACHE_DIR"
# 清单里那串摘要的形状：与 releases.py:64 `_MANIFEST_SHA_RE` 逐字相同。
# 大小写敏感：需要"再加工一下才像真的"的值不算数。
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
# 版本号形状：与 releases 的 `_VERSION_SHAPE_RE` 逐字相同。
_VERSION_SHAPE_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)*$")
# 清单里下载地址的自家域集合：与 releases.SELF_HOST_DOMAINS 是同一个集合。
# 运行时 `_manifest_ok` 对 url 的要求不止"是个地址"——必须是 https + 这两个域之一；
# 少了这一格，闸门会把一份运行时必拒的清单判成 ok（#60）。
SELF_HOST_DOMAINS = frozenset({"ai.fenever.xyz", "www.fenever.xyz"})
# 一份 APK 的体积上限：与 releases.APK_MAX_BYTES 同值。运行时把 `size` 当"必填且
# 在 (0, 上限]" 的整数，闸门也必须照同一把尺子判。
APK_MAX_BYTES = 16 * 1024 * 1024
# 清单里 `apk_name` 的前缀：与 releases.ASSET_PREFIX / `asset_names(version)[0]` 同形。
# 只写在这里一次，`asset_name()` 与运行时新名的一致性由行为差分锁钉住（#60）。
ASSET_PREFIX = "fenver-"


def normalize_version(text) -> str:
    """`v0.35` 与 `0.35` 是同一个版本：剥掉前导的 v。

    与 `releases.normalize_version` 逐字同义（#60），但这里**不 import 后端 app**：
    闸门是 `tools/` 下的独立脚本，要能在没有 backend 依赖的机器上直接跑。两边不是
    各写一套规矩，而是同一句话的两份副本——漂移由
    `backend/tests/test_v0350_release_materials_gate.py` 的行为差分锁钉住（同一份
    语料喂两边，逐值比较），改了一边不改另一边会红。
    """
    value = str(text or "").strip()
    return value[1:] if value[:1] in ("v", "V") else value


def asset_name(version: str) -> str:
    """这一版在清单里该写的 `apk_name`：`fenver-<version>.apk`。

    与 `releases.asset_names(version)[0]` 同形（运行时也只认新名做宣告；旧名只用于
    读历史发布）。前缀只在 `ASSET_PREFIX` 写一次，漂移由差分锁钉住。
    """
    return ASSET_PREFIX + version + ".apk"


def _is_self_hosted_url(url) -> bool:
    """这个地址是不是我们自家域名上的 https 出口（与 releases._is_self_hosted_url 同义）。"""
    if not isinstance(url, str) or not url:
        return False
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and parts.hostname in SELF_HOST_DOMAINS


def runtime_manifest_path(repo_root: str) -> str:
    """宣告侧那一份：$RELEASE_MANIFEST_PATH > <repo_root>/data/version.json。

    与 `releases.runtime_manifest_path` 同一套优先级。**这一份就是"告诉所有手机有新
    版了"那句公开宣告**，闸门只读它，一个字都不写。
    """
    override = os.getenv(MANIFEST_ENV_VAR, "").strip()
    if override:
        return os.path.abspath(override)
    return os.path.join(repo_root, "data", "version.json")


def seed_manifest_path(repo_root: str) -> str:
    """打包内种子的落点（`releases.seed_manifest_path` 的非 frozen 那一支）。"""
    return os.path.normpath(os.path.join(repo_root, "backend", "app", "web",
                                         "site", "version.json"))


def package_path_for(repo_root: str, version: str) -> str:
    """这一版在盘上的字节：$APK_CACHE_DIR > <repo_root>/data/apk，文件名 `<版本>.apk`。

    落点与 `apk_cache.path_for` 同源，**版本形状比它严**，这是有意为之（#60）：
    `apk_cache.path_for` 认 `0.35.0-beta` 这种宽形状并肯拼出路径，而清单形状关用的是
    `releases._VERSION_SHAPE_RE`（`_VERSION_SHAPE_RE` 逐字相同的一条），`0.35.0-beta`
    在那里就已被判死。若这一层改按 apk_cache 的宽形状拼，就会出现"清单根本宣告不了的
    版本，闸门却在盘上替它验包"的第二真相——所以这里只认清单认的版本，其余回空串
    （调用方按"没有可用的包"处理）。这条严格性由
    `test_the_version_shape_is_deliberately_stricter_than_apk_cache` 钉住。
    """
    if not _VERSION_SHAPE_RE.match(version or ""):
        return ""
    cache = os.getenv(APK_CACHE_ENV_VAR, "").strip() or os.path.join(repo_root, "data", "apk")
    return os.path.join(os.path.abspath(cache), version + ".apk")


def _read_json_object(path: str):
    """读一份清单 JSON；读不动/不是合法 JSON/不是对象 一律回 (None, 理由)。不抛。"""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(64 * 1024)
    except OSError as e:
        return None, "读不动（%s）" % type(e).__name__
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, "不是合法 JSON"
    if not isinstance(data, dict):
        return None, "顶层不是一个对象"
    return data, ""


def load_announcement(repo_root: str):
    """按运行时的优先级取一份**已过形状关**的清单，返回 (清单 | None, 理由, 用了哪一份)。

    优先级与 `releases.load_manifest` 逐字对齐：运行时那份存在就用它；运行时那份存在
    但读不动/形状不对时**不回落种子**——悄悄换回种子等于用一个旧版本冒充"最新"，
    而那正是本条判据要防的方向。都不存在时才算"宣告侧拿不到"。
    """
    runtime = runtime_manifest_path(repo_root)
    if os.path.isfile(runtime):
        data, why = _read_json_object(runtime)
        if data is None:
            return None, "运行时清单读不出来：%s" % why, runtime
        ok, why = _announcement_shape(data)
        if not ok:
            return None, "运行时清单形状不对：%s" % why, runtime
        return data, "", runtime
    seed = seed_manifest_path(repo_root)
    if os.path.isfile(seed):
        data, why = _read_json_object(seed)
        if data is None:
            return None, "种子清单读不出来：%s" % why, seed
        ok, why = _announcement_shape(data)
        if not ok:
            return None, "种子清单形状不对：%s" % why, seed
        return data, "", seed
    return None, "运行时清单与打包内种子都不存在", runtime


def _announcement_shape(data: dict):
    """形状关：与 `releases._manifest_ok` 的必需几格逐格对齐。

    必需格是 version / apk_name / sha256 / **size / url**（#60）。size 与 url 不是
    "运行时自己会把关、这里不必重复"的旁证：运行时 `_manifest_ok` 对它们逐字判死，
    清单过了这一关、运行时却因 `size`/`url` 502，正是这道顺序闸唯一不能有的形状——
    它会打印 `apk-materials=ok`，然后手机侧「检查更新失败」。

    这里刻意不 import 后端 app（闸门要在没有 backend 依赖的机器上独立跑），所以是
    `releases._manifest_ok` 的一份**逐格副本**；两份用同一份语料喂的行为差分锁在
    `backend/tests/test_v0350_release_materials_gate.py`，改了一边不改另一边会红。
    """
    version = normalize_version(data.get("version"))
    if not version or not _VERSION_SHAPE_RE.match(version):
        return False, "version 不是一个版本号：%r" % (data.get("version"),)
    sha = data.get("sha256")
    if not isinstance(sha, str) or not _SHA_RE.match(sha):
        return False, "sha256 不是 64 位小写十六进制"
    want_name = asset_name(version)          # 与 releases.asset_names(version)[0] 同形
    if data.get("apk_name") != want_name:
        return False, "apk_name 与 version 对不上：%r（应为 %r）" % (data.get("apk_name"), want_name)
    size = data.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0 or size > APK_MAX_BYTES:
        return False, "size 不像一个 APK：%r" % (data.get("size"),)
    url = data.get("url")
    if not _is_self_hosted_url(url):
        return False, "url 不是我们自家域名上的 https 地址：%r" % (data.get("url"),)
    return True, ""


def sha256_of(path: str) -> str:
    """流式算这串字节的 sha256；读不动回空串（读不动＝验不了＝不放行）。"""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(256 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def check_announcement_materials(repo_root: str, expect_version: str):
    """**这份清单此刻可以宣告 `expect_version` 这一版吗？** 返回 (可以, 记号, 说明)。

    顺序是"包先落盘并验过摘要，清单才许宣告这一版"，所以判据按这个方向问：

    1. 宣告侧拿不到（没有清单 / 读不动 / 形状不对）→ `manifest-unreadable`：证明不了
       清单宣告的是哪一版，就不许打 tag（与"线上取不到"同一格 fail-closed）；
    2. 清单宣告的版本 ≠ 本次 tag → `manifest-version-mismatch`：这一版的宣告还没落地
       （要么忘了改清单，要么这本来就是纯后端版）。**后者必须由操作者显式说**
       （`--backend-only`），闸门不推断；
    3. 清单宣告了这一版，但盘上没有那串字节 → `package-missing`；
    4. 盘上有，但现算的摘要与清单写的那串对不上 → `package-digest-mismatch`
       （与 `apk_cache.cached_file_state` 同一格判据，两边都只报前 8 位，不整串外泄）。

    全过才回 (True, "ok", ...)。**这个函数只读不写**：它不改清单、不隔离包、不动盘上
    任何东西——它要验的正是"别人改之前东西齐不齐"。
    """
    want = normalize_version(expect_version)
    data, why, path = load_announcement(repo_root)
    if data is None:
        return False, "manifest-unreadable", "%s（%s）" % (why, path)
    announced = normalize_version(data.get("version"))
    if announced != want:
        return False, "manifest-version-mismatch", (
            "清单 %s 宣告的是 %s，本次 tag 是 %s —— 这一版的宣告还没落地；"
            "本版确实不发新 APK 就显式带 --backend-only" % (path, announced, want))
    sha = str(data.get("sha256") or "")
    apk = package_path_for(repo_root, announced)
    if not apk:
        return False, "package-missing", "版本号形状不认识，拼不出磁盘路径：%r" % (announced,)
    if not os.path.isfile(apk):
        return False, "package-missing", "清单已宣告 %s，但盘上没有那串字节（%s）" % (announced, apk)
    actual = sha256_of(apk)
    if not actual:
        return False, "package-missing", "盘上有那份字节但读不动，摘要验不出来（%s）" % apk
    if actual != sha:
        return False, "package-digest-mismatch", (
            "清单摘要与盘上字节不符（盘上 %s…≠清单 %s…，%s）"
            % (actual[:8], sha[:8], apk))
    return True, "ok", ("清单 %s 宣告 %s，包 %s 在盘上且摘要对得上（sha256 %s…）"
                        % (path, announced, apk, actual[:12]))


# ---- 第 6 条判据的隔离清单：含过公开不了的凭据、因而绝不能再被推出去的提交。
# 元组是为了"再加一个"是改一行数据、不是加一面旗。每一项必须是完整 40 位十六进制：
# 缩写既能撞上歧义、也让人分不清"解析不了"和"证明没有"，而这一格判的就正是这两者的区别。
QUARANTINED = ("c97296a917bcd98421e4d167802fa9216e046c78",)


def _git_lines(repo_root: str, args, timeout: float = 30):
    """跑一条只读 git 命令，带回 (stdout 的行 | None, 退出码或错误说明)。不写任何东西。"""
    try:
        out = subprocess.run(["git", "-C", repo_root] + list(args),
                             capture_output=True, text=True, timeout=timeout)
    except Exception as exc:
        return None, "%s:%s" % (type(exc).__name__, exc)
    if out.returncode != 0:
        err = (out.stderr or "").strip().replace("\n", " ")
        return None, "rc=%d%s" % (out.returncode, (" %s" % err[:180] if err else ""))
    return [ln.strip() for ln in (out.stdout or "").splitlines() if ln.strip()], "ok"


def _git_probe(repo_root: str, args, timeout: float = 30):
    """跑一条只读 git，带回 (stdout.strip(), 退出码 | None, stderr 摘要)。

    产源预检要分 `rev-parse --verify` 的 0/1/128 三档（`_git_lines` 把它们折成
    "有/没有"），所以这里单独留一份不折的返回值。
    """
    try:
        out = subprocess.run(["git", "-C", repo_root] + list(args),
                             capture_output=True, text=True, timeout=timeout)
    except Exception as exc:
        return None, None, "%s:%s" % (type(exc).__name__, exc)
    err = (out.stderr or "").strip().replace("\n", " ")
    return (out.stdout or "").strip(), out.returncode, err[:180]


def check_build_provenance(repo_root: str, tag: str):
    """**这棵树是不是就是要打 tag 的那一笔？** 回 (可以, 记号, 说明)。

    构建只把 `version.txt` 里的版本号烘进包里，它不会去问 git"这段字节来自哪一笔"。
    于是脏树、或 HEAD 停在 tag 之前的提交上时，包照样自称 `tag`——版本号是真的，内容
    不是。判据因此只问两个世界事实：

    1. `git rev-parse HEAD` == `git rev-parse v<tag>^{commit}`（`^{commit}` 让 annotated
       tag 也剥到提交；`--verify --quiet` 的 1 与 128 必须分开：前者是"没有这个 tag"，
       后者是"这份目录答不上来"，后者属于判不出来）；
    2. `git status --porcelain` 为空——**含未跟踪文件**：PyInstaller 会把树里的东西收进
       包，一个没提交的新文件同样会变成"包里有、tag 里没有"的字节。

    这一格**没有开关**，也没有降级档：脏树不是"取不到"，它就是反的。
    """
    head, rc, err = _git_probe(repo_root, ["rev-parse", "--verify", "HEAD^{commit}"])
    if rc != 0 or not head:
        return False, "git-unreadable", (
            "git 读不出 HEAD（rc=%s%s，%s）——判不出这棵树是哪一笔，就不许构建"
            % (rc, (" %s" % err if err else ""), repo_root))

    tag_sha, rc, err = _git_probe(repo_root, ["rev-parse", "--verify", "--quiet",
                                              "refs/tags/%s^{commit}" % tag])
    if rc == 1 or (rc == 0 and not tag_sha):
        return False, "tag-missing", (
            "本地没有 %s 这个 tag（%s）——tag 必须先于构建存在，先打 tag（见 AGENTS.md §5）"
            % (tag, repo_root))
    if rc != 0:
        return False, "git-unreadable", (
            "git 解析不了 %s（rc=%s%s）——判不出来就不许构建" % (tag, rc, (" %s" % err if err else "")))

    if head != tag_sha:
        return False, "head-not-at-tag", (
            "HEAD %s… 不是 %s（%s…）指向的提交——现在构建出的包会把 HEAD 上的字节烘进去，"
            "却顶着 %s 的版本号。先把工作区切到/对齐到 tag 那一笔" % (head[:12], tag, tag_sha[:12], tag))

    dirty, rc, err = _git_probe(repo_root, ["status", "--porcelain"])
    if rc != 0 or dirty is None:
        return False, "git-unreadable", (
            "git 读不出工作树状态（rc=%s%s）——判不出树干不干净，就不许构建"
            % (rc, (" %s" % err if err else "")))
    if dirty:
        entries = dirty.splitlines()
        shown = " / ".join(entries[:10])
        more = "" if len(entries) <= 10 else " …另有 %d 条" % (len(entries) - 10)
        return False, "tree-dirty", (
            "%d 处改动没提交：%s%s —— 构建会把这些字节收进包里，而包上写着 %s"
            % (len(entries), shown, more, tag))

    return True, "ok", "HEAD %s… == %s（%s…），工作树干净" % (head[:12], tag, tag_sha[:12])


def pushable_refs(repo_root: str):
    """这一次可能被封存出去的 ref 集合：**所有本地 tag + 所有分支头**。

    不看远端已经有哪些——"对岸已经脏了"不是本地继续推脏东西的理由；也不看当前分支——
    `git push --tags` 压根不看当前分支。仓库目录同时是生产机，这一集合里只要有一个还
    能走到被隔离的提交，把它推出去就是一次按键的事，所以这一格必须在封版之前问。
    """
    lines, why = _git_lines(repo_root, ["for-each-ref", "--format=%(refname)",
                                        "refs/tags", "refs/heads"])
    if lines is None:
        return None, why
    return lines, "ok"


def _ref_reaches_quarantined(repo_root: str, commit: str, ref: str):
    """这个 ref 的祖先链里有没有那个提交？回三档之一：`reaches` / `clean` / `undecidable`。

    **退出码的三档必须分开对待**，这是本条判据的全部难点：`merge-base --is-ancestor` 用
    0 表示"是祖先"、用 1 表示"不是祖先"，而 128 是完全另一回事——被隔离的那个对象不在这
    份 checkout 里、目录不是 git 仓库、ref 名字解析不了，全都落在 128 上。把 128 读成 1
    （"没验出问题"＝"没问题"）就是 fail-open，所以这里只承认 0 与 1，其余一律 undecidable。
    """
    try:
        out = subprocess.run(["git", "-C", repo_root, "merge-base", "--is-ancestor",
                              commit, ref], capture_output=True, text=True, timeout=30)
    except Exception as exc:
        return "undecidable", "probe-error:%s" % type(exc).__name__
    if out.returncode == 0:
        return "reaches", ""
    if out.returncode == 1:
        return "clean", ""
    err = (out.stderr or "").strip().replace("\n", " ")
    return "undecidable", "rc=%d%s" % (out.returncode, (" %s" % err[:180] if err else ""))


def _commit_object_exists(repo_root: str, commit: str):
    """这个提交对象在不在库里？回 `present` / `absent` / `undecidable` 三档 + 说明。

    `git cat-file -e <commit>^{commit}` 的 rc=0 是"在"；非零只是"没找到"，而 git 把
    「对象不存在」「对象在但不是提交（tree/blob）」「目录不是仓库」都折进 128，所以这个
    负数**不能单独当结论**。rc=1/128 时再不带后缀问一次 `cat-file -e <commit>`：退 0 说明
    对象其实在库里，只是 `QUARANTINED` 里放错了类型——"对象缺失"的前提不成立，按
    `undecidable` 处理，不许当成 `absent` 去借 ref 可解析预检放行。两次都非零才是
    `absent` 候选，交给 `_all_refs_resolve_to_commits` 把"没有"变成正面证明：每个可推送
    ref 都能解析成提交时，没有 ref 能指向一个不存在的对象。超时 / 起不来 git / 其它退出码
    ⇒ `undecidable`，不许吞成 `absent`。
    """
    _out, rc, err = _git_probe(repo_root, ["cat-file", "-e", "%s^{commit}" % commit])
    if rc == 0:
        return "present", "ok"
    if rc in (1, 128):
        # `^{commit}` 的 128 同时罩着"对象不存在"和"对象在、但不是提交"。若名单里误放
        # tree/blob，只问带后缀这一条就会把它读成 absent，叠上"全 ref 可解析"就是假 PASS。
        _out2, rc2, err2 = _git_probe(repo_root, ["cat-file", "-e", commit])
        if rc2 == 0:
            return "undecidable", (
                "对象存在但不是提交（cat-file -e %s 退 0，带 ^{commit} 退 %d）"
                % (commit[:12], rc))
        if rc2 in (1, 128):
            return "absent", "rc=%d%s" % (rc, (" %s" % err if err else ""))
        return "undecidable", "cat-file -e rc=%s%s" % (
            "?" if rc2 is None else rc2, (" %s" % err2 if err2 else ""))
    return "undecidable", "rc=%s%s" % (
        "?" if rc is None else rc, (" %s" % err if err else ""))


def _all_refs_resolve_to_commits(repo_root: str, refs):
    """每个可推送 ref 都解析得成一个提交吗？回 (可以, 说明)。

    这是"对象不存在"能放行的另一半证明：一个 ref 若真能走到那个提交，这个 ref 自己就
    必须解析得成一个提交。任何一个解析不了（悬空 ref、指向 blob/tree 的 tag、目录不是
    仓库），"无法到达它"就失去依据——按判不出来处理，不放行。
    """
    broken = []
    for ref in refs:
        _out, rc, err = _git_probe(repo_root, ["rev-parse", "--verify", "--quiet",
                                               "%s^{commit}" % ref])
        if rc != 0 or not _out:
            broken.append("%s（rc=%s%s）" % (
                ref, "?" if rc is None else rc, (" %s" % err if err else "")))
    if broken:
        return False, "；".join(broken)
    return True, ""


def previous_server_tag(repo_root: str, tag: str):
    """在本 tag 之前、同一命名空间里最近的那枚服务端 tag。

    #291（2026-11-26 收口）：判「上一版还在不在」必须先认准「上一版是谁」。
    命名空间口径与 tools/release_marker.py 同源：只认 v<数字>.<数字>.<数字>，安卓线与
    site-only 那几枚都在同一个 tag 列表里，靠版本号比大小分先后。

    回 (tag 或 None, 说明)。判不出来回 None 并带原因——调用方按 fail-closed 处理。
    """
    out, rc, err = _git_probe(repo_root, ["tag", "--list", "v*"])
    if rc != 0 or out is None:
        return None, "git-unreadable rc=%s %s" % (rc, err or "")
    pattern = re.compile(r"^v(\d+\.\d+\.\d+)$")
    candidates = []
    for name in out.splitlines():
        name = name.strip()
        m = pattern.match(name)
        if not m or name == tag:
            continue
        candidates.append((tuple(int(x) for x in m.group(1).split(".")), name))
    if not candidates:
        return None, "no-previous-tag"
    mine = pattern.match(tag)
    if not mine:
        return None, "tag-not-in-server-namespace"
    mykey = tuple(int(x) for x in mine.group(1).split("."))
    older = [c for c in candidates if c[0] < mykey]
    if not older:
        return None, "no-previous-tag"
    return max(older)[1], "ok"


def check_previous_version_survives(repo_root: str, tag: str):
    """**上一版服务端拥有的内容，必须仍然在这棵树里。** 回 (可以, 记号, 说明)。

    #291（2026-11-26 收口）：发版闸门过去只问三件事——HEAD 是不是 tag 那一笔、发版说明
    在不在、线上自报的 build 是不是这一版。它**不问**一件同样致命的事：「上一版的东西还在
    不在」。

    现场是三枚 site-only tag（v0.38.2/.3/.4）不是 v0.39.0 的祖先：那三版改的是官网，后来
    从别的分支重开了主线，官网那批改动没有并回来。tag 都在、Release 都在、线上也确实跑过
    ——直到某一次发版才发现那些页面内容在新树里已经没有了。闸门全程绿，因为没有任何一格
    在看「比起上一版，我们丢了什么」。

    判据取「上一版 tag 的文件清单」与「本树的文件清单」之差：上一版有、本树没有的路径就
    报出来。比文件清单而不是比每行内容：这一格要抓的是「整块内容被弄丢」，不是代码评审；
    逐行比会让任何正常改动都红，等于把闸门训成背景噪音（v0.37.5 连续七版红在同一格就是
    那个教训）。文件级正是「丢了 vs 改了」的分界线。

    判不出来（git 读不了、tag 解析不了）一律 False 并走 code=2，与「线上取不到」同档——
    不许把「我不知道」说成「没问题」。
    """
    prev, why = previous_server_tag(repo_root, tag)
    if prev is None:
        if why == "no-previous-tag":
            return True, "no-previous-tag", "本 tag 之前没有服务端 tag，这一格无对照"
        if why.startswith("git-unreadable"):
            # 不是 git 仓库 / git 起不来：这一格**无法对照**。这不是 fail-open——
            # 「这棵树能不能被证明就是 tag 那一笔」由第 1 关 check_build_provenance 负责，
            # 那里 git 读不出来会当场红。本格只判「比起上一版我们丢了什么」，没有对照物
            # 就没有结论。测试夹具用的正是这种假树（tmp_path + 手写文件、没有 .git），
            # 把这种情形全判红等于让这一格去抢第 1 关的活，且会让六条老用例集体误红。
            return True, "no-comparison", (
                "此处不是 git 仓库，这一格无对照（这棵树是不是 tag 那一笔由第 1 关判）")
        return False, "undecidable:" + why, "判不出上一版是哪个 tag（%s）" % why

    prev_files, rc, err = _git_probe(repo_root, ["ls-tree", "-r", "--name-only", prev])
    if rc != 0 or prev_files is None:
        return False, "undecidable:ls-tree", "读不出 %s 的文件清单（rc=%s %s）" % (prev, rc, err or "")
    # 对照物是**要发的这一版 tag**，不是 HEAD：问的是「上一版的内容还在不在这一版里」。
    # 用 HEAD 会把「拿一个历史 tag 来跑这道闸门」的场合（老契约测试就是那样）读成
    # 「历史 tag 丢了几十份文件」——那量的是今天的树，不是那一版之间的差，判据就跑偏了。
    # 真实发版时两者本就相等（第 1 关 check_build_provenance 强制 HEAD == tag）。
    tag_files, rc, err = _git_probe(repo_root, ["ls-tree", "-r", "--name-only",
                                             "%s^{commit}" % tag])
    if rc != 0 or tag_files is None:
        return False, "undecidable:ls-tree-tag", (
            "读不出 %s 的文件清单（rc=%s %s）" % (tag, rc, err or ""))

    have = {ln for ln in tag_files.splitlines() if ln.strip()}
    lost = sorted(ln for ln in prev_files.splitlines() if ln.strip() and ln not in have)
    if not lost:
        return True, "ok", "上一版 %s 的 %d 份文件都还在 %s 里" % (prev, len(have), tag)

    sample = "、".join(lost[:6]) + ("…" if len(lost) > 6 else "")
    return False, "content-lost", (
        "上一版 %s 有 %d 份文件在本树里找不到了：%s。"
        "要么把它们并回来，要么在发版说明里点名撤掉并入白名单——"
        "「上一版有、这一版没有却没人说」正是 #291 那次真实丢内容的形状" % (prev, len(lost), sample))

def check_leak_quarantine(repo_root: str):
    """**有没有任何一个还能被推出去的 ref 能走到被隔离的提交？** 回 (可以, 记号, 说明)。

    形状照 `check_announcement_materials`（布尔 + token + 给人看的说明），退出码分档照
    本文件既有规矩：证明它是反的＝1，判不出来＝2。

    - `ref-reaches-quarantined`：名单里的 ref 一个都不许留下——说明里就是那份"该删哪些"，
      不需要人再数一遍；
    - `probe-undecidable`：某个 ref 的祖先关系判不出来，或者对象不存在却有 ref 解析不成
      提交，或者名单里那一项在库里**不是提交**（误放的 tree/blob——`^{commit}` 的 128 会
      把它伪装成"对象不存在"）。**判不出来就不是干净**，不放行；
    - `refs-unenumerable`：连 ref 清单都列不出来（这个目录到底是不是仓库都答不上来），
      那就没有一条判据谈得上"通过"；清单列出来了却是**空的**（既无 tag 也无分支头）
      也在这一档——没扫过任何 ref 的绿灯同样是"通过"这两个字没有依据。

    对象还在时逐个 ref 一次 `merge-base`，对象已被 `filter-repo`/`gc` 清掉时逐个 ref 一次
    `rev-parse`——都是 O(refs) 次 git 调用，一次发版只跑一遍，慢不是问题，漏才是。只读，
    一个字节都不写。
    """
    refs, why = pushable_refs(repo_root)
    if refs is None:
        return False, "refs-unenumerable", "列不出可推送的 ref 清单：%s（%s）" % (why, repo_root)
    if not refs:
        # 一个 ref 都没列到＝一个都没扫到，而这一格的绿灯说的是"扫过的都干净"。
        # 空清单给不出这个证明，所以和"列不出来"同一档处理：判不出来，不放行。
        return False, "refs-unenumerable", (
            "这份仓库里既没有本地 tag 也没有分支头（%s）——没有任何可推送的 ref 被扫过，"
            "'没有一个能走到被隔离的提交'这句话就没有依据" % repo_root)
    offenders, offender_commits = [], []
    present_clean, absent, undecidable = [], [], []
    for commit in QUARANTINED:
        state, state_detail = _commit_object_exists(repo_root, commit)
        if state == "undecidable":
            undecidable.append("对象探测 %s…：%s" % (commit[:12], state_detail))
            continue
        if state == "absent":
            # 对象不存在本身还不足以放行：先证明没有任何 ref 可能指向它。
            resolvable, refs_detail = _all_refs_resolve_to_commits(repo_root, refs)
            if not resolvable:
                undecidable.append(
                    "%s… 对象不存在，但有 ref 解析不成提交：%s" % (commit[:12], refs_detail))
                continue
            absent.append(commit)
            continue
        commit_clean = True
        for ref in refs:
            verdict, detail = _ref_reaches_quarantined(repo_root, commit, ref)
            if verdict == "reaches":
                commit_clean = False
                if ref not in offenders:
                    offenders.append(ref)
                if commit not in offender_commits:
                    offender_commits.append(commit)
            elif verdict == "undecidable":
                commit_clean = False
                note = "%s / %s…：%s" % (ref, commit[:12], detail)
                if note not in undecidable:
                    undecidable.append(note)
        if commit_clean:
            present_clean.append(commit)
    if offenders:
        # 名单本身就是"该删哪些"，所以逐个列全、不缩写、不计数了事：看一眼就能照着删。
        return False, "ref-reaches-quarantined", (
            "%d 个可推送 ref 能走到被隔离的提交（%s）：%s —— 只要它们还在本地，一次 push "
            "就把那个提交重新带回公开仓库；按名单删干净（删 ref 不删对象，删完这条自己会绿）"
            % (len(offenders), "、".join("%s…" % c[:12] for c in offender_commits),
               " ".join(offenders)))
    if undecidable:
        return False, "probe-undecidable", (
            "%d 处判不出来：%s —— 判不出来不等于干净，不放行"
            % (len(undecidable), "；".join(undecidable)))
    summary = []
    if present_clean:
        summary.append(
            "%d 个可推送 ref（tag + 分支头）逐个核过，没有一个能走到仍在库里的被隔离提交（%s）"
            % (len(refs), "、".join("%s…" % c[:12] for c in present_clean)))
    if absent:
        summary.append(
            "object-absent：被隔离提交 %s… 对象不存在，且 %d 个可推送 ref（tag + 分支头）"
            "均可解析成提交，无法到达它"
            % ("、".join(c[:12] for c in absent), len(refs)))
    return True, "ok", "；".join(summary)


def _fail(msg: str, code: int = 1) -> "int":
    print("PRETAG verdict=BLOCK reason=%s" % msg)
    return code


def fetch_build(url: str, timeout: float):
    """取回这一台机器自报的 build 戳。返回 (build 或 None, 说明).

    把"取不到"的**原因**带出来是刻意的：闸门红的时候，运维要知道红在网络上还是红在
    版本上——这两种红的处置完全不同（前者等一等重跑，后者说明根本没换包）。
    """
    req = urllib.request.Request(url, headers={"User-Agent": "fenver-pre-tag-gate/1"})
    try:
        # #326（2026-11-25 收口）：不用默认 opener。
        #
        # 默认 opener 在 Windows 上会装一个读「环境变量 + 注册表 Internet Settings」的
        # ProxyHandler——谁能改 HKCU 下那组键，谁就能把这把闸门读到的 build 串改道到一个
        # 自己复述的假 /health 上，闸门随后「放行」一个根本没换过的包。
        # ProxyHandler({}) 的空 dict 才是「不走任何代理」；ProxyHandler() 不给实参反而会
        # 触发 getproxies()，是同一个坑的另一面。
        #
        # TLS 行为刻意不变：这里不传 context，与原来 urlopen 的默认上下文同源。
        # 钉 cafile/capath 被明令禁止（裁决 R1：本机信任根 209→147，拆 TLS 的那张根证书
        # 消失，模型/搜索/取包全 CERTIFICATE_VERIFY_FAILED）。本次只砍代理读取。
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return None, "http-%s" % exc.code
    except (urllib.error.URLError, OSError) as exc:
        return None, "unreachable:%s" % type(exc).__name__
    if status != 200:
        return None, "http-%s" % status
    try:
        data = json.loads(body)
    except ValueError:
        return None, "not-json"
    if not isinstance(data, dict):
        return None, "json-not-object"
    build = data.get("build")
    if not build:
        # v0.33 起 /health 不再回显 provider 标签与模型名（那是信息泄漏面），
        # 但 build 字段是**故意保留**的：它就是"线上跑的是哪一版"的唯一自证。
        # 哪天有人把它也删了，这把锁必须当场红，而不是安静地退化成"200 就是好的"。
        return None, "no-build-field"
    return str(build).strip(), "ok"


def declared_version_name(repo_root: str):
    """从 android-native/app/build.gradle 读 versionName（发版三件套的声明侧）。"""
    path = os.path.join(repo_root, "android-native", "app", "build.gradle")
    if not os.path.isfile(path):
        return None, "gradle-missing"
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        return None, "gradle-unreadable:%s" % exc.__class__.__name__
    m = _VERSION_NAME_RE.search(text)
    if not m:
        return None, "gradle-no-versionName"
    return m.group(1).strip(), "ok"


def release_note_exists(repo_root: str, tag: str) -> bool:
    """`docs/releases/<tag>.md` 必须在——发版说明与 tag 一起走，事后靠它对账。"""
    return os.path.isfile(os.path.join(repo_root, "docs", "releases", "%s.md" % tag))


def note_declares_server_only(repo_root: str, tag: str):
    """**要切的这一版**自己声明的是不是"只换服务端"？返回 (是不是, 读不出的理由)。

    权威是 `docs/releases/<tag>.md` 的 scope 行，读法是 `tools/release_marker.py:note_scope`
    那**一把**尺子（#67：同一句判据在 `gen_changelog.py` 和 `release_marker.py` 里已经有两份
    副本，这里不再抄第三份）。

    fail-closed 的方向必须钉死：**只有真的读到 `scope: server-only` 才回 True**。缺说明
    （`NOTE_MISSING`）、说明读不动、scope 值不认识——一律回 False，也就是"不豁免"，第 1 条
    判据照旧要求 `versionName == tag`，与改动前逐字一致。默认成 server-only 等于把这把发版
    闸门在任何一份坏掉的说明面前静默放成绿灯，而那正是它被写出来要拦的时刻。
    """
    try:
        return note_scope(repo_root, normalize_version(tag))
    except MarkerSourceError as exc:
        # 版本号形状不认识之类：读不出形态 = 不豁免（第 1 条照旧核），不退 2、不放行。
        return False, "release-note-scope-error:%s" % exc


def git_branch(repo_root: str) -> str:
    try:
        out = subprocess.run(["git", "-C", repo_root, "rev-parse", "--abbrev-ref", "HEAD"],
                             capture_output=True, text=True, timeout=20)
    except Exception:
        return "unknown"
    return (out.stdout or "").strip() or "unknown"


def check_v042_candidate_materials(root: str, runtime: bool):
    """Read-only v0.42 revision guard; same versionName does not prove same APK.

    No retired code77/code78/code79/code80 pin or manifest fallback. The new artifact's independently verified
    run/head/pin and genuinely signed seed must be present before production
    build; after deployment the runtime announcement must name those bytes too.
    """
    from pathlib import Path
    try:
        from promote_v042_candidate import (
            load_candidate_materials, require_seed_binding,
            verify_candidate_source, verify_signature,
        )
        pin, _seed = load_candidate_materials(Path(root))
        verify_candidate_source(Path(root))
        if runtime:
            manifest, why, path = load_announcement(root)
            if manifest is None:
                return False, "runtime manifest unavailable: " + why
            require_seed_binding(pin, manifest)
            verify_signature(manifest)
        return True, "verified code81 candidate binding"
    except (ImportError, OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def check_v043_candidate_materials(root: str, runtime: bool):
    """Require the independently recorded exact 0.43 candidate, without waivers."""
    from pathlib import Path
    try:
        from promote_v043_candidate import (
            load_candidate_materials, require_seed_binding, verify_candidate_source,
        )
        pin, _seed = load_candidate_materials(Path(root))
        verify_candidate_source(pin, Path(root))
        if runtime:
            manifest, why, path = load_announcement(root)
            if manifest is None:
                return False, "runtime manifest unavailable: " + why
            require_seed_binding(pin, manifest)
        return True, "verified code83 candidate binding"
    except (ImportError, OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="block tagging unless the LIVE build is the target version")
    ap.add_argument("--expect", required=True,
                    help="the tag about to be pushed, exactly as it will appear, e.g. v0.33.1")
    ap.add_argument("--health-url", default=DEFAULT_HEALTH_URL)
    ap.add_argument("--check-local", action="store_true",
                    help="also assert the machine doing the swap reports the same build "
                         "(本机 127.0.0.1:8000)：证明换上去的就是这一版，而不只是隧道对面有东西应答")
    ap.add_argument("--local-health-url", default=DEFAULT_LOCAL_HEALTH_URL)
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--no-versionname-check", action="store_true",
                    help="skip the build.gradle comparison (release-apk.yml has its own tag/versionName "
                         "step; use this only in a local checkout that genuinely lacks android-native/)")
    ap.add_argument("--allow-unreachable", action="store_true",
                    help="downgrade 'cannot read the live verdict' to a WARNING. Off by "
                         "default and should stay off: not-proven means do-not-tag. 只降级"
                         "线上/本机 build 的『取不到』，不降级发版说明缺失（#75）。")
    ap.add_argument("--pre-build", action="store_true",
                    help="构建之前的产源预检（#113）：HEAD 必须正好是本地 tag v<expect> 指向的"
                         "提交、工作树必须干净；只跑这一格（线上与发版物料那几格在换包之后才"
                         "有意义），且没有跳过开关。")
    ap.add_argument("--backend-only", action="store_true",
                    help="本版不发新 APK（纯后端版，v0.35.x 就可能是）：显式跳过第 5 条"
                         "发版物料顺序闸中『清单没宣告这一版』那一格。闸门**不会自己推断**"
                         "这件事，只会拒绝；只有带上这个开关才跳过，并且会打印 SKIPPED 留痕。"
                         "清单已经把这一版宣告出去的时候它不作保——那正是要拦的形状。"
                         "它不影响前面四条判据，也不影响 --allow-unreachable 的边界。"
                         "与说明里显式声明安卓专用（只出 APK）的版本互斥：两者同时出现当场拒。")
    args = ap.parse_args(argv)

    tag = args.expect.strip()
    if not re.match(r"^v\d+\.\d+\.\d+$", tag):
        return _fail("expect-must-be-a-full-tag-like-vX.Y.Z (got %s)" % tag)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # Publication state is independent of installer/server scope. Never build
    # or deploy a draft, even when a caller supplies an old waiver.
    try:
        _, publication_reason = note_scope_value(root, tag, True)
    except MarkerSourceError as exc:
        return _fail("release-note-publication-invalid: %s" % exc)
    if publication_reason and publication_reason.startswith((
            "release-note-draft:", "release-note-publication-invalid:")):
        return _fail(publication_reason)

    if tag == "v0.43.0":
        if note_scope_value(root, tag) != ("installer", None):
            return _fail("v043-requires-paired-installer-scope")
        if args.allow_unreachable or args.backend_only or args.no_versionname_check:
            return _fail("v043-paired-gate-does-not-allow-waivers")
        if args.health_url != DEFAULT_HEALTH_URL or args.local_health_url != DEFAULT_LOCAL_HEALTH_URL:
            return _fail("v043-requires-canonical-health-urls")
        if not args.pre_build and not args.check_local:
            return _fail("v043-requires-local-and-live-build-checks")

    # 0) 构建之前的产源预检（#113）：只跑这一格，且**没有任何降级旗**。把它与那几面旗
    #    一起带上不是"多跑一面判据"，而是操作者以为那面旗能在这里起作用——按本仓库的
    #    既有口径（一个不生效的开关不许看起来像一条判据），当场拒掉。
    if args.pre_build:
        degraded = [name for name, on in (
            ("--allow-unreachable", args.allow_unreachable),
            ("--backend-only", args.backend_only),
            ("--check-local", args.check_local),
            ("--no-versionname-check", args.no_versionname_check),
        ) if on]
        if degraded:
            ap.error("--pre-build 只跑产源预检，不能与 %s 合用：这一格没有降级开关"
                     % "、".join(degraded))
        print("PRETAG expect=%s branch=%s mode=pre-build" % (tag, git_branch(root)))
        ok, token, detail = check_build_provenance(root, tag)
        if ok:
            if tag == "v0.42.0":
                revision_ok, revision_detail = check_v042_candidate_materials(root, runtime=False)
                if not revision_ok:
                    return _fail("v042-candidate-unverified: " + revision_detail)
                print("PRETAG v042-candidate=ok " + revision_detail)
            if tag == "v0.43.0":
                revision_ok, revision_detail = check_v043_candidate_materials(root, runtime=False)
                if not revision_ok:
                    return _fail("v043-candidate-unverified: " + revision_detail)
                print("PRETAG v043-candidate=ok " + revision_detail)
            print("PRETAG pre-build=ok %s" % detail)
            return 0
        print("PRETAG pre-build=REFUSED token=%s %s" % (token, detail))
        return _fail("release-provenance-%s —— 构建之前这棵树必须正好是 %s 指向的那一笔、"
                     "且工作树干净；这一格没有跳过开关"
                     % (token, tag), 2 if token == "git-unreadable" else 1)

    # 0b) 互斥的形态声明当场拒（照 --pre-build 与降级旗互斥的既有手法）：说明显式声明
    #     安卓专用 = 只出 APK，安卓物料必须由第 5 关核；--backend-only = 本版不发新 APK，
    #     第 5 关那一格被跳过。二者叠加时第 3 关豁免与第 5 关物料核同时失效，零物料也能
    #     PASS——所以在这里拒，而不是静默忽略操作者的任何一面旗（#72）。这一拒也让第 3 关
    #     豁免留痕里「安卓物料由第 5 关核」恒真：能走到那行的组合里 --backend-only 必为假。
    if args.backend_only:
        conflict_scope, _conflict_reason = note_scope_value(root, normalize_version(tag))
        if conflict_scope == SCOPE_ANDROID_ONLY:
            ap.error("token=%s-vs-backend-only —— 这一版说明显式声明安卓专用（只出 APK），"
                     "安卓物料必须由第 5 关核；--backend-only 会跳过物料核，两个声明互相矛盾，"
                     "不能同时用：安卓专用版去掉 --backend-only；纯后端版把说明的 scope 行"
                     "改成 server-only" % SCOPE_ANDROID_ONLY)

    print("PRETAG expect=%s branch=%s health=%s" % (tag, git_branch(root), args.health_url))

    # 1) 声明侧：仓库里写的 versionName 必须等于这个 tag——**除非这一版自己声明只换服务端**。
    #    豁免的判据是"世界事实"（docs/releases/<tag>.md 里那一行），不是操作者手边的旗子：
    #    --no-versionname-check 的语义保持原样（一份本机 checkout 真的没有 android-native/）。
    if not args.no_versionname_check:
        server_only, scope_reason = note_declares_server_only(root, tag)
        if scope_reason and scope_reason != NOTE_MISSING:
            # 读不出形态就不豁免；打印出来是为了日志能说清"为什么没走 server-only 那一格"，
            # 而不是让人以为判据坏了、再顺手去补一面旗。
            print("PRETAG versionname=scope-unreadable reason=%s —— 不豁免，照旧核 versionName"
                  % scope_reason)
        declared, why = declared_version_name(root)
        if declared is None:
            print("PRETAG versionname=unknown (%s)" % why)
            if not args.allow_unreachable:
                return _fail("versionname-unreadable: %s" % why, 2)
        elif server_only:
            if declared == tag.lstrip("v"):
                # 逆命题：只换服务端的一版把 versionName 顶到这个号 = 对外宣布一个盘上没有的
                # 可安装安卓版本，正是"只播最新装得上的那一版"（#17/#18）禁止的形状。
                return _fail(
                    "versionname-bumped-without-package declared=%s tag=%s —— docs/releases/%s.md "
                    "声明的是 %s（不出新安卓包），而 build.gradle 的 versionName 已经等于这个号："
                    "这一格会把一个装不上的安卓版本播出去。要么把 build.gradle 回退到上一版，"
                    "要么本版其实出了新包（那就把说明的 scope 行改成 installer 并重新核第 5 条）"
                    % (declared, tag, tag, SCOPE_SERVER_ONLY_LINE))
            print("PRETAG versionname=waived-scope note=%s scope=server-only declared=%s —— "
                  "本版说明声明只换服务端，versionName 不动才是预期形状（实测 v0.34.1 停在 0.34.0）；"
                  "这一格**不是** --no-versionname-check，那面旗只表示『一份本机 checkout "
                  "真的没有 android-native/』" % (tag, declared))
        elif declared != tag.lstrip("v"):
            return _fail("versionname-mismatch declared=%s tag=%s —— 三件套还没改，"
                         "这个 tag 会发出一个和 APK 里不一致的 Release" % (declared, tag))
        else:
            print("PRETAG versionname=ok declared=%s" % declared)

    # 2) 发版说明必须已经在树里。**这一格不接受任何降级**（#75）：说明缺失不是"取不到"，
    #    而是"这棵树里确实没有这份说明"——`--allow-unreachable` 只降级线上/本机的可达性，
    #    否则一棵连说明都没有的树也能拿到 verdict=PASS，而 Release 正文是空的。
    if release_note_exists(root, tag):
        print("PRETAG release-note=ok docs/releases/%s.md" % tag)
    else:
        print("PRETAG release-note=MISSING docs/releases/%s.md" % tag)
        return _fail("release-note-missing: %s —— 发版说明必须与 tag 一起在场；"
                     "--allow-unreachable 只降级『线上取不到』，不放过这一格" % tag)

    # 3) 现实侧：**线上**自报的 build 必须就是这个 tag。
    #    安卓专用版（说明自己显式声明 SCOPE_ANDROID_ONLY）不换服务端包，线上 build
    #    停在服务端线是预期形状，这一格对它不核「线上 build == tag」；安卓侧的现实
    #    判据由第 5 关的物料闸承担（清单宣告该版 + 包落盘且摘要相符）。豁免只认说明里
    #    读出来的原始 scope 值：缺说明 / 读不动 / 值不认识 ⇒ 拿不到值 ⇒ 照旧核，绝不推断。
    scope_value, _scope_value_reason = note_scope_value(root, normalize_version(tag))
    live, why = fetch_build(args.health_url, args.timeout)
    if live is None:
        line = "PRETAG live-build=unreachable (%s)" % why
        if args.allow_unreachable:
            print(line + " -> WARNING, operator chose to proceed")
        else:
            print(line)
            return _fail("live-build-unproven: %s —— 证明不了线上是这一版就不许打 tag" % why, 2)
    elif live != tag and scope_value != SCOPE_ANDROID_ONLY:
        return _fail("live-build-mismatch online=%s expected=%s —— 换包还没做（或做的不是这一版）。"
                     "顺序是换包上线 + 线上验收在打 tag 之前，不是之后" % (live, tag))
    elif live != tag:
        print("PRETAG live-build=waived-scope scope=%s online=%s expected=%s —— 本版说明显式声明"
              "安卓专用（只出 APK、不换服务端包），线上 build 停在服务端线是预期形状；"
              "安卓物料由第 5 关核" % (SCOPE_ANDROID_ONLY, live, tag))
    else:
        print("PRETAG live-build=ok %s" % live)

    # 4) 可选：出包那台机器自己也报同一版
    if args.check_local:
        local, lwhy = fetch_build(args.local_health_url, args.timeout)
        if local is None:
            print("PRETAG local-build=unreachable (%s)" % lwhy)
            if not args.allow_unreachable:
                return _fail("local-build-unproven: %s" % lwhy, 2)
        elif local != tag:
            return _fail("local-build-mismatch local=%s expected=%s —— 这台机器上的包不是要发的那版"
                         % (local, tag))
        else:
            print("PRETAG local-build=ok %s" % local)

    # 5) 发版物料顺序（#22）：**包先落盘并验过摘要，清单才许宣告这一版**。
    #    挂在最后一条是为了不改前面四条的顺序与语义；它只读、不写任何东西。
    #    `--backend-only` 只覆盖"清单根本没宣告这一版"那一种状态（纯后端版就是这个状态）；
    #    清单已经把这一版宣告出去了的时候它**不作保**——那正是 v0.34.2 那次的形状，
    #    一个开关能授权事故形状的闸门不是机制。
    ok, token, detail = check_announcement_materials(root, tag.lstrip("v"))
    if args.backend_only:
        if token == "manifest-version-mismatch":
            print("PRETAG apk-materials=SKIPPED (--backend-only) —— 操作者显式声明本版不发新 "
                  "APK，清单宣告的也不是 %s；这是选择，不是闸门推断出来的" % tag)
            ok = True
        elif ok:
            print("PRETAG apk-materials=ok (--backend-only 带上了，但清单宣告的正是这一版，"
                  "所以照样核过) %s" % detail)
        else:
            print("PRETAG apk-materials=REFUSED token=%s %s" % (token, detail))
            return _fail("apk-materials-%s —— --backend-only 挡不住这条：清单 %s 已经把这一版"
                         "宣告出去了，开关只授权『不发新 APK』，不授权『宣告跑在了包前面』"
                         % (token, tag), 1)
    elif not ok:
        # `manifest-unreadable` 走 2（判据拿不到＝fail-closed，与线上取不到同一档），
        # 其余三条都是"已经证明它是反的"＝1（版本不符那一档）。
        code = 2 if token == "manifest-unreadable" else 1
        print("PRETAG apk-materials=REFUSED token=%s %s" % (token, detail))
        return _fail("apk-materials-%s —— 顺序是包先落盘并验过摘要、清单才许宣告这一版；"
                     "本版确实不发新 APK 就显式带 --backend-only" % token, code)
    else:
        print("PRETAG apk-materials=ok %s" % detail)

    from public_apk import required, verify_public_distribution
    if required(tag) and (scope_value != SCOPE_SERVER_ONLY or token == "ok"):
        try:
            seed, _ = _read_json_object(seed_manifest_path(root))
            announcement, _, _ = load_announcement(root)
            if seed is None or announcement != seed:
                return _fail("public-apk: local runtime differs from signed seed")
            verify_public_distribution(tag, seed, args.timeout)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            return _fail("public-apk: %s" % exc)
        print("PRETAG public-apk=ok static runtime fixed versioned")

    # The retired code77/code78/code79/code80 builds are NOT the verified code81 candidate.
    # This guard is mandatory even if the operator uses --backend-only or
    # --allow-unreachable. All five APKs share versionName 0.42.0.
    if tag == "v0.42.0":
        revision_ok, revision_detail = check_v042_candidate_materials(root, runtime=True)
        if not revision_ok:
            return _fail("v042-candidate-unverified: " + revision_detail)
        print("PRETAG v042-candidate=ok " + revision_detail)

    if tag == "v0.43.0":
        revision_ok, revision_detail = check_v043_candidate_materials(root, runtime=True)
        if not revision_ok:
            return _fail("v043-candidate-unverified: " + revision_detail)
        print("PRETAG v043-candidate=ok " + revision_detail)

    # 6) 泄露隔离闸：**任何一个还可能被推出去的 ref 能走到被隔离的提交，就不许封这一版**。
    #    放在 PASS 之前、五条判据都跑完之后：沿用第 5 条"挂最后"的手法，前面各条的红先按
    #    自己的理由报出来，不抢诊断结论。它不因此变得可绕过——这一格没有旗子，带不带
    #    `--allow-unreachable` / `--no-versionname-check` / `--backend-only` 都照样执行。
    leak_ok, leak_token, leak_detail = check_leak_quarantine(root)
    if leak_ok:
        print("PRETAG leak-quarantine=ok %s" % leak_detail)
    else:
        print("PRETAG leak-quarantine=REFUSED token=%s %s" % (leak_token, leak_detail))
        # 名单是"已经证明它带着泄露"＝1（与版本不符同一档）；判不出来／列不出来＝2
        # （与"线上取不到"同一档）。两种都是非零，都不许往下敲 git tag。
        leak_code = 1 if leak_token == "ref-reaches-quarantined" else 2
        return _fail("leak-quarantine-%s：%s —— 这一格没有开关，也不该有；名单清干净之前"
                     "任何 tag 都会把那个提交一起推出去" % (leak_token, leak_detail), leak_code)

    # 7) 上一版内容闸（#291，2026-11-26 收口）：**上一版服务端拥有的文件，不许在新树里悄悄消失。**
    #    放在 PASS 之前，与第 6 条同一个手法：前面各条的红先按自己的理由报出来。
    #    这一格没有开关，也不该有——它拦的是「发版时间点才发现上一版内容没了」那种事故。
    prev_ok, prev_token, prev_detail = check_previous_version_survives(root, tag)
    if prev_ok:
        print("PRETAG previous-version=ok %s" % prev_detail)
    else:
        print("PRETAG previous-version=REFUSED token=%s %s" % (prev_token, prev_detail))
        # content-lost 是「确定丢了东西」＝1（与版本不符同档）；判不出来＝2（与「线上取不到」同档）。
        prev_code = 1 if prev_token == "content-lost" else 2
        return _fail("previous-version-%s：%s" % (prev_token, prev_detail), prev_code)

    print("PRETAG verdict=PASS —— 线上（与本机）正在服务的就是 %s，可以打 tag" % tag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
