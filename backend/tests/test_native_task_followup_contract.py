"""Native wiring for independent task candidate delivery; JVM tests cover state."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (UI / "ui/ChatUi.kt").read_text()
API = (UI / "Api.kt").read_text()
ROUTE = (UI / "TaskFollowup.kt").read_text()
TASK_API = (UI / "TaskApi.kt").read_text()


def test_only_a_durable_start_receipt_can_trigger_independent_followup():
    assert 'val userMessageRef: String? = null' in API
    assert '(o["user_message_ref"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull' in API
    stream = CHAT.split("fun streamInto(", 1)[1].split("fun stopNow(", 1)[0]
    start = stream.split("is ChatEvent.Start -> {", 1)[1].split("is ChatEvent.Content", 1)[0]
    assert start.index("actions.observeRun(control, ev.runId)") < start.index("supplementLatch.take(ev.runId, ev.userMessageRef)")
    assert "supplementLatch != null && !supplementStartObserved" in start
    assert "supplement != null && mine()" in start
    assert start.index("scope.launch {") < start.index("taskFollowupRepository.deliver(supplement)")
    assert "Prefs.requestIdentity() == supplement.target.identity" in start
    assert "stopNow(" not in start and "cancelStreamRun(" not in start
    assert "Api.streamChat(" in stream
    latch = ROUTE.split("internal class TaskFollowupStartLatch", 1)[1].split("internal object TaskFollowupWire", 1)[0]
    assert latch.index("if (observed) return null") < latch.index("observed = true")
    assert "canonicalUuid(userMessageRef) ?: return null" in latch
    assert "followupRequestId(route.target, ref)" in latch
    assert "UUID.nameUUIDFromBytes(" in ROUTE.split("private fun followupRequestId", 1)[1].split("private fun canonicalUuid", 1)[0]


def test_only_explicit_selection_routes_text_without_candidate_poll_or_automatic_write():
    send = CHAT.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    assert "supplementSelectionAtClick?.target" in send
    assert "TaskFollowupAssociation.EXPLICIT" in send
    assert "selectedRouteAtClick?.takeIf" in send
    assert "taskFollowupCandidates" not in CHAT
    assert "TaskFollowupCandidateCache" not in ROUTE and "autoTarget(" not in ROUTE
    assert "runningTaskCandidates" not in TASK_API
    assert "it.target.matches(requestIdentity, sessionId, provider.id)" in send
    assert "taskFollowup = validSupplement" in send
    assert 'val acceptedUserRow = UiMsg("user", intent.text, attachments = intent.attachments,' in send
    assert "messages = messages + acceptedUserRow" in send
    assert "replyTo = reply" in send
    delivery = ROUTE.split("suspend fun deliver(", 1)[1]
    assert delivery.index("intent.association != TaskFollowupAssociation.EXPLICIT") < delivery.index("api.getTask(target.taskId)")
    assert delivery.count("api.addFollowup(intent)") == 1
    assert delivery.index("TaskFollowupWire.acceptingTarget(") < delivery.index("api.addFollowup(intent)")
    assert 'intent.association == TaskFollowupAssociation.EXPLICIT' in TASK_API
    assert '"association" to intent.association.wire' in TASK_API


def test_selected_supplement_is_one_payload_in_queue_and_has_only_truthful_notice():
    send = CHAT.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    assert "queuedItem?.taskFollowup" in send
    assert "queuedItem == null && voiceSource == null && reply == null" in send
    assert "selectedTaskFollowup?.takeIf { renderedReply == null }" in CHAT
    assert "supplementSelectionAtClick?.target" in send
    assert "intent.attachments, k,\n                supplementAtClick" in send
    assert "selectedTaskFollowup === supplementSelectionAtClick" in send
    edit = CHAT.split("onEdit = { text ->", 1)[1].split("onDelete =", 1)[0]
    assert "exactPending()" in edit and "relayQueue.edit(pendingKey, item.id)" in edit
    assert "it.copy(text = text," in edit
    assert "taskFollowup =" not in edit and "attachments =" not in edit
    assert "selectedTaskFollowup =" not in edit
    start = CHAT.split("is ChatEvent.Start -> {", 1)[1].split("is ChatEvent.Content", 1)[0]
    assert 'if (explicitSupplement)' in start
    assert "TaskFollowupOutcome.Confirmed" in start and "TaskFollowupOutcome.Unconfirmed" in start
    assert 'UiMsg("assistant"' not in start


def test_post_send_task_picker_reads_only_then_uses_same_exact_receipt_write():
    picker = CHAT.split("fun openExistingSupplement(", 1)[1].split("// Dedicated server proposals", 1)[0]
    assert "source.current(messages)" in picker
    assert "taskFollowupRepository.choices" in picker
    assert "deliver(" not in picker and "sendNow(" not in picker
    authority = CHAT.split("fun existingSupplementCurrent(", 1)[1].split("fun openExistingSupplement", 1)[0]
    for scope in ("foreground", "drawerCurrent()", "Prefs.requestIdentity()",
                  "navigation.current(route.origin, ::identityCurrent)",
                  "currentProvider()?.id == route.providerId", "route.source.current(messages)"):
        assert scope in authority
    dialog = CHAT.split("existingMessageSupplement?.let { route ->", 1)[1].split("// This private modal", 1)[0]
    assert "route.choices?.contains(choice) == true" in dialog
    assert "choice.target.matches(route.identity, route.origin.sessionId, route.providerId)" in dialog
    assert dialog.index("route.sending = true") < dialog.index("taskFollowupRepository.deliver(intent)")
    assert "explicitPersistedTaskFollowup(choice.target, route.source.ref)" in dialog
    assert "existingSupplementCurrent(route)" in dialog
    assert "sendNow(" not in dialog and "stopNow(" not in dialog and "messages =" not in dialog
    assert 'read("/v1/tasks?mine=true&status=running", identity)' in TASK_API
    source = (UI / "ui/ExistingMessageSupplement.kt").read_text()
    assert "rows.count { it.messageRef == ref } == 1" in source
    assert "canonicalReceiptRef(ref)" in source and "LocalSendPhase.CANONICAL" in source
    menu = (UI / "ui/ConversationPresentation.kt").read_text()
    assert 'MessageMenuAction("补充到任务", enabled = supported, icon = FenverIcon.Plus, onClick = action)' in menu
    assert "onSupplementExisting?.let" in menu
