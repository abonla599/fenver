"""第 11 轮真机反馈的双端契约（v0.23.10）：完全取代输入框 + 默认文字工具条回归。

用户原话（附 v0.23.9 真机图：录音条只占了输入位中间一格，相机/麦克风/＋还露着）：
「要和deepseek还有豆包的一模一样，你现在还没有取代输入框……单点会触发键盘并且
（键盘起着时）长按语音识别不再触发，此时长按输入框会在光标旁边出现复制粘贴等ui；
刚打开软件时长按对话框，键盘不再弹出，语音识别UI完全取代输入框」。

钉四件事：
① 完全取代：本轮回音行级 matchParentSize 覆盖层（第 12 轮再改判为全屏
   VoiceScreen，判据搬家到 v02311 契约）——但手势锚点必须还挂在输入位 Box 上
   （覆盖层不挂 pointerInput 不抢事件；若把侧键 if(!voiceLive) 摘掉，slot 翻面
   会掐死录音中的 pointerInput）；
② 默认工具条回归（第四次改判）：NoopTextToolbar 空壳整块退役，键盘起着时长按
   输入框出系统复制/粘贴/全选；防「点一下冒气泡」改由「键盘没起不挂框」承担；
③ 活门控不回退：enabled 仍吃 rememberUpdatedState；判据第 19 轮改判
   （小米真机：同意过麦克风，长按输入框仍收不到声音）——空文本框长按归语音，
   有字才归文本选择。让键盘那一半被真机证伪，见各契约文件里的改判注释；
④ 第 3~10 轮判据不回退（不挂框闸门、短按转发、SETTLE_MS、stashIme 双保险、
   坐标差检测、点名开麦/换引擎）。
"""
import re
from tests.test_v041_voice_home_preserve import assert_brand_input_placeholder
from pathlib import Path

from tests.test_native_trace_polish_and_icon_v0300_contract import _body, _strip_kotlin_comments

REPO_ROOT = Path(__file__).resolve().parents[2]
UI = REPO_ROOT / "android-native" / "app" / "src" / "main" / "java" / "xyz" / "fenever" / "assistant" / "nativeapp"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


CHAT = _read(UI / "ui" / "ChatUi.kt")
VOICE = _read(UI / "ui" / "VoiceUi.kt")


def _recording_takeover_is_anchored(src: str) -> bool:
    """只在实际录音接线的根层 composer 与 InputCard 判行内遮盖；推荐卡的装饰层无关。"""
    code = _strip_kotlin_comments(src)
    screen = _body(code, "fun ChatScreen(")
    card = _body(code, "private fun InputCard(")
    # 测量 composer 的节点就是录音期间透明、但不卸载的节点。alpha 不能只挂到某一枚按钮。
    header = re.search(
        r"Column\(Modifier\.fillMaxWidth\(\)\.imePadding\(\)\s*"
        r"\.graphicsLayer\s*\{\s*alpha\s*=\s*if\s*\(voice\.listening\)\s*0f\s+else\s+1f\s*\}\s*"
        r"\.onSizeChanged\s*\{\s*composerPx\s*=\s*it\.height\s*\}\s*"
        r"\.padding\(horizontal = 12\.dp\)\s*\.padding\(top = 4\.dp, bottom = 12\.dp\)\)\s*\{",
        screen)
    if not header:
        return False
    composer = _body(screen[header.end() - 1:], "{")
    # 根层底卡必须在 composer 之外；composer 仍持有同一份输入位手势，不能换一行遮住。
    overlay = re.search(r"if\s*\(voice\.listening\)\s*\{\s*VoiceScreen\(voice\.heard,\s*"
                        r"\{ voice\.level \},\s*voiceCancel,\s*Modifier\.align\(Alignment\.BottomCenter\)",
                        screen[header.end() - 1 + len(composer):])
    anchor = re.search(r"Box\(Modifier\.weight\(1f\)\.heightIn\(min = 42\.dp\)\.then\(voiceMod\)"
                       r"\s*\.then\(pasteGuardMod\)", card)
    return bool(overlay and anchor and card.count(".then(voiceMod)") == 1
                and "InputCard(" in composer and "voiceMod = voiceHoldMod" in composer
                and "voiceLive = voice.listening" in composer
                and "matchParentSize" not in card and "matchParentSize" not in composer
                and not re.search(r"\bVoiceBar\s*\(", code))


def test_recording_bar_fully_replaces_input_row():
    # 行级 matchParentSize 覆盖层已退役。合法的推荐背卡不在录音区域，不应误伤。
    assert _recording_takeover_is_anchored(CHAT), (
        "录音须由根层底卡接管，原 composer 完整透明但不卸载，手势锚点仍在输入位 Box；"
        "输入区内的 matchParentSize / 退役 VoiceBar 不许回魂")


def test_recording_takeover_rejects_inline_overlay_and_detached_anchor():
    # 真源码变异，防止收窄搜索面之后意外放过旧录音罩层或误伤首页装饰。
    assert _recording_takeover_is_anchored(CHAT)
    alpha = ".graphicsLayer { alpha = if (voice.listening) 0f else 1f }"
    anchor = ".heightIn(min = 42.dp).then(voiceMod)"
    input_call = "InputCard(\n"
    for old, new in (
        (anchor, ".heightIn(min = 42.dp).matchParentSize().then(voiceMod)"),
        (anchor, ".heightIn(min = 42.dp)"),
        (alpha, ""),
        (alpha, ".graphicsLayer { alpha = 1f }"),
        (input_call, "Box(Modifier.matchParentSize()) {}\n                    " + input_call),
        (input_call, "VoiceBar()\n                    " + input_call),
        ("VoiceScreen(voice.heard, { voice.level }, voiceCancel,", "VoiceBar(voice.heard, { voice.level }, voiceCancel,"),
    ):
        assert CHAT.count(old) == 1, old
        assert not _recording_takeover_is_anchored(CHAT.replace(old, new)), new
    # 同一个词进合法的独立装饰 composable 不算录音罩层，证明不是回到全文件禁词。
    decorated = CHAT + "\nprivate fun DecorativeCard() { Box(Modifier.matchParentSize()) {} }\n"
    assert _recording_takeover_is_anchored(decorated)


def test_default_text_toolbar_restored_round11():
    assert "NoopTextToolbar" not in CHAT and "PopupTextToolbar" in CHAT, \
        "第 11 轮点名「要和deepseek一模一样」：键盘起着长按要出复制/粘贴/全选。" \
        "第 15 轮第五次改判：菜单换成系统 PopupMenu 壳（长相原生、外面点即收），" \
        "Noop 空壳与自绘气泡都不许回来"
    assert "TapAwareTextToolbar" not in CHAT and "PressLedger" not in CHAT
    assert "import androidx.compose.ui.platform.TextToolbar" in CHAT, \
        "第 15 轮起覆写合法：PopupTextToolbar 必须 import 平台接口——第 9~10 轮不许留的" \
        "是 Noop 空壳残骸，不是这个在干活的系统菜单壳"


def test_keyboard_up_longpress_goes_to_selection_not_voice():
    # 第 19 轮改判：活门控（rememberUpdatedState）原样在位，判据换成「文本框空不空」。
    assert "(voiceMode || (input.text.isEmpty() && !keyboardUp))" in CHAT and \
        re.search(r"val enabledRef = rememberUpdatedState\(enabled\)", VOICE), \
        "空文本框长按归语音、有字归文本选择（系统菜单）：活门控原样在位"
    assert "down.consume()" in VOICE, "键盘没起时按下仍被语音闸门源头吃掉"


def test_earlier_rounds_do_not_regress():
    assert re.search(r"val voiceArmed = input\.text\.isEmpty\(\) && !busy", CHAT), \
        "第 10 轮地基：闸门在位不挂文本框——刚打开软件长按键盘不弹出的根因解法"
    assert "LaunchedEffect(fieldPending, keyboardUp)" in CHAT and "keyboardController?.show()" in CHAT, \
        "单点=打字：挂回文本框、聚焦、键盘随松手出现"
    assert "SETTLE_MS" not in VOICE and "const val MAX_SESSION_MS = 60_000L" in VOICE, \
        "第 15 轮改判：松手即收尾，等包闹钟退役，防挂死靠 60s 硬顶"
    assert "fun stashIme()" in CHAT and "for (i in 1..4)" in CHAT
    assert "getWindowVisibleDisplayFrame" in VOICE and "getLocationOnScreen" in VOICE
    # 第 12 轮：胶囊 token（26dp/珊瑚/呼吸点）随行内 VoiceBar 退役，录音态文案
    # 换成全屏两态「松手发送，上移取消 / 松手取消」（判据在 v02311 契约）
    assert '"正在听你说…"' in CHAT, "录音中锚点位的提示还在输入卡上"
    assert assert_brand_input_placeholder(CHAT)
    assert '"按住说话"' in CHAT and "换个语音引擎" in CHAT
    assert "ACTION_RECOGNIZE_SPEECH" not in CHAT
