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
    assert 'label = "发送消息"' in card[send:]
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
    queued = send.split("        if (busy || waitingBehind) {", 1)[1].split("        val draftCapture", 1)[0]
    assert "composerSendLane(" in queued
    assert "namedSession = sessionId.isNotEmpty()" in queued
    assert "sameActiveScope = outgoingPreflight.activeTicket?.scope == origin" in queued
    assert "relayQueue.enqueue(" in queued
    assert "if (lane == ComposerSendLane.ENQUEUE_PAUSED) relayQueue.pause(key)" in queued
    assert queued.index("relayQueue.enqueue(") < queued.index("composer.accepted(queuedDraftCapture, intent.text, intent.attachments)")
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
    assert "showStop = stopRetry != null || stopReplacement != null || composerStopOwner != null" in render
    for action, cap in (("retry", "Retry"), ("replacement", "Replacement")):
        assert f"{action}Active?.second === it" in render
        assert f"{action}Active?.first == composerStopTicket && composerStopTicket?.scope == turnScope()" in render
        click = render.split(f"if (stop{cap} != null", 1)[1].split("scope.launch", 1)[0]
        assert f"{action}Stop === stop{cap}" in click
        assert f"{action}Active?.second === stop{cap} && {action}Active?.first == composerStopTicket" in click
        assert "composerStopTicket == outgoingPreflight.activeTicket" in click
        assert "composerStopTicket?.scope == turnScope() && drawerCurrent()" in click


def test_cross_session_pending_retry_requires_current_idle_head():
    retry = CHAT.split("onRetry = {", 1)[1].split("})", 1)[0]
    assert "pendingRetryCurrent() && relayQueue.isPaused(pendingKey)" in retry
    assert "relayQueue.items(pendingKey).firstOrNull() == item" in retry
    assert retry.index("pendingRetryCurrent()") < retry.index("relayQueue.resume(pendingKey)")
    assert "maybeRelay(card.sid, pendingTicket.epoch, normal = true)" in retry
    guard = CHAT.split("fun pendingRetryCurrent()", 1)[1].split("val pendingRows", 1)[0]
    assert "pendingCurrent() && foreground && !busy && !preparingSend" in guard
    assert "!awaitingReplySync && !historyWritesBlocked()" in guard


def test_pending_edit_keeps_position_exact_identity_and_ordinary_draft():
    handler = CHAT.split("onEdit = { text ->", 1)[1].split("onDelete =", 1)[0]
    assert "exactPending()" in handler
    assert "relayQueue.edit(pendingKey, item.id)" in handler
    assert "it.copy(text = text," in handler
    assert "input =" not in handler and "pending =" not in handler
    assert "attachments =" not in handler and "taskFollowup =" not in handler
    assert "sendNow" not in handler and "maybeRelay" not in handler


def test_pending_message_actions_live_in_ordinary_user_bubbles():
    pending = (UI / "PendingChatMessageUi.kt").read_text()
    assert "Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.End" in pending
    assert "scheme.surfaceVariant" in pending and "RoundedCornerShape(24.dp)" in pending
    assert 'onLongClick(label = "待发送消息操作")' in pending
    assert 'ToolBtn("编辑")' in pending and 'ToolBtn("删除")' in pending
    assert 'if (row.canRetry) ToolBtn("重试")' in pending
    assert "row.canEditOrDelete" in pending
    assert 'label = "立即插话"' not in CHAT and 'label = "编辑排队消息"' not in CHAT


def test_pending_rows_have_no_live_reorder_or_interrupt_controls():
    pending = (UI / "PendingChatMessageUi.kt").read_text()
    assert "items(pendingRows," in CHAT
    assert "QueueStrip(" not in CHAT and "queueNowConfirm" not in CHAT
    assert "onReorder = {" not in CHAT
    assert "onShowNow = {" not in CHAT
    assert "Modifier.messageLongPress(item.id to item.text)" in pending
    assert 'onLongClick(label = "待发送消息操作")' in pending
    assert 'ToolBtn("编辑")' in pending and 'ToolBtn("删除")' in pending
    assert 'if (row.canRetry) ToolBtn("重试")' in pending
    assert "立即插话" not in pending and "暂停队列" not in pending
    assert "projectPendingChatRows(relayQueue.items(pendingKey)" in CHAT


def test_stream_done_recovers_canonical_history_without_replaying_a_mutation():
    block = CHAT.split("// The server already persisted a normally completed stream.", 1)[1].split("} else if (localUserRowId != null) {", 1)[0]
    assert block.count("refreshMessageMetadata(scopedRead = settledScope)") == 2
    assert "persist(" not in block and "sendNow(" not in block
    assert "mine() && settledScope.current() && !historyWritesBlocked()" in block
    assert "canonicalHistoryMatchesThisTurn(doneId," in CHAT


def test_pending_status_is_per_message_and_never_fake_delivery_or_token_count():
    pending = (UI / "PendingChatMessageUi.kt").read_text()
    assert 'PendingChatPhase.WAITING -> "等待发送"' in pending
    assert 'PendingChatPhase.CLAIMED -> "发送中"' in pending
    assert 'PendingChatPhase.RETRY_REQUIRED -> if (row.canRetry) "等待重试" else "等待确认"' in pending
    assert "已送达" not in pending and "已读" not in pending and 'Text("+${item.k}K"' not in pending
    assert 'ToolBtn("重试")' in pending and 'if (row.canRetry)' in pending


def test_no_global_queue_header_pause_resume_priority_or_reorder_entry():
    for removed in ("private fun QueueStrip(", "QueueDrag(", "QueueConfirmation(",
                    "queueNowConfirm", "fun sendQueuedNow(", "relayQueueVm.reserveInterrupt(",
                    "head = false", 'label = "立即插话"', 'label = "暂停队列"'):
        assert removed not in CHAT
    assert "items(pendingRows," in CHAT
    assert "relayQueueVm.claim(item, QueueOrigin(relayIdentity, navigation.capture(), key), head = true)" in CHAT
    assert "resolveRelayTerminal(sid, epoch, verifiedTerminal, operation," in CHAT
    assert "if (pendingRetryCurrent() && relayQueue.isPaused(pendingKey)" in CHAT
    assert "relayQueue.items(pendingKey).firstOrNull() == item" in CHAT


def test_remaining_inline_controls_keep_48dp_touch_targets():
    ghost = CHAT.split("private fun GhostCircleButton(", 1)[1].split("private fun ActionPill(", 1)[0]
    assert "Box(Modifier.size(48.dp).clip(CircleShape)" in ghost
    assert "clickable(role = Role.Button" in ghost
    tool = (UI / "ConversationPresentation.kt").read_text().split("internal fun ToolBtn(", 1)[1].split("internal fun StreamingBubble(", 1)[0]
    assert "heightIn(min = 48.dp).widthIn(min = 48.dp)" in tool
    assert "clickable(enabled = enabled, role = Role.Button, onClick = onClick)" in tool
    pending = (UI / "PendingChatMessageUi.kt").read_text()
    assert 'if (mutable && menuOpen)' in pending
    assert 'if (row.canRetry) ToolBtn("重试")' in pending


def test_normal_enqueue_uses_visible_queue_as_ack_without_composer_status_line():
    admission = CHAT.split("if (lane == ComposerSendLane.ENQUEUE_PAUSED) relayQueue.pause(key)", 1)[1]
    admission = admission.split("val draftCapture = composer.capture()", 1)[0]
    assert "composer.accepted(queuedDraftCapture, intent.text, intent.attachments)" in admission
    assert 'setStatus(if (lane == ComposerSendLane.ENQUEUE_PAUSED)' in admission
    assert '"另一会话仍在生成，结束后可继续发送" else "")' in admission
    assert "已加入接力队列" not in admission
