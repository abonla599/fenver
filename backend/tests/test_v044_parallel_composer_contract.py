"""Source wiring for the independently testable send-lane / foreground-stop policy.

This contract does not claim a frame timing or phone/IME result; real Android
verification is a separate gate. Kotlin policy tests execute the state matrix.
"""
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()


def assert_separate_controls(source):
    card = source.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    stop = card.index("if (showStop) {")
    attach = card.index("GhostCircleButton(onClick = onToggleAttach")
    send = card.index("if (canSend && expanded && sendLane != ComposerSendLane.BLOCKED)")
    # The closing brace of the Stop branch precedes the separate attachment
    # control, not an else block containing attachment and Send.
    assert stop < attach < send
    assert 'label = "停止生成"' in card[stop:attach]
    assert "} else {" not in card[stop:attach]
    assert 'Text("停止"' not in card
    assert '"发送消息" else "加入接力队列"' in card[send:]
    assert card.count("GhostCircleButton(onClick = onToggleAttach") == 1
    assert card.count("GhostCircleButton(onClick = onStop") == 1
    assert card.count("GhostCircleButton(onClick = onSend") == 1


def test_stop_is_not_the_only_busy_control():
    assert_separate_controls(CHAT)
    with pytest.raises(AssertionError):
        assert_separate_controls(CHAT.replace("if (showStop) {", "if (showStop) {", 1).replace(
            '}\n                        GhostCircleButton(onClick = onToggleAttach',
            '} else {\n                        GhostCircleButton(onClick = onToggleAttach', 1))


def test_manual_queue_never_claims_cancellation_and_preserves_remaining_draft():
    send = CHAT.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    queued = send.split("        if (busy) {", 1)[1].split("        val draftCapture", 1)[0]
    assert "composerSendLane(" in queued
    assert "namedSession = sessionId.isNotEmpty()" in queued
    assert "sameActiveScope = outgoingPreflight.activeTicket?.scope == origin" in queued
    assert "relayQueue.enqueue(" in queued
    assert "if (lane == ComposerSendLane.ENQUEUE_PAUSED) relayQueue.pause(key)" in queued
    assert queued.index("relayQueue.enqueue(") < queued.index("pending = emptyList()")
    assert queued.index("val lane = composerSendLane(") < queued.index("relayQueue.enqueue(")
    assert "stopNow()" not in queued and "cancelStreamRun(" not in queued
    assert "if (queuedItem != null) { retainUnsentQueue(); return }" in queued
    assert "if (voiceSource != null && (busy || streamVisible))" in send


def test_stop_control_rechecks_exact_render_owner_and_scope_before_action():
    render = CHAT.split("val composerStopTicket", 1)[1].split("voiceMod = voiceHoldMod", 1)[0]
    assert "composerOwnsStop(composerStopTicket, outgoingPreflight.phase, turnScope())" in render
    assert "it.sessionId == sessionId && it.epoch == sessionEpoch" in render
    assert "composerStopTicket == outgoingPreflight.activeTicket" in render
    assert "actions.current(composerStopOwner)" in render
    assert "showStop = composerStopOwner != null" in render


def test_cross_session_paused_queue_cannot_be_resumed_by_the_old_turn():
    toggle = CHAT.split("onTogglePause = {", 1)[1].split("onEdit =", 1)[0]
    guard = "if (busy && outgoingPreflight.activeTicket?.scope != turnScope())"
    assert guard in toggle
    assert toggle.index(guard) < toggle.index("relayQueue.resume(qKey)")
    assert "if (!busy) maybeRelay(sessionId, sessionEpoch, normal = true)" in toggle


def test_rejected_queue_edit_keeps_draft_and_cannot_trigger_dispatch():
    handler = CHAT.split("onEdit = { id, text ->", 1)[1].split("onDelete =", 1)[0]
    assert "if (!queueCurrent()) false" in handler
    assert "val saved = relayQueue.edit(qKey, id) {" in handler
    assert "it.copy(text = text, k = roundK(Api.estimateTokens(text)).coerceAtLeast(1))" in handler
    # Queue creation and editing use the exact same original round-to-K policy.
    assert "val k = roundK(Api.estimateTokens(t)).coerceAtLeast(1)" in CHAT
    assert "private fun roundK(tokens: Int): Int = Math.round(tokens / 1000.0).toInt()" in CHAT
    assert "if (!saved) setStatus(" in handler
    assert "saved" in handler and "sendNow" not in handler and "maybeRelay" not in handler
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    # Both IME Done and the visible Save button leave the editor open on failure.
    assert strip.count("if (onEdit(item.id, draft.trim())) editingId = null") == 2
    assert "onEdit: (String, String) -> Boolean" in strip

def test_queue_item_actions_are_compact_right_aligned_and_accessible():
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    assert 'ActionPill("编辑"' not in strip and 'ActionPill("删除"' not in strip
    assert "Column(Modifier.weight(1f)" in strip
    assert 'label = "编辑排队消息"' in strip and 'label = "删除排队消息"' in strip
    assert "FenverIcon.Edit" in strip and "FenverIcon.Trash" in strip
    assert strip.index("Column(Modifier.weight(1f)") < strip.index('label = "编辑排队消息"') < strip.index('label = "删除排队消息"')
    assert "onDelete(item.id)" in strip and "latestShowNow(latestItem)" in strip
    assert 'Text("立即插话"' not in strip and 'onLongClick(label = "立即插话")' in strip
