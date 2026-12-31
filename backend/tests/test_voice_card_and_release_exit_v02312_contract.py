"""第 13 轮真机反馈的双端契约（v0.23.12）：语音卡收小 + 松手才发送 + 不说话必退场。

用户原话（附三张对标图）：「只有发消息没有长按语音输入。只有键盘收了之后，才有
支持语音输入，还有就是我没说话，松手之后这个语音UI也该退出了……我长按语音输入
时，还在说话的时候，语音输入自己就断了然后发送，明明是松手发送，我还没松手就
发送了，而且这个UI占据了整个屏幕很不美观，太大了，大小比输入框大点就行了，还有
就是模型切换你把它放到加号旁边。」

钉六件事：
① 松手发送是铁律：引擎提前回终包/提前报错而手指还按着 → 结果/半截字暂存进
   pending，onFinal 绝不提前 firing；UI 原地留住，直到 finish() 统一收尾
   （有字发送、没字安静收）；
② 不说话松手必退场：voiceHold 的 onFinish 一次且仅一次——正常抬手走循环出口，
   协程被掐/异常退出走 finally 兜底（settled 位点标记）；再加 MAX_SESSION_MS
   硬顶闹钟，事件彻底丢了也最迟一分钟自己收场；
③ 录音 UI 收小成贴底圆角卡片：BottomCenter 渲染、VoiceScreen 体内无
   fillMaxSize、卡片不挂 pointerInput（手势锚点仍在输入位 Box）；
④ 占位符改判：键盘起着只写「发消息…」（语音只在键盘收起时长按触发）；
⑤ 模型切换钮搬进收起态：挂在 ＋ 左边（展开态下行同钮保留），ModelChip 抽成
   共用组件；
⑥ 第 3~12 轮地基不回退（松手即收尾＋60s 硬顶〔第 15 轮撤等包闹钟〕、闸门、双保
   险、全屏选模型页）＋ v0.23.12
   更新日志简版三段式。
"""
import re
from tests.test_v041_voice_home_preserve import assert_brand_input_placeholder
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI = REPO_ROOT / "android-native" / "app" / "src" / "main" / "java" / "xyz" / "fenever" / "assistant" / "nativeapp"
RELEASE_DOC = REPO_ROOT / "docs" / "releases" / "v0.23.12.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


CHAT = _read(UI / "ui" / "ChatUi.kt")
VOICE = _read(UI / "ui" / "VoiceUi.kt")


def test_release_send_waits_for_finger_up():
    # 引擎提前判停（说话中自己断了回 onResults）而手指还按着：只许暂存，不许发
    assert re.search(r"private var pending: String\? = null", VOICE), \
        "pending 暂存位：按住期间引擎提前回的终包先攒着"
    listener = VOICE.split("private fun listener(", 1)[1].split("fun checkup()", 1)[0]
    assert re.search(r"if \(holding\) \{[\s\S]{0,200}pending = t\n\s*releaseRecognizer\(\)\n\s*return", listener)
    assert "onFinal?.invoke(" not in listener, "回调永远不是松手发送授权"
    # 提前报错（没听清/静音超时）同样暂存半截字等松手；死亡码/权限错照常立刻退
    assert re.search(r"if \(holding && keepSend && error !in ENGINE_DEAD_CODES &&[\s\S]{0,160}pending = heard\n\s*releaseRecognizer\(\)\n\s*return", VOICE), \
        "onError 的 holding 分支：引擎没松手先报错也不提前退场"
    # finish(send=true) 当场消费已有文本：第15轮改判「松手要立刻响应」；
    # 0.44 只允许从未给出文字的活 binder 退场后短暂恢复尾包为可编辑草稿。
    assert re.search(r"val t = \(pending\?\.takeIf \{ it\.isNotBlank\(\) \} \?: heard\)\.orEmpty\(\)\n"
                     r"\s*if \(t\.isNotBlank\(\)\) \{\s*closePress\(\)", VOICE), \
        "有字松手立即发送、无字的活 binder 才能在 UI 关闭后等极短尾包"
    # 取消路径必须清掉暂存，不留脏字到下一次的按下
    assert re.search(r"keepSend = false\n\s*closePress\(\)", VOICE), \
        "finish(send=false)：pending 一起清，取消不留残包"


def test_silent_release_always_exits():
    # onFinish 一次且仅一次：循环出口正常走，协程被掐/异常由 finally 兜底
    assert re.search(r"var settled = false", VOICE), \
        "settled 位点：抬手收尾的幂等标记（第 13 轮『不说话松手 UI 依然在』）"
    assert re.search(r"if \(started\) \{ settled = true; finish\(cancelling \|\| !released\) \}", VOICE)
    assert re.search(r"else if \(!movedOut && released\) \{ settled = true; tap\(\) \}", VOICE), \
        "没到判定线的正常抬手仍转发给点按（第 10 轮短按语义不许被兜底逻辑吃掉）"
    assert re.search(r"finally \{\s*timer\.cancel\(\)\s*\n\s*if \(started && !settled\) finish\(true\)", VOICE), \
        "finally 兜底：手势协程半途被掐也必须把收尾交回状态机，一次都不许漏"
    # 硬顶闹钟：连事件都丢了（系统吞掉 up），最迟 MAX_SESSION_MS 自己收场
    assert "const val MAX_SESSION_MS = 60_000L" in VOICE, \
        "60 秒会话硬顶：任何路径都不许让录音状态无限挂死"
    assert "pressDeadlineMs = SystemClock.uptimeMillis() + MAX_SESSION_MS" in VOICE \
        and "val remaining = (pressDeadlineMs - SystemClock.uptimeMillis()).coerceAtLeast(0L)" in VOICE \
        and "mainHandler.postDelayed(wd, remaining)" in VOICE \
        and re.search(r"Runnable \{[\s\S]{0,260}closePress\(\)", VOICE), \
        "start 挂 watchdog 闹钟，到原始按压截止点强制退场，重试不得延长"
    assert re.search(r"fun finish\(send: Boolean\) \{[\s\S]{0,340}clearWatchdog\(\)", VOICE), \
        "松手即撤硬顶闹钟：即时收尾或关闭 UI 后短暂取回尾包"


def test_voice_screen_is_compact_bottom_card():
    # v0.41 改判：原来这里连 \.padding(bottom = 14\.dp) 一起钉住，而真机上正是这 14dp
    # 让卡片与窗口底色之间露出两个色阶（用户截图原话「语音输入还是没有填满」）。
    # 现在贴到底、不留 padding；「不铺满全屏、比输入框大一圈」这条意图不变（下一句 fillMaxSize 仍在钉）。
    assert re.search(r"if \(voice\.listening\) \{[\s\S]{0,160}VoiceScreen\(voice\.heard, "
                     r"\{ voice\.level \}, voiceCancel,\s*Modifier\.align\(Alignment\.BottomCenter\)\)", CHAT), \
        "录音 UI 贴底渲染：用户点名『占据整个屏幕很不美观，大小比输入框大点就行』"
    screen = re.search(r"fun VoiceScreen\(heard: String, level: \(\) -> Float, cancelling: Boolean"
                       r"[\s\S]*?\n\}", VOICE)
    assert screen, "VoiceScreen 必须在 VoiceUi 里"
    body = screen.group(0)
    assert "fillMaxSize" not in body, "全屏回魂即违例：卡片不许铺满屏幕"
    assert "FenverSheet(" in body and "scheme.primary" in body, \
        "卡片壳是 FenverSheet 的中性表面，录音态只吃 primary（渐变绿/粉已退役）"
    assert "松手发送，上移取消" in body and "松手取消" in body
    assert "WaveBars(level, waveInk, bars = 24)" in body, "波纹搬进窄卡：24 根够用"
    assert "pointerInput" not in body, \
        "覆盖层绝不挂 pointerInput：吃了事件录音状态机就断（锚点在输入位）"
    assert ".then(voiceMod)" in CHAT and "Box(Modifier.fillMaxWidth().heightIn(min = 42.dp)" in CHAT, \
        "手势锚点仍钉在输入位 Box 上，卡片出现不挪锚点"


def test_keyboard_up_placeholder_says_send_only():
    assert assert_brand_input_placeholder(CHAT), \
        "收起和展开文字输入都使用简短品牌占位"
    assert '"按住说话"' in CHAT, "语音模式仍给『按住说话』字样"


def test_model_chip_next_to_plus_when_collapsed():
    # v0.41 改判（用户原话：「对话框的模型切换删了吧，右上角不是有了吗？」）：
    # 这一格原来钉「收起态也要在 ＋ 左边挂模型钮、两处调用点共用一枚」。现在
    # 翻成相反的形状——输入卡里一个都不许有，模型切换只保留顶栏右上角那一处。
    # 组件定义与全屏选模型页仍在（顶栏点它走同一条路），所以后半段原样保留。
    assert CHAT.count("ModelChip(chipModel, onToggleChip)") == 0, \
        "输入卡里又挂回了模型钮：v0.41 起模型切换只在顶栏右上角那一处"
    chip = re.search(r"private fun ModelChip\(chipModel: String, onToggleChip: \(\) -> Unit\)"
                     r"[\s\S]*?\n\}", CHAT)
    assert chip and "onToggleChip" in chip.group(0) \
        and "FenverIcon(FenverIcon.ChevronDown" in chip.group(0), \
        "ModelChip 是独立组件：点开全屏选模型页的回调原样接线（下拉人字走图标统一入口）"
    assert "fun ModelPickerScreen(" in CHAT and \
        re.search(r"if \(modelMenuOpen\) \{[\s\S]{0,200}ModelPickerScreen\(", CHAT), \
        "第 12 轮全屏选模型页不回退（它保持 fillMaxSize 整屏盖上）"


def test_earlier_rounds_do_not_regress():
    assert "SETTLE_MS" not in VOICE and "clearSettle" not in VOICE and \
        "const val MAX_SESSION_MS = 60_000L" in VOICE, \
        "禁止复活第15轮旧的可见延迟退场；0.44 无文字尾包仅能在 UI 已关闭后短暂恢复成草稿"
    assert "listening = false; holding = false; finalizing = true" in VOICE
    assert "const val FINAL_RESULT_WAIT_MS = 1_200L" in VOICE
    assert re.search(r"val voiceArmed = input\.text\.isEmpty\(\) && !busy", CHAT) and \
        "!fieldPending" in CHAT, "第 10 轮闸门在位不挂框（零键盘闪）"
    # 第 19 轮改判：空文本框长按归语音（小米真机症状的正面解法）；有字时仍归系统
    # 复制/粘贴/全选——两头的分工由 input.text.isEmpty() 这一环决定。
    assert re.search(r"enabled = \{[^}]*voiceMode \|\| \(input\.text\.isEmpty\(\) && !keyboardUp\)", CHAT), \
        "空文本框长按归语音、有字归系统复制/粘贴——活门控"
    assert "NoopTextToolbar" not in CHAT and "PopupTextToolbar" in CHAT, \
        "工具条第 15 轮起是系统 PopupMenu 壳，Noop 空壳不许复活"
    assert "fun stashIme()" in CHAT and "for (i in 1..4)" in CHAT
    assert "getWindowVisibleDisplayFrame" in VOICE and "getLocationOnScreen" in VOICE
    assert "换个语音引擎" in CHAT and "ENGINE_DEAD_CODES" in VOICE
    assert "ACTION_RECOGNIZE_SPEECH" not in CHAT


def test_release_notes_brief_format():
    doc = _read(RELEASE_DOC)
    allowed = {"修复了什么", "优化了什么", "新增了什么"}
    heads = re.findall(r"^##\s*(.+?)\s*$", doc, flags=re.M)
    assert heads and set(heads) <= allowed, \
        "更新日志三段式（第 12 轮钦定延续）：没有的不写，解释性段落禁止"
    assert not re.search(r"怎么修|根因|教训", doc), "简版口径：只报结果，不展开过程"
