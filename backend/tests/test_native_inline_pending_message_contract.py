"""Pending user bubbles are a local UI projection, not fabricated server history."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
PENDING = (UI / "PendingChatMessageUi.kt").read_text()
PROJECTION = (UI / "OutgoingMessagePresentation.kt").read_text()
HISTORY = (UI / "MessageHistoryProjection.kt").read_text()
PRESENTATION = (UI / "ConversationPresentation.kt").read_text()


def test_pending_intents_are_inline_local_only_and_unique_transition():
    assert "QueueStrip(" not in CHAT and "queueNowConfirm" not in CHAT
    assert "sendQueuedNow(" not in CHAT and "head = false" not in CHAT
    assert "items(pendingRows, key = { \"intent-${it.item.id}\" }" in CHAT
    assert "chatMessageRenderKey(m.localId, m.localSend?.queueIntentId)" in CHAT
    assert 'queueIntentId?.let { "intent-$it" } ?: "local-$localId"' in PROJECTION
    assert "card.msgs.mapNotNull { it.localSend?.queueIntentId }.toHashSet()" in CHAT
    assert "relayDispatch.current(it) && it.origin.identity == pendingIdentity" in CHAT
    assert "it.origin.key == pendingKey && navigation.current(it.origin.ticket, ::identityCurrent)" in CHAT
    assert "claimedId !in acceptedIntentIds" in PROJECTION and "key !in acceptedIntentIds" in PROJECTION
    assert "pendingRows" not in CHAT.split("fun outboundMsgs(", 1)[1].split("fun contextRingInfo", 1)[0]
    assert "pendingRows" not in CHAT.split("suspend fun persist(", 1)[1].split("suspend fun refreshMessageMetadata(", 1)[0]
    assert "UiMsg(" not in PENDING
    assert "等待发送" in PENDING and "发送中" in PENDING
    assert "立即插话" not in PENDING and "暂停队列" not in PENDING


def test_send_receipt_is_not_history_authority_or_retry_permission():
    stream = CHAT.split("fun streamInto(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert "localUserRowId: Long? = null" in stream
    start = stream.split("is ChatEvent.Start -> {", 1)[1].split("is ChatEvent.Content", 1)[0]
    assert "row.localId == localUserRowId && row.role == \"user\"" in start
    assert "row.localSend.observeStart(ev.userMessageRef)" in start
    assert "actions.observeRun(control, ev.runId)" in start
    assert "messageRef =" not in start
    assert "row.localSend.unresolved()" in stream
    assert "canonicalReceiptRef(ref)" in PROJECTION and "id.version() == 4" in PROJECTION
    assert "phase != LocalSendPhase.SENDING" in PROJECTION
    assert "it.messageRef ?: it.localSend?.expectedCanonicalRef()" in HISTORY
    assert "if (match == null) return conflict()" in HISTORY
    assert "localSend = local.localSend?.reconciled()" in HISTORY
    assert 'LocalSendPhase.UNCONFIRMED -> "发送未确认"' in PRESENTATION


def test_pending_edit_retry_and_fifo_do_not_replace_draft_or_mutate_running_turn():
    retry = CHAT.split("onRetry = {", 1)[1].split("})", 1)[0]
    assert "pendingRetryCurrent() && relayQueue.isPaused(pendingKey)" in retry
    assert "relayQueue.items(pendingKey).firstOrNull() == item" in retry
    assert "stopNow(" not in retry and "sendQueuedNow(" not in retry
    assert "maybeRelay(card.sid, pendingTicket.epoch, normal = true)" in retry
    edit = CHAT.split("onEdit = { text ->", 1)[1].split("onDelete =", 1)[0]
    assert "exactPending()" in edit and "relayQueue.edit(pendingKey, item.id)" in edit
    assert "input =" not in edit and "pending =" not in edit
    send = CHAT.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    assert "if (busy || waitingBehind)" in send
    assert "val waitingBehind = queuedItem == null && reply == null" in send
    assert "composer.accepted(queuedDraftCapture, intent.text, intent.attachments)" in send
    assert "!busy && !relayQueue.isPaused(key)" in send
    assert "replyTo = reply, localSend = LocalSendPresentation(queuedItem?.id" in send
    assert "messages = messages + acceptedUserRow" in send
    assert "taskFollowup = validSupplement" in send
