"""Strict quote receipt, unique local render keys and fail-closed history publication."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
HOST = (UI / "ChatUi.kt").read_text()
PROJECTION = (UI / "MessageHistoryProjection.kt").read_text()
THREAD = (UI / "ReplyThreadProjection.kt").read_text()
EVENTS = (UI / "TaskResultIdentity.kt").read_text()
KEY = (UI / "OutgoingMessagePresentation.kt").read_text()


def test_canonical_reference_and_render_identity_are_independent():
    assert "refs.size != refs.toSet().size" in PROJECTION
    assert "throw CanonicalHistoryIntegrityException()" in PROJECTION
    assert "snapshot.map { it.localId }.toSet().size != snapshot.size" in PROJECTION
    assert "chatMessageRenderKey(m.localId, m.localSend?.queueIntentId)" in HOST
    assert 'queueIntentId?.let { "intent-$it" } ?: "local-$localId"' in KEY
    task = EVENTS.split("internal fun validTaskResultRows(", 1)[1].split("internal fun validAutomationRows(", 1)[0]
    assert "row.reply_to == null && row.reply_user_ref == null" in task
    assert 'row.role == "assistant" && !row.isServerEvent' in THREAD


def test_rejected_quote_read_does_not_publish_or_unlock_history_and_no_guessing():
    quote = PROJECTION.split("internal fun reconcileCanonicalReplyHistory(", 1)[1].split("internal sealed interface", 1)[0]
    assert "current.filter { !it.transient } != snapshot" in quote
    assert "catch (_: CanonicalHistoryIntegrityException) { return null }" in quote
    assert "rows.takeIf { hasCanonicalReplyReceipt(snapshot, rows, expectedRef, expectedUserRef) }" in quote
    branch = HOST.split("if (canonicalReplyScope != null) {", 1)[1].split("when (val projection =", 1)[0]
    assert branch.index("expectedReplyRef, expectedReplyUserRef) ?: return false") < branch.index("messages = rows") < branch.index("awaitingReplySync = false")
    assert "!canonicalReceiptRef(expectedUserRef)" in THREAD
    assert "pending.localSend?.serverUserRef != expectedUserRef" in THREAD
    assert "sameReplyTargetIdentity(priorTarget, target)" in THREAD
    assert "pendingQuotedUser(row) ||" in THREAD
    assert "row.localSend.phase != LocalSendPhase.CANONICAL" in THREAD
    assert "if (expectedUserRef in known) return false" in THREAD
    assert "canonicalQuotedAnswerMatchesReceipt(latestCanonical, replyRef, replyUserReceipt)" in HOST
    assert "answer.replyUserRef == acceptedUserRef" in THREAD
    assert "!answer.transient && !answer.isServerEvent" in THREAD


def test_only_same_session_failed_integrity_reopen_can_retain_nonactionable_prior_rows():
    open_session = HOST.split("fun openSession(id: String)", 1)[1].split("// 抽屉拉开", 1)[0]
    assert "priorSameSessionRows = messages.takeIf { id == sessionId && !sessionLoading }" in open_session
    failed = open_session.split("is SessionReadOutcome.Failed -> {", 1)[1].split("SessionReadOutcome.Stale", 1)[0]
    assert "outcome.error is CanonicalHistoryIntegrityException && priorSameSessionRows != null" in failed
    assert "navigation.current(ticket, ::identityCurrent) && drawerCurrent()" in failed
    assert "messages = invalidateCanonicalMessageMetadata(priorSameSessionRows)" in failed
    assert "historyAwaitingLoad = null" not in failed
    invalidation = PROJECTION.split("internal fun invalidateCanonicalMessageMetadata(", 1)[1].split("internal fun reconcileCanonicalReplyHistory(", 1)[0]
    assert "messageRef = null, reaction = null, replyTo = null, replyUserRef = null, createdAtMillis = null" in invalidation
