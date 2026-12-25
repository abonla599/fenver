"""Contracts for positioning the compact selection menu near the selection handle."""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI = REPO_ROOT / "android-native" / "app" / "src" / "main" / "java" / "xyz" / "fenever" / "assistant" / "nativeapp"
BUILD = REPO_ROOT / "android-native" / "app" / "build.gradle"
RELEASE_DOC = REPO_ROOT / "docs" / "releases" / "v0.23.17.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


CHAT = _read(UI / "ui" / "ChatUi.kt")
PRESENTATION = _read(UI / "ui" / "ConversationPresentation.kt")


def test_pill_reanchored_to_selection_end_handle():
    pill = re.search(r"internal class PopupTextToolbar\([\s\S]*?\n\}", CHAT)
    body = pill.group(0)
    assert re.search(r"val x = \(rect\.right - w - 6f \* dp\)", body), \
        "横向贴选区末端（把手所在右缘），不再从大框左缘起算"
    assert re.search(r"val above = rect\.bottom - h - 6f \* dp", body), \
        "纵向悬在 rect.bottom（最后一行/把手）上方——多行选区不再把菜单顶老高"
    assert "rect.top" not in body, \
        "第 17 轮的顶边落点是本轮病根（选区越长飘越远），不许复活"
    assert (re.search(r"coerceAtMost\(screenW - w - 8f \* dp\)", body) and
        re.search(r"coerceAtLeast\(8f \* dp\)", body)), "出屏夹回双闸还在"


def test_pill_shell_invariants_not_regressed():
    pill = re.search(r"internal class PopupTextToolbar\([\s\S]*?\n\}", CHAT)
    body = pill.group(0)
    assert "PopupWindow(row" in body and "showAtLocation(view, Gravity.TOP or Gravity.START" in body, \
        "胶囊壳本体不回退（细节钉在 v02316 契约，这里只守大门）"
    assert re.search(r"setTextSize\(TypedValue\.COMPLEX_UNIT_SP, 13f\)", body), "13sp 小字不回退"
    assert "isOutsideTouchable = true" in body, "点外面自动收不回退"
    assert re.search(r"override fun showMenu\(rect: Rect, onCopyRequested", body), \
        "1.6.8 接口形状不回退"
    assert CHAT.count("LocalTextToolbar provides") == 1 and PRESENTATION.count("LocalTextToolbar provides") == 1, "两处挂载不回退"


def test_version_bumped_and_release_notes_brief():
    gradle = _read(BUILD)
    # Verify the current installer version.
    assert "versionCode 84" in gradle and 'versionName "0.44.0"' in gradle, \
        "gradle 那一格漂了：这一版应是 84 / 0.44.0，且必须与 docs/releases/v0.44.0.md 同时存在"
    doc = _read(RELEASE_DOC)
    allowed = {"修复了什么", "优化了什么", "新增了什么"}
    heads = re.findall(r"^##\s*(.+?)\s*$", doc, flags=re.M)
    assert heads and set(heads) <= allowed, \
        "更新日志三段式（第 12 轮钦定延续）：没有的不写，解释性段落禁止"
    assert not re.search(r"怎么修|根因|教训|锚点|把手", doc), "简版口径：只报结果，不展开过程"
