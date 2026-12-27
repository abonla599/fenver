#!/usr/bin/env python3
"""把 `docs/releases/*.md` 渲染成 `backend/app/web/site/changelog.json`（官网更新日志页的数据源）。

## 为什么需要这一步（而不是让页面去读 docs/）

服务端上线形态是 PyInstaller onedir 整包更换，`run_backend.spec` 的 `datas` 只收
`backend/app/web/{static,admin,site}`——**`docs/` 不进 EXE**。所以线上那份包读不到
`docs/releases/*.md`，官网「更新日志」这一页必须在打包时就把内容烙进一个随包走的产物里。

发版说明的唯一真相仍然是 `docs/releases/*.md`；`changelog.json` 只是它的**投影**。
明确带 `<!-- publication: draft -->` 的在途 installer 说明只参加开发侧说明覆盖检查，
不进入公开投影；正式候选签名前必须先正式晋级说明并重生成投影。
两者漂移由 `backend/tests/test_changelog_page.py` 那一把锁当场抓住：改了 md 忘了重新
生成，测试就红——而不是页面上悄悄少一段。

## 每版说明自带一个「适用范围」标记（v0.34.2 加）

官网那一页原先把 `releases[0]` 当成「最新版本」播出去，而现网有两个各自独立部署的
东西（PyInstaller 服务端整包 + 安卓 APK）：只换服务端的一版（v0.34.1）会让页面头条
写着一个**装不上**的版本号，而能下载的那一枚仍是上一版。这不是措辞问题，是把用户送去
点一个不存在的包。所以说明里带一行机器读得懂的结构：

    <!-- scope: server-only -->

写在标题之后、第一个 `##` 小节之前，一行独立注释；本脚本把它读成每条记录的
`server_only` 布尔值，`/changelog` 那页据此把「最新版本」只从**有安装包**的条目里挑，
其余条目收进「仅服务端修正（无安装包）」那一块（信息不删不藏，只是不再冒充可安装版本）。
为什么是 HTML 注释而不是正文里加粗一句：官网把说明当**文字**渲染，注释不会被渲染出来，
于是同一行既是机器读的字段，又不会变成用户看到的一句黑话。
漏标不是静默放过——`backend/tests/test_changelog_page.py` 有两条锁分别咬
「领先于 versionName 的说明没标」与「页面头条不是清单里那个可安装的版本」。

## 用法

    python tools/gen_changelog.py            # 写入 site/changelog.json
    python tools/gen_changelog.py --check     # 只比对，不写（CI/测试用）

退出码：0 = 一致（或已写入）；1 = `--check` 下产物与 md 不同步。
"""
import argparse
import json
import os
import re
import sys

# scope 行的读法只有一处：`tools/release_marker.py`（#68 把这里原来的副本并了过去）。
# 两个文件同在 `tools/` 下；`!/tools/release_marker.py` 保证它在 CI 那次 checkout 里。
# 按脚本跑时 sys.path[0] 就是 tools/，被测试用 importlib 加载时不是，所以补一句
# （与 `tools/pre_tag_gate.py` 的 import 同一手法）。
_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
from release_marker import (  # noqa: E402
    SCOPE_INSTALLABLE,
    SCOPE_RE,
    SCOPE_SERVER_ONLY,
    SECTION_RE,
    VALID_SCOPES,
    scope_from_text,
    note_is_draft,
)

# 每版发版说明的标题形状：`# v0.33.1 更新说明` / `# v0.14（2026-09-20）`。
_TITLE_RE = re.compile(r"^#\s+(.*)$")
# 小节标题：`## 修复了什么`。与 scope 行同一处来源（tools/release_marker.py，#68）：
# 下面这几行是**别名**，不是副本——同一个对象，改一处两边一起变。
_SECTION_RE = SECTION_RE
_BULLET_RE = re.compile(r"^[-*+]\s+(.*)$")
_NUMBERED_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_VERSION_RE = re.compile(r"^v([0-9]+(?:\.[0-9]+)*)$")

# 每版说明的「适用范围」标记：一行独立的 HTML 注释，写在标题与第一个 `##` 小节之间。
#   <!-- scope: server-only -->
# 认这一种形状，别的写法（正文里加粗一句「本版只换服务端」）不算——那正是 v0.34.1
# 留给人读、但没有任何机器读过的那句话。两侧空白与大小写可以松，`scope:` 后面的值必须
# 是 VALID_SCOPES 里的一个；写错值不当"没标"处理而是**报错**（见 _parse_scope），因为
# 静默回落到"有安装包"就是把一个装不上的版本播出去，而那正是本标记要防的事。
#
# 读法、合法值、扫引言区的循环都在 tools/release_marker.py（#68）：`scope_from_text` 是
# **同一份实现**，`SCOPE_SERVER_ONLY` / `SCOPE_INSTALLABLE` / `VALID_SCOPES` 是**同一个
# 对象**。下面三个别名只为不改本文件既有的读法名字。
_SCOPE_RE = SCOPE_RE
_VALID_SCOPES = VALID_SCOPES


def _parse_scope(text: str, version: str) -> bool:
    """这份说明声明的是"只换服务端"吗？扫标题之后、第一个 `##` 之前那一段。

    扫描本身是 `release_marker.scope_from_text`（#68）：换包闸与发版说明页吃的是同一份
    实现，同一行不会在这里读出"有安装包"、在那边读出"判据读不出"。这里只保留本工具的
    错误形状——认不出的值必须当场抛 ValueError，不许静默回落到"有安装包"。
    """
    found, value = scope_from_text(text)
    if not found:
        return False                                # 缺省：有安装包（历史各版都是这一形状）
    if value not in _VALID_SCOPES:
        raise ValueError(
            "docs/releases/v%s.md 的 scope 标记写的是 %r，只认 %s"
            % (version, value, " / ".join(_VALID_SCOPES)))
    return value == SCOPE_SERVER_ONLY


def _version_key(version: str):
    return [int(part) for part in version.split(".")]


def _join_block(block):
    """把一条被硬换行折成多行的条目拼回一行。

    为什么不是简单 `"".join`：中文正文里换行处两半通常紧挨着（拼空串对），但英文/代码
    被折行时两半之间需要一个空格，否则 `sha256` 会被粘成 `sha 256`。判据是"前一行末尾
    与后一行开头都是 ASCII 字母数字才补空格"，其余一律拼空串。
    """
    out = ""
    for line in block:
        piece = line.strip()
        if not piece:
            continue
        if out and (out[-1].isascii() and out[-1].isalnum()
                    and piece[0].isascii() and piece[0].isalnum()):
            out += " "
        out += piece
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def parse_release(text: str, version: str) -> dict:
    """把一份发版说明切成 {version, server_only, title, intro, sections:[{heading, items}]}。

    保持文档顺序：新版在最前是排序那一步的事，这里只忠实搬运。

    `server_only` 来自 `_parse_scope` 认的那一行标记，且那一行**不会**同时进 `intro`：
    官网把 JSON 里的正文当纯文字渲染，把 `<!-- scope: ... -->` 原样搬进 intro 就等于
    在页面上印一行机器用的黑话（它也不会让页面变聪明，页面读的是那个布尔值）。
    """
    note_is_draft(text)  # reject invalid or misplaced markers even in direct parsing
    title = ""
    intro_blocks, blocks, headings = [], [], []
    current = None            # None = 还没进任何 `##` 小节（正文的引言区）
    for raw in text.splitlines():
        m_title = _TITLE_RE.match(raw)
        if m_title and not title:
            title = m_title.group(1).strip()
            continue
        if _SCOPE_RE.match(raw) or note_is_draft(raw):
            continue                                # 声明行只喂给 _parse_scope，不进正文
        m_sec = _SECTION_RE.match(raw)
        if m_sec:
            headings.append(m_sec.group(1).strip())
            blocks.append([])
            current = len(blocks) - 1
            continue
        if not raw.strip():
            if current is not None:
                blocks[current].append(None)      # 段落分隔
            else:
                intro_blocks.append(None)
            continue
        if current is None:
            intro_blocks.append(raw)
        else:
            blocks[current].append(raw)

    def items_of(lines):
        out, buf = [], []
        for line in lines:
            if line is None:
                if buf:
                    out.append(_join_block(buf))
                    buf = []
                continue
            m_bullet = _BULLET_RE.match(line)
            m_num = _NUMBERED_RE.match(line)
            if m_bullet:
                if buf:
                    out.append(_join_block(buf))
                buf = [m_bullet.group(1)]
            elif m_num:
                if buf:
                    out.append(_join_block(buf))
                buf = [m_num.group(2)]
            else:
                buf.append(line)
        if buf:
            out.append(_join_block(buf))
        return [item for item in out if item]

    sections = []
    for idx, heading in enumerate(headings):
        items = items_of(blocks[idx])
        if items:
            sections.append({"heading": heading, "items": items})
    intro = _join_block([b for b in intro_blocks if b is not None])
    return {"version": version, "server_only": _parse_scope(text, version),
            "title": title or ("v" + version), "intro": intro, "sections": sections}


def load_releases(docs_dir: str, *, include_drafts=False) -> list:
    """读 docs/releases 下每一份 v<版本>.md，按版本从新到旧排好。"""
    releases = []
    for name in sorted(os.listdir(docs_dir)):
        m = _VERSION_RE.match(os.path.splitext(name)[0])
        if not m or not name.endswith(".md"):
            continue
        with open(os.path.join(docs_dir, name), encoding="utf-8") as fh:
            text = fh.read()
        draft = note_is_draft(text)
        if draft:
            # Validate even hidden notes: invalid scope must not go unnoticed.
            # A draft is never a server-only release, and a missing scope
            # cannot silently authorize installer promotion.
            found, value = scope_from_text(text)
            if not found or value != SCOPE_INSTALLABLE:
                raise ValueError("draft release note requires explicit installer scope: " + name)
            if not include_drafts:
                continue
        parsed = parse_release(text, m.group(1))
        if not draft and parsed["intro"].startswith("候选草稿（未发布、不可安装）："):
            raise ValueError("remove draft disclaimer only when explicitly promoting the note: " + name)
        releases.append(parsed)
    releases.sort(key=lambda r: _version_key(r["version"]), reverse=True)
    return releases


def build(repo_root: str) -> dict:
    return {
        "generated_from": "docs/releases/*.md",
        "releases": load_releases(os.path.join(repo_root, "docs", "releases")),
    }


def render(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def require_public_installable(repo_root, version):
    """Require exact generated public material for the version being shipped.

    This does NOT verify the signed manifest/APK; publication callers must
    additionally verify their existing signed seed and exact artifact bytes.
    """
    data = build(str(repo_root))
    with open(output_path(str(repo_root)), encoding="utf-8") as fh:
        if fh.read() != render(data):
            raise ValueError("stale public changelog; regenerate before promotion")
    head = next((row["version"] for row in data["releases"]
                 if not row["server_only"]), None)
    if head != version:
        raise ValueError("public installable changelog does not match target: %r != %r"
                         % (head, version))
    return head


def output_path(repo_root: str) -> str:
    return os.path.join(repo_root, "backend", "app", "web", "site", "changelog.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="render docs/releases/*.md into backend/app/web/site/changelog.json")
    ap.add_argument("--check", action="store_true",
                    help="只比对产物是否与 md 同步，不写盘")
    args = ap.parse_args(argv)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        text = render(build(root))
    except ValueError as e:
        # 一份说明写错 scope 值时必须**停下并说人话**，而不是回落到"有安装包"那一半：
        # 回落的结果是官网把只有一个域名的东西播出去，而红字里看不出任何事。
        print("changelog: BAD SCOPE —— %s" % e)
        print('changelog: 一行只认三种值：<!-- scope: server-only -->（本版没有可安装的包）'
              ' / <!-- scope: installer -->（有安装包）'
              ' / <!-- scope: android-only -->（只出安卓包，不换服务端包）')
        return 1
    path = output_path(root)
    if args.check:
        try:
            with open(path, encoding="utf-8") as fh:
                have = fh.read()
        except OSError as e:
            print("changelog-check: MISSING %s (%s)" % (path, type(e).__name__))
            return 1
        if have != text:
            print("changelog-check: STALE —— backend/app/web/site/changelog.json "
                  "与 docs/releases/*.md 不同步，跑一次 python tools/gen_changelog.py")
            return 1
        print("changelog-check: ok")
        return 0
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("changelog: wrote %s (%d bytes)" % (path, len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
