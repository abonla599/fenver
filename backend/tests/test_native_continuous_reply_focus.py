"""Continuous reply focus keeps its scoped draft and never invents a thread."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
HOST = (UI / "ChatUi.kt").read_text()
BOOK = (UI / "ConversationDraftBook.kt").read_text()
VM = (UI / "ComposerViewModel.kt").read_text()
THREAD = (UI / "ReplyThreadProjection.kt").read_text()
PRESENTATION = (UI / "ConversationPresentation.kt").read_text()


def test_repeat_quote_retains_focus_and_keyboard_until_explicit_exit():
    send = HOST.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    accepted = send.split("onAccepted = {", 1)[1].split("onUndispatched = {", 1)[0]
    assert "replyLease?.let(composerVm.reply::clear)" not in accepted
    assert "replyTo = reply" in send
    assert "messages = messages + acceptedUserRow" in accepted
    assert "if (reply != null) {\n                        awaitingReplySync = true" in accepted
    assert "else {\n                        runCatching { stashIme() }" in accepted
    assert "composer.isReplyActive(replySid, reply.message_ref)" in send
    assert "currentReply() === replyLease" in send
    assert "replyScope?.current() == true" in send
    assert "if (reply != null && (busy || streamVisible))" in send
    assert "reconcileCanonicalReplyHistory(snapshot, messages, detail.messages, taskResultScope," in HOST
    assert "expectedReplyRef = replyRef, expectedReplyUserRef = replyUserReceipt" in HOST


def test_reply_draft_is_separate_and_late_recovery_is_bound_to_captured_bucket():
    assert "ReplyKey(val sessionId: String, val messageRef: String)" in BOOK
    assert "activate(replies.getOrPut(key, create))" in BOOK
    assert "activate(ordinaryBucket())" in BOOK
    activation = BOOK.split("private fun activate(", 1)[1].split("val active:", 1)[0]
    assert activation.index("if (readActive() === bucket) return") < activation.index("bucket.state.renewEditorLease()")
    assert activation.index("bucket.state.renewEditorLease()") < activation.index("writeActive(bucket)")
    assert "mutableStateOf<DraftEditorActivation<TextFieldValue, AttItem>?>(null)" in VM
    assert "{ selected.value?.bucket }, { selected.value = DraftEditorActivation(it) }" in VM
    assert "val lease: Any = bucket.state.editorLease" in BOOK
    assert "(named.values + replies.values + local).sumOf" in BOOK
    assert "replies.keys.filter { it.sessionId == id }" in BOOK
    assert "if (it == null) composer.closeReply()" in VM
    assert "composer.selectReply(origin.navigation.sessionId, target.message_ref)" in VM
    assert "val sendBucket = composer.active" in HOST
    assert "sendBucket.state.owns(draftCapture)" in HOST


def test_thread_restores_only_explicit_related_rows_and_never_lies_about_attachments():
    assert "row.replyTo?.message_ref == ref" in THREAD
    assert "row.replyTo.role == target.role" in THREAD
    assert "row.replyUserRef in directUserRefs" in THREAD
    assert "if (expectedUserRef in known) return false" in THREAD
    assert "pending.localSend?.serverUserRef != expectedUserRef" in THREAD
    assert "!canonicalReceiptRef(expectedUserRef)" in THREAD
    assert "sameReplyTargetIdentity(priorTarget, target)" in THREAD
    assert "it.messageRef == expectedUserRef" in THREAD
    assert "relatedReplyRows(card.msgs, focusMessage)" in HOST
    assert "liveText = if (awaitingReplySync && streamVisible)" in HOST
    assert "streamApproval == null" in HOST
    assert "ToolBtn(\"退出引用回复\", icon = FenverIcon.Close" in PRESENTATION
    assert 'if (receiptPending) Text(if (pendingConfirmation) "发送未确认" else "发送中"' in PRESENTATION
    assert "AttPreview(a, thumbnailCache, thumbnailIdentity, thumbnailCurrent(row))" in PRESENTATION
