"""Source entrypoint contract: ordinary metadata refresh is scoped and cannot rebind stale rows."""
from pathlib import Path

UI_PATH = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt"
UI = UI_PATH.read_text()
PROJECTION = UI_PATH.with_name("MessageHistoryProjection.kt").read_text()


def test_metadata_reconciliation_is_scoped_and_ordered():
    body = UI.split("suspend fun refreshMessageMetadata(", 1)[1].split("/* 轻量整理", 1)[0]
    assert "if (!hostCurrent() || !requestScope.current() || sid != sessionId || epoch != sessionEpoch ||" in body
    assert "detail.session_id != sid) return false" in body
    assert "val snapshot = messages.filter { !it.transient }" in body
    assert body.index("detail.session_id != sid) return false") < body.index("reconcileMessageMetadata(snapshot, messages, detail.messages, taskResultScope)")
    assert "MetadataReconciliation.Stale -> return false" in body
    assert body.index("detail.session_id != sid) return false") < body.index("reconcileCanonicalReplyHistory(snapshot, messages, detail.messages, taskResultScope,")
    assert "if (canonicalReplyScope != null) {" in body
    assert PROJECTION.index("if (current.filter { !it.transient } != snapshot)") < PROJECTION.index("val match = matchMessageMetadata(")
    assert PROJECTION.index("if (match == null) return conflict()") < PROJECTION.index("val metadata = matchedStored.zip(snapshot)")
    assert "local.localId to if (match[index]) remote else null" in PROJECTION
    assert "local.copy(messageRef = remote?.message_ref, reaction = remote?.reaction," in PROJECTION
    assert "replyTo = remote?.reply_to, replyUserRef = remote?.reply_user_ref," in PROJECTION
    assert "if (messages != projection.rows) messages = projection.rows" in body


def test_stale_refs_and_reply_draft_are_invalidated_until_reopen():
    assert "var metadataRefreshBlocked by remember(identityId, Prefs.baseUrl, sessionEpoch, sessionId)" in UI
    body = UI.split("suspend fun refreshMessageMetadata(", 1)[1].split("/* 轻量整理", 1)[0]
    assert "(canonicalReplyScope == null && metadataRefreshBlocked)" in body
    conflict = body.split("is MetadataReconciliation.Conflict -> {", 1)[1].split("is MetadataReconciliation.Matched", 1)[0]
    assert "metadataRefreshBlocked = true" in conflict
    assert "messages = projection.rows" in conflict
    invalidation = PROJECTION.split("internal fun invalidateCanonicalMessageMetadata(", 1)[1].split("internal fun reconcileCanonicalReplyHistory(", 1)[0]
    assert "MetadataReconciliation.Conflict(invalidateCanonicalMessageMetadata(current))" in PROJECTION
    assert "if (it.transient) it else it.copy(messageRef = null, reaction = null, replyTo = null, replyUserRef = null, createdAtMillis = null)" in invalidation
    assert "composerVm.reply.clearCurrent(currentQuoteOrigin())" in conflict
    assert "return false" in conflict


def test_proven_disagreement_blocks_all_history_replacements_and_sends():
    guard = UI.split("fun historyWritesBlocked()", 1)[1].split("fun allowHistoryWrite()", 1)[0]
    assert "metadataRefreshBlocked || historyAwaitingLoad == (sessionId to sessionEpoch)" in guard
    persist = UI.split("suspend fun persist(", 1)[1].split("suspend fun refreshMessageMetadata(", 1)[0]
    assert persist.index("if (!messageScope.current() || !allowHistoryWrite()) return false") < persist.index("Api.replaceMessages(")
    send = UI.split("fun sendNow(", 1)[1].split("fun maybeRelay(", 1)[0]
    assert send.index("if (!sameRequest() || !allowHistoryWrite())") < send.index("if (busy || waitingBehind)")
    assert send.index("if (!stillPreparing()) return@launch", send.index("ensureSession(")) < send.index("composer.accepted(draftCapture, intent.text, intent.attachments)", send.index("ensureSession("))
    assert "!historyWritesBlocked()" in send
    assert "!awaitingReplySync && !historyWritesBlocked()" in UI  # editableRow gate
    regen = UI.split("onRegen = {", 1)[1].split("onFeedback =", 1)[0]
    assert "retryOffer === offer && editableRow()" in regen
    assert "replaceAnswered(answered, answered.lease.ref, ::currentRow)" in regen
    v1 = UI.split("fun retryUnanswered(", 1)[1].split("fun replaceAnswered(", 1)[0]
    v2 = UI.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    for route in (v1, v2):
        assert "!allowHistoryWrite()" in route
        assert "outgoingPreflight.lockHistoryAfterMutation(ticket)" in route
        assert "persist(" not in route and "streamInto(" not in route
    assert "historyRows() != offer.snapshot" in v2
    assert v2.index("confirmedAnswerReplacementRows(") < v2.index("messages = rows")
    assert "if (rows == null)" in v2 and "historyWriteStatus()" in v2
    mutation = UI.split("suspend fun applyHistoryMutation(", 1)[1].split("/* app.js stop()", 1)[0]
    assert "if (!persist(next, runScope)) return false" in mutation
    assert "outgoingPreflight.lockHistoryAfterMutation(operation)" in mutation


def test_reopen_unlocks_after_success_without_clearing_composer_and_keeps_queue():
    reopen = UI.split("fun openSession(id: String)", 1)[1].split("// 抽屉拉开", 1)[0]
    nav = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/SessionNavigation.kt").read_text()
    assert reopen.index("navigation.beginRead(id)") < reopen.index("Api.getSession(request.sessionId, catalogIdentity)")
    assert "loading = true, historyAwaitingLoad = id to next" in nav
    assert nav.index("if (detail.sessionId != ticket.sessionId)") < nav.index("historyAwaitingLoad = null")
    failed = nav.split("catch (e: Exception)", 1)[1].split("if (detail.sessionId", 1)[0]
    assert "historyAwaitingLoad = null" not in failed
    assert "input =" not in reopen and "pending =" not in reopen
    assert "sendQueuedNow(" not in UI and "head = false" not in UI
    relay = UI.split("fun maybeRelay(", 1)[1].split("// Only the exact finished turn", 1)[0]
    assert relay.index("!allowHistoryWrite()", relay.index("scope.launchRelayHandoff {")) < relay.index("relayQueueVm.claim(item, QueueOrigin(relayIdentity, navigation.capture(), key), head = true)")
    forced = UI.split("afterStreamEnd = {", 1)[1].split("/* ---------------- 按住说话", 1)[0]
    assert "resolveRelayTerminal(sid, epoch, verifiedTerminal, operation," in forced
    assert "navigationCurrent = { origin -> navigation.current(origin.ticket, ::identityCurrent) }" in forced
    assert "historyWritesBlocked = ::historyWritesBlocked" in forced
    terminal = UI_PATH.with_name("RelayTerminalCoordinator.kt").read_text()
    assert "navigationCurrent(origin) && !historyWritesBlocked() && verifiedTerminal" in terminal
    assert "relayQueue.retain(origin.key, claim.item)" in terminal

    buckets = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/RelayQueueBuckets.kt"
    retain = buckets.read_text().split("fun retain(", 1)[1].split("fun takeHead(", 1)[0]
    assert "listOf(item) + rest" in retain and "pause(key)" in retain
