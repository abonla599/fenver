"""Actual ChatUi preflight wiring; fake JVM tests exercise the same production reservation."""
from pathlib import Path
import re
import pytest

DIR = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (DIR / "ChatUi.kt").read_text()
STATE = (DIR / "StreamTurnLifecycle.kt").read_text()


def assert_preflight_contract(chat, state):
    send = chat.split("fun sendNow(", 1)[1].split("/* 接力（网页 maybeRelay", 1)[0]
    assert "val origin = turnScope()" in send and "val originNavigation = voiceSource?.navigation ?: navigation.capture()" in send
    assert send.index("if (preparingSend)") < send.index("if (busy || waitingBehind) {")
    assert "val intent = OutgoingIntent.capture(t, queuedItem?.attachments ?: pending, reply?.message_ref)" in send
    assert send.index("OutgoingIntent.capture(") < send.index("outgoingPreflight.reserve(") < send.index("scope.launch(start = CoroutineStart.UNDISPATCHED)")
    assert "val draftAtClick = draftCapture.value" in send and "val historyAtClick = messages" in send
    assert "hostCurrent() && outgoingPreflight.canPublish(it, turnScope())" in send
    assert "(queuedItem == null || foreground)" in send
    assert "loadModelsNow(::stillPreparing)" in send and "if (!stillPreparing()) return@launch" in send
    assert "outgoingPreflight.bindCreatedSession(previous, turnScope(), created)" in send
    assert "messages != historyAtClick || currentProvider()?.id != provider.id" in send
    assert "if (queuedItem == null && (composer.hasUnready || !intent.attachments.all { it in pending }))" in send
    accepted = send.split("onAccepted = {", 1)[1].split("finally {", 1)[0]
    assert 'val acceptedUserRow = UiMsg("user", intent.text, attachments = intent.attachments,' in send
    assert "replyTo = reply" in send
    assert "messages = messages + acceptedUserRow" in accepted
    assert "composer.accepted(draftCapture, intent.text, intent.attachments)" in accepted
    assert "val draftCapture = composer.capture()" in send
    assert "if (queuedItem == null)" in accepted
    assert "replyLease?.let(composerVm.reply::clear)" not in accepted and "awaitingReplySync = true" in accepted
    assert "else {\n                        runCatching { stashIme() }" in accepted
    assert "finally" in send and "outgoingPreflight.abandonPreparation(it)" in send
    assert "if (!accepted) {" in send and "retainUnsentQueue()" in send
    assert "relayQueueVm.restore(claim)" in send
    assert "relayQueueVm.restore(claim)" in send
    stream = chat.split("fun streamInto(", 1)[1].split("/* app.js stop()", 1)[0]
    assert stream.index("navigation.capture()") < stream.index("outgoingPreflight.beginOpening(operation, turnScope())")
    assert stream.index("outgoingPreflight.beginOpening(operation, turnScope())") < stream.index("scope.launch(start = CoroutineStart.UNDISPATCHED)")
    assert stream.index("scope.launch(start = CoroutineStart.UNDISPATCHED)") < stream.index("prelaunch.invokeAccepted(onAccepted)") < stream.index("prelaunch.markStarted") < stream.index("Api.streamChat(")
    assert "val operation = preparation ?: outgoingPreflight.reserve(" in stream
    assert "val ownJob = checkNotNull(coroutineContext[Job])" in stream
    assert "fun mine() = navigation.current(navigationAtSend, ::identityCurrent)" in stream
    assert "val outbound = appendAttachmentOnlyAcceptedUser(outboundMsgs(pid.orEmpty()), freshUser)" in stream
    assert "Api.chatPayload(pid, pid, outbound, atts, sidAtSend," in stream
    # Only blank draft may be created/rebound by send; navigation still validates both awaits.
    ensure = chat.split("suspend fun ensureSession(", 1)[1].split("/* app.js pullFromHistory", 1)[0]
    assert "if (onCreatedForSend != null && sessionId.isNotEmpty())" in ensure
    assert ensure.index("navigation.current(ticket, ::identityCurrent)") < ensure.index("onCreatedForSend(created.session_id)") < ensure.index("sessionId = created.session_id")
    relay = chat.split("fun maybeRelay(", 1)[1].split("// Only the exact finished turn", 1)[0]
    assert "busy || preparingSend" in relay
    assert "sendNow(item.text, reply = null, queuedDispatch = claim)" in relay
    # Inline edit can mutate text only on the exact still-pending item.
    # It cannot borrow/replace composer attachments or dispatch a request.
    edit = chat.split("onEdit = { text ->", 1)[1].split("onDelete =", 1)[0]
    assert "fun exactPending() = pendingCurrent() && item in relayQueue.items(pendingKey)" in chat
    assert "if (!exactPending()" in edit
    assert edit.index("if (!exactPending()") < edit.index("relayQueue.edit(pendingKey, item.id)")
    assert "it.copy(text = text," in edit
    assert "pending =" not in edit and "input =" not in edit
    assert "attachments =" not in edit and "taskFollowup =" not in edit
    assert "sendNow(" not in edit
    assert "sendNow(result.claim.item.text, reply = null, queuedDispatch = result.claim)" in chat
    assert "OutgoingIntent(text, attachments.toList(), replyRef)" in state
    assert "fun handoffPreparation(" in state and "fun abandonPreparation(" in state


def test_stage4a_source_reserves_before_suspension_and_preserves_drafts():
    assert_preflight_contract(CHAT, STATE)
    for before, after in (
        ("OutgoingIntent.capture(t, queuedItem?.attachments ?: pending, reply?.message_ref)", "OutgoingIntent.capture(t, pending, null)"),
        ("outgoingPreflight.reserve(origin", "noReservation(origin"),
        ("hostCurrent() && outgoingPreflight.canPublish(it, turnScope())", "true"),
        ("loadModelsNow(::stillPreparing)", "loadModelsNow()"),
        ("outgoingPreflight.bindCreatedSession(previous, turnScope(), created)", "previous"),
        ("val draftCapture = composer.capture()", "val draftCapture = composer.captureLater()"),
        ("composer.accepted(draftCapture, intent.text, intent.attachments)", "composer.accepted(draftCapture, intent.text, emptyList())"),
        ("relayQueueVm.restore(claim)", "relayQueue.retain(queueKeyOf(sessionId), claim.item)"),
        ("outgoingPreflight.beginOpening(operation, turnScope())", "true"),
        ("CoroutineStart.UNDISPATCHED", "CoroutineStart.DEFAULT"),
        ("Api.chatPayload(pid, pid, outbound, atts, sidAtSend,", "Api.chatPayload(pid, pid, outbound, atts, sessionId,"),
        ("sendNow(result.claim.item.text, reply = null, queuedDispatch = result.claim)", "pending = fn.item.attachments; sendNow(fn.item.text)"),
        ("if (!exactPending() ||", "if (false ||"),
        ("fun exactPending() = pendingCurrent() && item in relayQueue.items(pendingKey)", "fun exactPending() = true"),
        ("else relayQueue.edit(pendingKey, item.id)", "else { pending = item.attachments; sendNow(item.text) }; relayQueue.edit(pendingKey, item.id)"),
    ):
        assert before in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_preflight_contract(CHAT.replace(before, after, 1), STATE)
    with pytest.raises(AssertionError):
        assert_preflight_contract(CHAT, STATE.replace("attachments.toList()", "attachments", 1))


def assert_generation_scope(chat):
    send = chat.split("fun sendNow(", 1)[1].split("fun maybeRelay(", 1)[0]
    assert send.index("val requestIdentity = voiceSource?.identity ?: Prefs.requestIdentity()") < send.index("scope.launch(start = CoroutineStart.UNDISPATCHED)")
    assert "fun sameRequest() = requestIdentity == Prefs.requestIdentity() && hostCurrent()" in send
    assert send.index("val runScope = replyScope ?: Api.messageScope(identityId, navigationServer)") < send.index("outgoingPreflight.reserve(")
    assert "sameRequest() && runScope.current() && hostCurrent() && outgoingPreflight.canPublish(" in send
    assert "ensureSession(requestCurrent = { sameRequest() && runScope.current() }" in send
    assert "requestIdentity = requestIdentity, runScope = runScope, queuedDispatch = queuedDispatch, onAccepted = {" in send
    assert "if (queuedItem == null && sameRequest() && navigation.current(originNavigation" in send
    stream = chat.split("fun streamInto(", 1)[1].split("/* app.js stop()", 1)[0]
    assert stream.index("requestIdentity != Prefs.requestIdentity() || !runScope.current()") < stream.index("outgoingPreflight.beginOpening(operation, turnScope())")
    assert "fun sameIdentity() = requestIdentity == Prefs.requestIdentity() && runScope.identityCurrent() && hostCurrent()" in stream
    assert "fun mine() = navigation.current(navigationAtSend, ::identityCurrent) && sameIdentity()" in stream
    assert "messageScope = runScope," in stream
    assert stream.index("if (!needHistory && mine())") < stream.index("val settledScope = Api.messageScope(identityId, navigationServer)") < stream.index("persist(messages, settledScope)")
    assert "if (mine() && settledScope.renewal?.identity == requestIdentity && settledScope.current())" in stream
    assert "persist(messages, settledScope) && mine()" in stream
    # Every metadata read in terminal reconciliation must retain the scoped
    # identity/epoch captured after the stream. Merely finding one good call
    # is not sufficient when there is a read-only retry.
    metadata_calls = list(re.finditer(r"\brefreshMessageMetadata\s*\(([^()]*)\)", stream))
    assert metadata_calls
    assert len(metadata_calls) == len(re.findall(r"\brefreshMessageMetadata\s*\(", stream))
    settled_start = stream.index("val settledScope = Api.messageScope(identityId, navigationServer)")
    settled_end = stream.index("if (sameIdentity())", settled_start)
    assert any(call.group(1).strip() == "scopedRead = settledScope" for call in metadata_calls)
    assert all(
        settled_start < call.start() < settled_end
        and re.fullmatch(r"(?:scopedRead\s*=\s*settledScope(?:,\s*acceptedTurn\s*=\s*proof)?|settledScope,\s*expectedReplyRef\s*=\s*replyRef,\s*expectedReplyUserRef\s*=\s*replyUserReceipt)", call.group(1).strip())
        for call in metadata_calls
    )
    assert stream.index("if (sameIdentity())", stream.index("normal = suggestionHistoryReady")) < stream.index("afterStreamEnd(sidAtSend")
    create = chat.split("suspend fun ensureSession(", 1)[1].split("/* app.js pullFromHistory", 1)[0]
    assert create.count("if (!requestCurrent() || !navigation.current(") >= 3
    assert "requestCurrent() && navigation.current(createdTicket, ::identityCurrent)" in create
    # User edits remain unimplemented, not an ordinary-send fallback.
    delete = chat.split("onDelete = {", 1)[1].split("onRegen =", 1)[0]
    assert delete.index("val requestIdentity = Prefs.requestIdentity()") < delete.index("applyHistoryMutation(")
    assert delete.count("Prefs.requestIdentity()") >= 2
    assert "runScope.current()" in delete
    read = chat.split("suspend fun requestReplacementMenu(", 1)[1].split("fun openSession(", 1)[0]
    assert read.index("val fixed = Api.messageScope(identityId, navigationServer)") < read.index("Api.getMessageMetadata(route.sessionId, fixed)")
    assert "identity != catalogIdentity" in read
    assert "replacementRead === lease" in read and "drawerCurrent() && fixed.current() && turnScope() == route" in read
    assert "Api.answerReplacement.readEligibility(detail, fixed, ::selected, edit = edit)" in read
    replace = chat.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert replace.index("val fixed = Api.messageScope(identityId, navigationServer)") < replace.index("outgoingPreflight.reserve(route")
    assert "identity != catalogIdentity" in replace
    assert "job.isActive && drawerCurrent() && fixed.current() && turnScope() == route" in replace
    assert "fun selected() = routeCurrent() && outgoingPreflight.activeTicket == ticket && stillHere()" in replace
    assert replace.index("Api.answerReplacement.prepare(sid, grant, fixed, ::selected, editedContent)") < replace.index("call.readTerminal") < replace.index("Api.getMessageMetadata(sid, fixed)")
    assert "if (!selected() || historyRows() != offer.snapshot)" in replace
    assert "if (released && routeCurrent()" in replace
    assert "persist(" not in replace and "streamInto(" not in replace
    mutation = chat.split("suspend fun applyHistoryMutation(", 1)[1].split("/* app.js stop()", 1)[0]
    assert mutation.index("outgoingPreflight.reserve(turnScope()") < mutation.index("persist(next, runScope)")
    assert "streamInto(" not in mutation


def test_same_owner_server_reentry_generation_is_not_rebound_after_await():
    assert_generation_scope(CHAT)
    for before, after in (
        ("requestIdentity == Prefs.requestIdentity() && hostCurrent()", "hostCurrent()"),
        ("sameRequest() && runScope.current() && hostCurrent() && outgoingPreflight.canPublish(", "hostCurrent() && outgoingPreflight.canPublish("),
        ("ensureSession(requestCurrent = { sameRequest() && runScope.current() }", "ensureSession(requestCurrent = { true }"),
        ("requestIdentity = requestIdentity, runScope = runScope, queuedDispatch = queuedDispatch, onAccepted = {", "onAccepted = {"),
        ("messageScope = runScope,", "messageScope = replyScope,"),
        ("runScope.identityCurrent() && hostCurrent()", "hostCurrent()"),
        ("settledScope.renewal?.identity == requestIdentity && settledScope.current()", "settledScope.current()"),
        ("persist(messages, settledScope) && mine()", "persist(messages)"),
        ("refreshMessageMetadata(scopedRead = settledScope)", "refreshMessageMetadata()"),
        ("job.isActive && drawerCurrent() && fixed.current() && turnScope() == route", "job.isActive && drawerCurrent()"),
        ("Api.answerReplacement.readEligibility(detail, fixed, ::selected, edit = edit)", "Api.answerReplacement.readEligibility(detail, fixed) { true }"),
        ("if (!selected() || historyRows() != offer.snapshot)", "if (false)"),
        ("if (released && routeCurrent()", "if (released"),
    ):
        assert before in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_generation_scope(CHAT.replace(before, after, 1))

def test_generation_scope_rejects_lost_scope_at_each_metadata_read():
    stream_start = CHAT.index("fun streamInto(")
    stream_end = CHAT.index("/* app.js stop()", stream_start)
    reads = list(re.finditer(r"\brefreshMessageMetadata\s*\(([^()]*)\)", CHAT[stream_start:stream_end]))
    assert reads
    for read in reads:
        start = stream_start + read.start()
        end = stream_start + read.end()
        for replacement in (
            "refreshMessageMetadata()",
            "refreshMessageMetadata(scopedRead = runScope)",
            "refreshMessageMetadata(scopedRead = Api.messageScope(identityId, navigationServer))",
        ):
            with pytest.raises(AssertionError):
                assert_generation_scope(CHAT[:start] + replacement + CHAT[end:])
