"""Contracts for observing long presses on empty input without consuming text input gestures."""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI = REPO_ROOT / "android-native" / "app" / "src" / "main" / "java" / "xyz" / "fenever" / "assistant" / "nativeapp"
BUILD = REPO_ROOT / "android-native" / "app" / "build.gradle"
RELEASE_DOC = REPO_ROOT / "docs" / "releases" / "v0.28.3.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _code_only(text: str) -> str:
    """剥掉注释再判「某个写法绝对不许出现」——注释里写病例会被文本判据误伤。"""
    no_line = re.sub(r"//[^\n]*", "", text)
    return re.sub(r"/\*[\s\S]*?\*/", "", no_line)


CHAT = _read(UI / "ui" / "ChatUi.kt")
PRESENTATION = _read(UI / "ui" / "ConversationPresentation.kt")
BACKSTOP = re.search(r"@Composable\nprivate fun Modifier\.pasteBackstop\([\s\S]*?\n\}", CHAT)
CLIP = re.search(r"private fun readClipText\([\s\S]*?\n\}", CHAT)


def test_backstop_exists_and_mounted_on_anchor_box():
    assert BACKSTOP, "空框长按兜底观察器（Modifier.pasteBackstop）必须在位"
    assert re.search(r"\.then\(voiceMod\)\s+\.then\(pasteGuardMod\)", CHAT), \
        "兜底挂在输入位锚点 Box 上（与语音状态机同一个节点），三态切换不销毁它"
    assert "val pasteGuardMod = Modifier.pasteBackstop(" in CHAT, "调用点就在 InputCard 组合里"
    elig = re.search(r"eligible = \{([^}]*?)\},", CHAT)
    assert elig and "gateOn" in elig.group(1) and "keyboardUp" in elig.group(1) \
        and "latestInput.text.isEmpty()" in elig.group(1), \
        "上班闸门三条件：语音闸门不在位 + 键盘起 + 框是空的（只兜被点名的场景）"
    assert "anchorRect = { fieldRect[0] }" in CHAT and \
        ".onGloballyPositioned { fieldRect[0] = it.boundsInRoot() }" in CHAT, \
        "补位弹的胶囊要贴着输入框：框的根坐标量下来递给 showMenu"


def test_gesture_and_layout_imports_present():
    # CI 编译判例：awaitEachGesture/awaitFirstDown 是 foundation.gestures 的顶层函数，
    # boundsInRoot 是 androidx.compose.ui.layout 的扩展函数——都不是 PointerInputScope
    # / LayoutCoordinates 的成员，漏 import 当场 Unresolved reference。
    for imp in ("import androidx.compose.foundation.gestures.awaitEachGesture",
                "import androidx.compose.foundation.gestures.awaitFirstDown",
                "import androidx.compose.ui.layout.boundsInRoot",
                "import androidx.compose.ui.input.pointer.PointerEventPass",
                "import androidx.compose.ui.input.pointer.pointerInput",
                "import androidx.compose.ui.layout.onGloballyPositioned",
                "import androidx.compose.ui.geometry.Rect"):
        assert imp + "\n" in CHAT, f"缺 {imp}：Kotlin 编译不过"


def test_backstop_only_fires_when_native_chain_stayed_silent():
    body = BACKSTOP.group(0)
    code = _code_only(body)
    assert re.search(r"if \(toolbar\.status == TextToolbarStatus\.Shown\) return@awaitEachGesture", body), \
        "只在自家工具条没弹起时补位——文本框的链跑通了就一声不吭"
    assert code.count("PointerEventPass.Final") >= 1 and "PointerEventPass.Main" not in code, \
        "与 voiceHold 同款姿势：Final 段收事件，子节点 Main 段先处理完才轮到判定"
    assert ".consume(" not in code and "consumeChange" not in code, \
        "一口不吃：兜底观察器不许抢文本框的事件"
    assert "awaitFirstDown(requireUnconsumed = false)" in body, \
        "连 down 都不要求未消费——抢不过文本框时照常收得到"
    # CI 编译判例：AwaitPointerEventScope 带 @RestrictSuspension，等抬手这一趟循环
    # 必须留在挂起作用本级——包进换接收者的 lambda 就调不动 awaitPointerEvent
    assert "run {" not in code and "withTimeoutOrNull" not in code, \
        "不许再把等待抬手的循环包进换接收者的 lambda：Restricted suspending functions 编译错"
    assert re.search(r"if \(up\.uptimeMillis - down\.uptimeMillis < holdMs\) return@awaitEachGesture", body), \
        "按下不足长按时限 = 普通点放光标，用事件时间差判，不另开定时器"
    assert "val holdMs = viewConfiguration.longPressTimeoutMillis" in body, \
        "长按门槛跟着系统 ViewConfiguration 走（1.6.8 起这属性在 ui 的 ViewConfiguration 上）"
    assert ".getDistance()" in body and ".getLength()" not in code, \
        "1.6.8 的 Offset 只有 getDistance（getLength 是更早的名字，写它编译不过）"
    assert "pasteRef.value.invoke(text)" in body, \
        "value 是属性：写成 value()(text) 会被读成零参调用再拿 Unit 去调"


def test_backstop_closures_read_latest_state():
    body = BACKSTOP.group(0)
    assert "rememberUpdatedState" in body, \
        "pointerInput 只在 key 变化时重启协程，闸门/坐标/回调必须现取最新那份"
    assert "val latestInput by rememberUpdatedState(input)" in CHAT and \
        "val fieldRect = remember { arrayOfNulls<Rect>(1) }" in CHAT, \
        "调用侧 input 是最新状态；坐标放在稳定数组里，仅回调读取最新值，不随 IME 位移触发重组"
    assert "anchorRect = { fieldRect[0] }" in CHAT
    assert ".onGloballyPositioned { fieldRect[0] = it.boundsInRoot() }" in CHAT
    assert re.search(r"onInput\(TextFieldValue\(cur\.text\.replaceRange\(start, end, text\)", CHAT), \
        "补位插入走 onInput，落在当前选区、光标停在粘贴文字之后"


def test_clipboard_read_accepts_nonstandard_mime_text_only():
    body = CLIP.group(0)
    assert "coerceToText(ctx)" in body, \
        "绕开 hasText() 的 text/plain 闸门：coerceToText 能把自定义 MIME 里的文字取出来"
    assert 't.startsWith("content://")' in body and 't.startsWith("file://")' in body, \
        "图片/文件项 coerceToText 吐回 URI，那不算可粘贴的文字，拒掉"
    assert "if (t.isEmpty()" in body, "空剪贴板不弹空胶囊"


def test_pill_shell_and_mounts_untouched():
    pill = re.search(r"internal class PopupTextToolbar\([\s\S]*?\n\}", CHAT)
    body = pill.group(0)
    assert re.search(r"override fun showMenu\(rect: Rect, onCopyRequested", body), \
        "1.6.8 接口形状照旧（BOM 2024.06.00），本轮零改动"
    assert re.search(r"val x = \(rect\.right - w - 6f \* dp\)", body) and \
        re.search(r"val above = rect\.bottom - h - 6f \* dp", body), \
        "第 18 轮的选区末端落点公式不回退"
    assert re.search(r"setTextSize\(TypedValue\.COMPLEX_UNIT_SP, 13f\)", body), "13sp 小胶囊不回退"
    assert CHAT.count("LocalTextToolbar provides") == 1 and PRESENTATION.count("LocalTextToolbar provides") == 1, "两处挂载数不变：只加观察器，没加第三个壳"
    assert re.search(r"toolbar\.showMenu\(rect, null, \{ pasteRef\.value\.invoke\(text\) \}, null, null\)", CHAT), \
        "补位复用同一只壳、只递粘贴一项（第三参正是 onPasteRequested）"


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
    assert not re.search(r"怎么修|根因|教训|改判|逆向|把手", doc), "简版口径：只报结果，不展开过程"
