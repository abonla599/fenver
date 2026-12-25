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


def test_queue_edit_moves_exact_payload_back_to_current_empty_composer():
    handler = CHAT.split("onEdit = { item ->", 1)[1].split("onReorder =", 1)[0]
    assert "if (queueCurrent() && composerRenderCurrent())" in handler
    assert "input.text.isNotEmpty() || composer.rows.isNotEmpty()" in handler
    assert "currentReply() != null || preparingSend || voice.listening || voice.finalizing" in handler
    assert "} else if (relayQueue.take(qKey, item))" in handler
    assert handler.index("relayQueue.take(qKey, item)") < handler.index("input = TextFieldValue(item.text")
    assert "pending = item.attachments" in handler
    assert "fieldPending = true" in handler
    assert "sendNow" not in handler and "maybeRelay" not in handler
    assert "val k = roundK(Api.estimateTokens(t)).coerceAtLeast(1)" in CHAT
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    assert "onEdit(item)" in strip
    assert "BasicTextField(" not in strip


def test_queue_item_actions_are_compact_right_aligned_and_accessible():
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    assert 'ActionPill("编辑"' not in strip and 'ActionPill("删除"' not in strip
    assert "Column(Modifier.weight(1f)" in strip
    assert 'label = "编辑排队消息"' in strip and 'label = "删除排队消息"' in strip
    assert "FenverIcon.ArrowUp" in strip and "FenverIcon.Edit" in strip and "FenverIcon.Trash" in strip
    assert strip.index("Column(Modifier.weight(1f)") < strip.index('label = "立即插话"') < strip.index('label = "编辑排队消息"') < strip.index('label = "删除排队消息"')
    assert "onDelete(item.id)" in strip and "onShowNow(item)" in strip
    assert 'Text("立即插话"' not in strip and "maxLines = 1, overflow = TextOverflow.Ellipsis" in strip


def test_drag_commit_is_session_scoped_and_only_on_valid_gesture_release():
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    handler = CHAT.split("onReorder = { expected, itemId, target ->", 1)[1].split("onDelete =", 1)[0]
    assert "if (queueItems.isNotEmpty()) key(queueIdentity, queueTicket)" in CHAT
    assert "queueCurrent() && relayQueue.move(qKey, expected, itemId, target)" in handler
    assert "detectDragGesturesAfterLongPress(" in strip
    drag = strip.split("onDrag = {", 1)[1].split("onDragEnd =", 1)[0]
    assert "latestReorder" not in drag
    assert "d.expected != latestItems" in drag
    end = strip.split("onDragEnd = {", 1)[1].split("onDragCancel =", 1)[0]
    assert "d.expected == latestItems" in end
    assert "latestReorder(d.expected, item.id, d.target(rowHeight, scroll.value))" in end
    assert "onDragCancel = { drag = null }" in strip
    assert 'CustomAccessibilityAction("向前移动")' in strip
    assert 'CustomAccessibilityAction("向后移动")' in strip


def test_stream_done_recovers_canonical_history_without_replaying_a_mutation():
    block = CHAT.split("// The server already persisted a normally completed stream.", 1)[1].split("} else if (persist(messages, settledScope)", 1)[0]
    assert block.count("refreshMessageMetadata(scopedRead = settledScope)") == 2
    assert "persist(" not in block and "sendNow(" not in block
    assert "mine() && settledScope.current() && !historyWritesBlocked()" in block
    assert "canonicalHistoryMatchesThisTurn(doneId," in CHAT


def test_queue_only_shows_resume_when_needed_and_no_misleading_token_roundup():
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    assert 'label = if (paused) "继续发送" else "暂停队列"' in strip
    assert 'FenverIcon(if (paused) FenverIcon.Play else FenverIcon.Pause' in strip
    assert 'fill = if (paused) scheme.primaryContainer else scheme.surfaceVariant' in strip
    assert 'Text("已暂停"' not in strip
    assert 'Text("+${item.k}K"' not in strip
    assert 'fill = scheme.surfaceVariant, label = "编辑排队消息"' in strip
    assert 'fill = scheme.surfaceVariant, label = "删除排队消息"' in strip


def test_queue_header_is_semantic_only_and_first_row_owns_one_inline_toggle():
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    surface, rows = strip.split("items.forEachIndexed", 1)
    assert 'stateDescription = if (paused) "${items.size} 条待发送，已暂停"' in surface
    assert 'Text(' not in surface
    assert 'ActionPill(' not in strip
    assert "val hasQueueControl = index == 0" in rows
    assert rows.count("onClick = onTogglePause") == 1
    assert rows.index("if (hasQueueControl) {") < rows.index("onClick = onTogglePause")
    assert rows.index("onClick = onTogglePause") < rows.index('label = "立即插话"')
    assert "Box(Modifier.fillMaxWidth().height(48.dp)" in rows
    assert ".padding(horizontal = 4.dp, vertical = 2.dp)" in surface


def test_queue_inline_control_keeps_full_touch_targets_outside_drag_zone():
    strip = CHAT.split("private fun QueueStrip(", 1)[1].split("@OptIn", 1)[0]
    ghost = CHAT.split("private fun GhostCircleButton(", 1)[1].split("private fun ActionPill(", 1)[0]
    assert "Box(Modifier.size(48.dp).clip(CircleShape)" in ghost
    assert "clickable(role = Role.Button" in ghost
    assert "val actionWidth = with(LocalDensity.current) { 48.dp.toPx() }" in strip
    assert "actionWidth * (if (hasQueueControl) 4 else 3)" in strip
    assert ".pointerInput(item.id, rowHeight, reservedActionWidth)" in strip
    assert "offset.x < size.width - reservedActionWidth" in strip
    assert "val initial = expected.indexOfFirst { it.id == item.id }" in strip
    # At 320dp, preserve 68dp of first-row preview after 24dp outer margins,
    # 8dp queue padding, 24dp handle, four independent 48dp actions and 4dp text padding.
    assert 320 - 24 - 8 - 24 - 4 * 48 - 4 >= 68


def test_normal_enqueue_uses_visible_queue_as_ack_without_composer_status_line():
    admission = CHAT.split("if (lane == ComposerSendLane.ENQUEUE_PAUSED) relayQueue.pause(key)", 1)[1]
    admission = admission.split("val draftCapture = composer.capture()", 1)[0]
    assert 'input = TextFieldValue("")' in admission
    assert 'setStatus(if (lane == ComposerSendLane.ENQUEUE_PAUSED)' in admission
    assert '"另一会话仍在生成，结束后可继续发送" else "")' in admission
    assert "已加入接力队列" not in admission
