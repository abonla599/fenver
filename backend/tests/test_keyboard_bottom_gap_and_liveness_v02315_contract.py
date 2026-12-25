"""Contracts for keyboard visibility, inset geometry, listener liveness, and input gesture arbitration."""
import re
from tests.test_v041_voice_home_preserve import assert_brand_input_placeholder
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI = REPO_ROOT / "android-native" / "app" / "src" / "main" / "java" / "xyz" / "fenever" / "assistant" / "nativeapp"
BUILD = REPO_ROOT / "android-native" / "app" / "build.gradle"
RELEASE_DOC = REPO_ROOT / "docs" / "releases" / "v0.23.15.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


CHAT = _read(UI / "ui" / "ChatUi.kt")
PRESENTATION = _read(UI / "ui" / "ConversationPresentation.kt")
VOICE = _read(UI / "ui" / "VoiceUi.kt")


def test_frame_gap_subtraction_flipped_to_positive():
    kb = re.search(r"fun rememberKeyboardVisible\(\)[\s\S]*?\n\}", VOICE)
    body = kb.group(0)
    assert re.search(r"\(loc\[1\] \+ root\.height\) - frame\.bottom - systemBottom > root\.height / 5", body), \
        "第 16 轮翻正：窗底−frame.bottom 才是键盘高（悬浮窗机型上旧式算出来是负的）"
    assert "frame.bottom - (loc[1]" not in body, \
        "旧负方向公式（frame.bottom − 窗底）在悬浮窗上恒为负、永远哑火，不许复活"


def test_third_self_calibrated_frame_bottom_baseline():
    kb = re.search(r"fun rememberKeyboardVisible\(\)[\s\S]*?\n\}", VOICE)
    body = kb.group(0)
    assert "var maxFB = 0" in body and \
        re.search(r"else if \(frame\.bottom > maxFB\) maxFB = frame\.bottom", body), \
        "第三路基线：frame 底边历史最低点（键盘收着时采得）"
    assert re.search(r"maxFB - frame\.bottom > maxFB / 5", body), \
        "现值比基线高 1/5 屏判键盘在——窗口缩不缩都扳得响"
    assert re.search(r"if \(w != lastFBW\) \{ lastFBW = w; maxFB = frame\.bottom \}", body), \
        "宽度变化（旋转/分屏）旧基线作废重立"
    assert re.search(r"maxH - h > maxH / 5", body), "第 15 轮窗高缩水路保留并联"


def test_dead_observer_self_heal_in_place():
    kb = re.search(r"fun rememberKeyboardVisible\(\)[\s\S]*?\n\}", VOICE)
    body = kb.group(0)
    assert "var oiv = root.viewTreeObserver" in body, \
        "OIV 必须是可换绑的 var——僵尸实例换挂自愈的前提"
    assert re.search(r"if \(!oiv\.isAlive\) \{[\s\S]{0,120}oiv = root\.viewTreeObserver[\s\S]{0,120}addOnGlobalLayoutListener\(listener\)", body), \
        "回调里验 isAlive，死了抓新 OIV 重挂——监听器哑火自愈"
    assert "OnAttachStateChangeListener" in body and "onViewAttachedToWindow" in body, \
        "视图重新入窗时补挂一遍——僵尸期不漏挂"
    assert re.search(r"if \(oiv\.isAlive\) oiv\.removeOnGlobalLayoutListener\(listener\)", body), \
        "退场清理也验活：对死观察者 remove 会直接抛"


def test_polling_safety_net_no_stale_signal():
    # 悬浮式 IME 可能压根不触发布局——监听器一次不回调时公式再对也是死的。
    # 轮询自己量，是「两路全哑」最后的保险丝。
    kb = re.search(r"fun rememberKeyboardVisible\(\)[\s\S]*?\n\}", VOICE)
    body = kb.group(0)
    assert re.search(r"fun measure\(\) \{", body), \
        "量取逻辑抽成局部函数：监听器和轮询共用同一个量法，不分叉"
    assert re.search(r"polled\[0\] = \{ measure\(\) \}", body), \
        "DisposableEffect 把量法交给轮询；退场置 null 防悬空"
    assert re.search(r"LaunchedEffect\(view\) \{\s*\n\s*while \(true\) \{\s*\n\s*delay\(250\)\s*\n\s*polled\[0\]\?\.invoke\(\)", body), \
        "250ms 轮询循环在位：信号最迟四分之一秒必刷新"
    assert "polled[0] = null" in body, "退场先断轮询引用，effect 重挂不叠加"


def test_keyboard_up_still_gates_voice_and_placeholder():
    # Keep voice input and text selection separate according to the current editor state.
    assert "(voiceMode || (input.text.isEmpty() && !keyboardUp))" in CHAT, \
        "活门控原样在位：空框长按归语音、有字归文本选择"
    assert assert_brand_input_placeholder(CHAT), \
        "收起和展开文字输入都使用简短品牌占位"
    assert "fieldFocused" not in CHAT and "onFieldFocus" not in CHAT, \
        "焦点代理（收键盘不收焦点→卡死）不许借尸回来"
    assert "PopupTextToolbar" in CHAT and CHAT.count("LocalTextToolbar provides") == 1 and PRESENTATION.count("LocalTextToolbar provides") == 1, \
        "原生粘贴菜单壳两处挂载原样在位——信号修通后长按弹的就是它"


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
    assert not re.search(r"怎么修|根因|教训|自愈|自校准", doc), "简版口径：只报结果，不展开过程"
