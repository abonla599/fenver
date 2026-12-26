"""Actual Android call sites must respect explicit per-conversation scroll intent."""
from pathlib import Path
import re

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
POLICY = (UI / "ChatScrollFollowPolicy.kt").read_text()


def test_all_host_scrolls_have_owner_navigation_and_user_intent_gate():
    assert "remember(navigationStore, sessionId, sessionEpoch) { navigation.capture() }" in CHAT
    assert "remember(scrollOrigin) { ChatScrollFollowPolicy() }" in CHAT
    scope = CHAT.split("fun scrollScopeCurrent()", 1)[1].split("fun historyTailVisible()", 1)[0]
    assert "navigation.current(scrollOrigin, ::identityCurrent)" in scope
    assert "Prefs.requestIdentity() == catalogIdentity" in scope
    wrapper = CHAT.split("suspend fun withFollowScroll(", 1)[1].split("val historyFollowConnection", 1)[0]
    assert "scrollFollow.beginProgrammatic(listState.isScrollInProgress, explicitJump)" in wrapper
    assert "finally" in wrapper and "scrollFollow.endProgrammatic()" in wrapper
    assert "launch(start = CoroutineStart.UNDISPATCHED)" in wrapper and "motion.join()" in wrapper
    calls = re.findall(r"listState\.scrollToItem\([^\n]+?\)", CHAT)
    gated = re.findall(r"withFollowScroll(?:\(explicitJump = true\))? \{\s*listState\.scrollToItem\([^\n]+?\)", CHAT)
    assert len(calls) == len(gated) == 6


def test_layout_change_or_long_tail_index_never_grants_follow_permission():
    assert "lastVisible < total - 2" not in CHAT
    assert "source == NestedScrollSource.Drag && scrollScopeCurrent()" in CHAT
    assert "scrollFollow.userDrag(available.y)" in CHAT
    assert "else scrollFollow.observeScrollStopped(historyTailVisible())" in CHAT
    assert "if (!manualMotion || programmatic != 0) return" in POLICY
    assert "following = towardTail && atTail" in POLICY
    settle = CHAT.split("LaunchedEffect(messages.size, streamActive, streamTraceStats.size, streamTraceStats.chars, busy, scrollFollow)", 1)[1].split("LaunchedEffect(streamActive, scrollFollow)", 1)[0]
    assert settle.count("scrollFollow.allowsAutomatic(listState.isScrollInProgress)") >= 3
    assert "repeat(MAX_BOTTOM_CORRECTIONS)" in settle
    stream = CHAT.split("LaunchedEffect(streamActive, scrollFollow)", 1)[1].split("// 最后一项底边", 1)[0]
    assert "delay(STREAM_FOLLOW_MS)" in stream
    assert "scrollFollow.allowsAutomatic(listState.isScrollInProgress)" in stream


def test_accepted_explicit_send_and_return_button_rearm_but_relay_does_not():
    send = CHAT.split("fun sendNow(", 1)[1].split("fun sendComposer", 1)[0]
    assert "val scrollRevisionAtClick = scrollFollow.revision" in send
    assert "val revealQueued = scrollScopeCurrent() && scrollFollow.requestFollowIfUnchanged(scrollRevisionAtClick)" in send
    assert "if (queuedItem == null && scrollScopeCurrent() &&" in send
    assert "scrollFollow.requestFollowIfUnchanged(scrollRevisionAtClick)" in send
    arrow = CHAT.split('label = "回到底部"', 1)[1].split("if (focusMessage != null)", 1)[0]
    assert "scrollFollow.requestFollow()" in arrow
    assert "withFollowScroll(explicitJump = true)" in arrow
