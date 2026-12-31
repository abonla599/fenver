"""第 6 轮真机反馈的双端契约（v0.23.5）：语音引擎可切换，别再拿开麦克风当万能钥匙。

真机证据链：默认「系统语音引擎」一长按就回 11（ERROR_SERVER_TERMINATED），
系统语音界面弹白框「似乎出错了呢(2)」——那是引擎连不上**它自己的**服务器。
麦克风权限第 5 轮就给对了，问题从来不在权限。钉四件事：
① 引擎死亡类错码（4/5/8/10/11）必须从"报错重试"里拆出来走 onEngineDead，
   并拆掉旧 binder；普通错码的报错路径不许被牵连；
② 识别器要能按 ComponentName(pkg, cls) 直绑指定引擎，选择持久化到 Prefs，
   冷启动装回；连续两次引擎死且机器上不止一个候选时自动轮换；
③ 普通输入栏无常驻语音帮助按钮；设置入口默认仅重试与系统语音，展开高级选项后列全部候选
   + 跟随系统默认 + 系统语音设置直达；备用通路失败文案不许再喊"去开麦克风"；
④ 第 4/5 轮的门控（长按让键盘、粘贴空壳、点名开麦、不自动弹系统语音）不许回退。
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI = REPO_ROOT / "android-native" / "app" / "src" / "main" / "java" / "xyz" / "fenever" / "assistant" / "nativeapp"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


CHAT = _read(UI / "ui" / "ChatUi.kt")
VOICE = _read(UI / "ui" / "VoiceUi.kt")
PREFS = _read(UI / "Prefs.kt")


def test_engine_dead_codes_route_to_switch_not_retry():
    assert "ENGINE_DEAD_CODES" in VOICE and "ERROR_SERVER_TERMINATED" in VOICE, \
        "11=SERVER_TERMINATED 这类引擎死亡码必须单列（第 6 轮真机：长按即回 11）"
    assert re.search(r"if \(error in ENGINE_DEAD_CODES\)[\s\S]{0,160}onEngineDead\?\.invoke", VOICE), \
        "死亡码要走 onEngineDead 换引擎，不许再落进普通报错文案里让用户重试"
    assert "onMicServiceDenied?.invoke()" in VOICE, "第 4/5 轮的权限误报通路必须还在"


def test_recognizer_can_bind_chosen_engine():
    assert "createSpeechRecognizer(appCtx, e)" in VOICE, \
        "要用 ComponentName 直绑用户/自动轮换选中的引擎"
    assert "var engine: ComponentName? = null" in VOICE
    assert "val cls: String" in VOICE or "cls: String" in VOICE, \
        "候选必须带服务类名，光包名绑不了 ComponentName"
    assert "voice_engine_pkg" in PREFS and "voice_engine_cls" in PREFS, \
        "引擎选择要持久化，冷启动装回"
    assert "ComponentName(p, c)" in CHAT, "ChatUi 冷启动要把存的引擎装回 voice.engine"


def test_engine_selection_survives_recomposition_and_recorder_replacement():
    # The recorder belongs to a navigation origin, but the explicit engine
    # selection belongs to the mounted screen. A cached initial Prefs value
    # must not overwrite a successful switch on the next recomposition.
    wiring = CHAT.split("// 引擎连接失败时展示候选切换入口", 1)[1].split("voice.onEngineDead = dead@", 1)[0]
    assert "var selectedVoiceEngine by remember(ctx)" in wiring
    assert "mutableStateOf(" in wiring and "ComponentName(p, c)" in wiring
    assert "voice.engine = remember(ctx)" not in wiring
    assert "voice.engine = selectedVoiceEngine" in wiring
    apply = wiring.split("fun applyEngine(", 1)[1]
    assert apply.index("selectedVoiceEngine =") < apply.index("voice.engine = selectedVoiceEngine")
    assert apply.index("voice.engine = selectedVoiceEngine") < apply.index("voice.destroy()")
    assert "Prefs.voiceEnginePkg = info?.pkg.orEmpty()" in apply
    assert "Prefs.voiceEngineCls = info?.cls.orEmpty()" in apply


def test_auto_rotation_and_manual_picker():
    assert re.search(r"engineDeadStreak >= 2[\s\S]{0,200}applyEngine\(nxt\)", CHAT), \
        "连续两次引擎死且不止一个候选：自动轮换到下一个，别让用户干按"
    assert "Prefs.voiceEngineCls.isNotEmpty()" in CHAT, \
        "用户手动锁过引擎就不许再自作主张自动换"
    assert '"换个语音引擎"' in CHAT  # Existing engine chooser remains inside explicit help.
    assert "选一个语音识别引擎" in CHAT and "跟随系统默认" in CHAT, \
        "手动弹窗：列候选 + 可切回系统默认"
    assert "android.settings.VOICE_INPUT_SETTINGS" in CHAT, \
        "弹窗里给系统语音设置直达（用字符串动作，兼容低版本 API）"
    assert "已自动切到「${nxt.label}」" in CHAT, "自动换引擎要说人话：换到哪个、下一步做什么"


def test_fallback_words_no_longer_blame_microphone():
    assert "它和长按用的是同一个引擎" in VOICE, \
        "备用通路失败不能再喊去开麦克风——它俩用的是同一个死引擎（第 6 轮误导）"
    assert "还是得去给语音服务开麦克风" not in VOICE, "旧的误导文案必须清除"
    assert "ACTION_RECOGNIZE_SPEECH" not in CHAT, "第 3 轮判据不回退：不自动弹系统语音界面"


def test_round45_gates_do_not_regress():
    assert "先打字聊" in CHAT and "不是本助手" in CHAT
    assert '检查「$voiceServiceLabel」麦克风权限' in CHAT and "检查语音服务权限" in CHAT
    assert "PopupTextToolbar" in CHAT and "NoopTextToolbar" not in CHAT, \
        "长按必出菜单（第 11 轮口径）：第 15 轮起是系统 PopupMenu 壳，空壳不许复活"
    assert re.search(r"enabled = \{[^}]*voiceMode \|\| \(input\.text\.isEmpty\(\) && !keyboardUp\)", CHAT)
    assert "voiceHintOn" not in CHAT and "onPickEngine" not in CHAT
    assert 'text = "语音帮助"' not in CHAT
    assert 'EngineRow("用系统语音输入")' in CHAT and 'EngineRow("语音与麦克风检测")' in CHAT
    settings = _read(UI / "ui" / "SettingsUi.kt")
    assert 'SetRow(FenverIcon.Mic, "语音输入")' in settings
    assert 'if (accountCurrent()) onOpenPage("voice-input")' in settings
    assert 'if (destination == "voice-input")' in CHAT

def test_picker_marks_current_component_not_just_service_package():
    picker = CHAT.split("if (enginePickerOpen) {", 1)[1].split("// 语音诊断依次显示", 1)[0]
    assert 'EngineRow("跟随系统默认", selectedVoiceEngine == null)' in picker
    assert "voiceEngineCandidateSelected(" in picker
    assert "selectedVoiceEngine?.packageName, selectedVoiceEngine?.className" in picker
    assert "info.pkg, info.cls" in picker
    assert "EngineRow(info.label, isSelectedEngine(info))" in picker
    assert "manualOn && info.pkg == manualPkg" not in picker


def test_picker_describes_missing_candidate_without_changing_engine():
    picker = CHAT.split("if (enginePickerOpen) {", 1)[1].split("// 语音诊断依次显示", 1)[0]
    assert "当前引擎未出现在候选中" in picker
    assert "未找到可列出的语音引擎" in picker
    assert "engineCands != null && selectedVoiceEngine != null" in picker
    assert "cands.none { isSelectedEngine(it) }" in picker
    assert picker.count("applyEngine(") == 2  # Only the existing two explicit selection callbacks.


def test_voice_settings_defaults_to_two_ordinary_actions_and_folded_diagnostics():
    picker = CHAT.split("if (enginePickerOpen) {", 1)[1].split("// 语音诊断依次显示", 1)[0]
    ordinary, advanced = picker.split("if (voiceAdvancedOpen) {", 1)
    assert 'EngineRow("返回聊天重试")' in ordinary
    assert 'EngineRow("用系统语音输入")' in ordinary
    assert 'EngineRow(if (voiceAdvancedOpen) "收起高级选项" else "高级选项")' in ordinary
    assert 'EngineRow("跟随系统默认"' not in ordinary and "applyEngine(" not in ordinary
    assert 'EngineRow("语音与麦克风检测")' not in ordinary and "VOICE_INPUT_SETTINGS" not in ordinary
    assert 'EngineRow("跟随系统默认"' in advanced and 'EngineRow("语音与麦克风检测")' in advanced
    assert "VOICE_INPUT_SETTINGS" in advanced
    route = CHAT.split('if (destination == "voice-input") {', 1)[1].split("} else {", 1)[0]
    assert "voiceCurrent(voiceOrigin)" in route and "!voice.listening" in route
    assert "!voice.finalizing" in route and "voiceAdvancedOpen = false" in route
    assert "engineCands = null" in route and "enginePickerOpen = true" in route
    assert "if (!enginePickerOpen || !voiceAdvancedOpen) return@LaunchedEffect" in CHAT


def test_voice_diagnostic_settings_do_not_survive_session_switch_or_unmount():
    for state in ("enginePickerOpen", "voiceAdvancedOpen", "engineCands", "voiceCheckOpen", "voiceCheck"):
        assert f"var {state} by remember(navigationStore, sessionId, sessionEpoch)" in CHAT
    picker = CHAT.split("if (enginePickerOpen) {", 1)[1].split("// 语音诊断依次显示", 1)[0]
    assert ('if (voiceCurrent(voiceOrigin)) {\n'
            '                                                    applyEngine(null)') in picker
    assert ('if (voiceCurrent(voiceOrigin)) {\n'
            '                                                        applyEngine(info)') in picker
    assert "voiceCurrent(voiceOrigin)" in picker.split('EngineRow("打开系统语音设置")', 1)[1]
    assert "voiceCurrent(lease.origin)) sendRecognized(t, lease)" in CHAT


def test_voice_failures_stay_visible_but_have_no_persistent_technical_button():
    assert 'voice.onError = { m -> if (takePress() != null) setStatus(m, true) }' in CHAT
    assert '"语音暂时不可用，再按住试一次；仍失败可到设置中检查。", true' in CHAT
    assert 'LaunchedEffect(status)' in CHAT and 'delay(6000)' in CHAT
    composer = CHAT.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    assert "语音帮助" not in composer and "高级选项" not in composer and "换个语音引擎" not in composer
    assert "Text(status," in composer and "if (status.isNotEmpty()" in composer
