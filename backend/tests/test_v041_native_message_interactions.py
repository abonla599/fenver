"""Static anchors for native message gestures and the additive server-owned metadata."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UI = (NATIVE / "ui/ChatUi.kt").read_text()
PRESENTATION = (NATIVE / "ui/ConversationPresentation.kt").read_text()
API = (NATIVE / "Api.kt").read_text()
SESSION_API = (NATIVE / "SessionApi.kt").read_text()


def test_assistant_messages_cannot_edit_or_delete():
    assert 'fun editableRow(): Boolean = currentRow() && m.role == "user"' in UI
    save = UI.split("onSaveEdit = { text ->", 1)[1].split("onStartEdit = {", 1)[0]
    assert "editing != null && editableRow() && editingLocalId == m.localId" in save
    assert "editing.lease.route == turnScope()" in save
    assert "else replaceAnswered(editing, editing.lease.ref, ::currentRow, text)" in save
    assert "if (!isSafeEditedText(text) || text == m.content)" in save
    assert 'if (!editableRow()) return@launch' in UI
    row = PRESENTATION.split("internal fun MessageRow(", 1)[1].split("private fun MessageActionsDialog(", 1)[0]
    dialog = PRESENTATION.split("private fun MessageActionsDialog(", 1)[1].split("private fun WorkspaceResponse", 1)[0]
    assert 'ToolBtn("编辑"' not in row and 'ToolBtn("删除"' not in row
    assert 'if (m.role == "user" && !m.transient) {' in dialog
    own_actions = dialog.split('if (m.role == "user" && !m.transient) {', 1)[1].split('}', 1)[0]
    assert 'if (editAnswered) MessageMenuAction("编辑"' in own_actions and 'MessageMenuAction("删除"' in own_actions


def test_completed_message_menu_and_text_selection():
    assert "active = live && !voice.listening && focusMessage == null," in UI
    row = PRESENTATION.split("internal fun MessageRow(", 1)[1].split("private fun MessageActionsDialog(", 1)[0]
    gesture = row.split("val messageGesture =", 1)[1].split("else Modifier", 1)[0]
    assert "if (active && !editing)" in gesture
    assert ".messageLongPress(m.localId) { menuOpen = true }" in gesture
    assert 'onLongClick(label = "消息操作") { menuOpen = true; true }' in gesture
    assert "onClick =" not in gesture and "onTap =" not in gesture
    for action in ('MessageMenuAction(', 'ToolBtn("更多")', 'ToolBtn("复制")', 'ToolBtn(copyTip',
                   'ToolBtn("重新生成"', 'ToolBtn(icon = FenverIcon.ThumbUp',
                   'ToolBtn(icon = FenverIcon.ThumbDown', 'ToolBtn(emoji'):
        assert action not in row
    dialog = PRESENTATION.split("private fun MessageActionsDialog(", 1)[1].split("private fun WorkspaceResponse", 1)[0]
    assert 'if (replaceAnswered) MessageMenuAction("重新生成", enabled = supported && !streaming' in dialog
    assert "LaunchedEffect(menuToken) { latestRequest(menuToken) }" in row
    assert "DisposableEffect(menuToken) { onDispose { latestDismiss(menuToken) } }" in row
    assert "replaceAnswered = answered != null" in UI
    request = UI.split("suspend fun requestReplacementMenu(", 1)[1].split("fun openSession(", 1)[0]
    assert "Api.answerReplacement.readEligibility(detail, fixed, ::selected, edit = edit)" in request
    assert "(if (edit) receipt.userRef else receipt.assistantRef) != ref" in request
    assert "history.bindReplacement(read, identity" in request
    assert 'MessageMenuAction("评价回答", enabled = feedbackEnabled, onClick = onOpenFeedback)' in dialog
    assert 'MessageMenuAction("有帮助", enabled = enabled, chosen = rating == 1)' in dialog
    assert 'MessageMenuAction("没有帮助", enabled = enabled, chosen = rating == -1)' in dialog
    assert 'val supported = !m.transient && !m.messageRef.isNullOrBlank()' in dialog
    assert 'if (mine && editing) {' in row
    assert row.count("menuOpen = true") == 2
    assert row.count(".then(messageGesture)") == 2
    assert "WorkspaceResponse(messageGesture)" in row
    assert "if (active && menuOpen && !editing)" in row
    assert 'MessageMenuAction("复制"' in dialog
    assert 'MessageMenuAction("选择文本"' in dialog
    assert "SelectionContainer {" in PRESENTATION
    assert "else RichText(m.content, scheme.onSurface)" in PRESENTATION


def test_reaction_write_is_scoped_and_reply_uses_canonical_reference():
    assert 'listOf("❤️", "👍", "👎", "‼️", "😂", "✅")' in API
    assert 'sessionApi.reactToMessage(id, ref, emoji, scope)' in API
    assert 'messageRequest = ::messageRequest' in API
    assert 'put("emoji", emoji?.let { JsonPrimitive(it) } ?: JsonNull)' in SESSION_API
    assert '"/messages/" + enc(ref) + "/reaction", body, "PUT", scope' in SESSION_API
    assert 'taskWriteTransport.exchangeMethod(path, body, scope.server, scope.token, method, scope::current)' in API
    assert 'captureMessageReaction(messages, m, emoji)' in UI
    assert 'message_ref?.let { put("message_ref", JsonPrimitive(it)) }' in SESSION_API
    assert '"reply_to" to s(replyTo)' in API
    assert 'replyTo = replyRef' in UI
    assert 'replyScope?.current() == true' in UI
    assert 'sendNow(item.text, reply = null, queuedDispatch = claim)' in UI
    assert 'if (replyRef != null) {' in UI
    assert "val scope = messageScope ?: Prefs.requestCapture().let" in API
    assert "openStream(payload, cursor, scope, requestAttempt)" in API
    assert "StreamResumePolicy.canResume(st.runId, st.lastEventId, st.resumable" in API
    assert "if (attempt > 0 && cursor == null) needHistory()" in API
    assert "Prefs.requestIdentity() == renewal.identity" in API
    assert "reconcileMessageMetadata(snapshot, messages, detail.messages, taskResultScope)" in UI
    assert "matchedStored.zip(snapshot)" in (NATIVE / "ui/MessageHistoryProjection.kt").read_text()
    assert "expectedReplyRef = replyRef, expectedReplyUserRef = replyUserReceipt" in UI
    assert "awaitingReplySync" in UI

def test_assistant_bubble_is_shared_and_content_bounded():
    bubble = PRESENTATION.split("private fun WorkspaceResponse(", 1)[1].split("private fun ConversationRoleLabel", 1)[0]
    assert "modifier: Modifier = Modifier" in bubble
    assert ".widthIn(max = 560.dp).clip(shape)" in bubble
    assert ".background(scheme.surface, shape)" in bubble
    assert ".border(BorderStroke(1.dp, scheme.outline), shape)" in bubble
    assert ".then(modifier)" in bubble
    assert ".padding(horizontal = 16.dp, vertical = 12.dp)" in bubble
    assert "fillMaxWidth()" not in bubble
    row = PRESENTATION.split("internal fun MessageRow(", 1)[1].split("private fun MessageActionsDialog(", 1)[0]
    assert "color = scheme.surfaceVariant" in row
    assert row.index("TracePanel(m.trace") < row.index("WorkspaceResponse(messageGesture)")
    assert "RichText(m.content, scheme.onSurface)" in row
    stream = PRESENTATION.split("internal fun StreamingBubble(", 1)[1].split("private fun TraceThinkingNow", 1)[0]
    assert stream.index("TracePanel(trace") < stream.index("WorkspaceResponse {")
    assert stream.index("ApprovalCard(approval") < stream.index("WorkspaceResponse {")
    assert "RichText(text, scheme.onSurface, streaming = true)" in stream

def test_message_menu_focuses_real_message_and_retains_scoped_actions():
    dialog = PRESENTATION.split("private fun MessageActionsDialog(", 1)[1].split("private fun WorkspaceResponse", 1)[0]
    assert "Dialog(onDismissRequest = onClose)" in dialog
    assert "FocusedMessagePreview(m.role, m.content, m.attachments.size)" in dialog
    assert "MESSAGE_REACTIONS.forEach" in dialog
    assert "enabled = supported && !reactionPending" in dialog
    assert 'MessageMenuAction("回复", enabled = supported && !streaming, onClick = onReply)' in dialog
    assert 'MessageMenuAction("复制", onClick = onCopy)' in dialog
    assert 'MessageMenuAction("选择文本", onClick = onSelect)' in dialog
    assert "heightIn(min = 48.dp)" in dialog
    assert "role = Role.Button" in dialog
    assert 'Text("消息操作"' not in dialog


def test_reply_focus_reuses_original_scoped_composer_and_dismisses_without_sending():
    focus = UI.split("val focusReply = renderedReply", 1)[1].split("// ---------- .messages", 1)[0]
    assert "it.messageRef == selected.target.message_ref" in focus
    assert "navigation.current(dismissTicket, ::identityCurrent)" in focus
    assert "composerVm.reply.matches(selected, currentQuoteOrigin())" in focus
    assert "composerVm.reply.clearRendered(selected, currentQuoteOrigin())" in focus
    assert "stashIme()" in focus
    assert "sendNow(" not in focus and "input =" not in focus
    assert "ReplyFocusOverlay(focusMessage, relatedReplies," in UI
    assert "relatedReplyRows(card.msgs, focusMessage)" in UI
    assert "userScrollEnabled = !voice.listening && focusMessage == null" in UI
    assert "if (focusMessage != null) Modifier.clearAndSetSemantics {}" in UI
    assert "renderedReply?.takeUnless { replyFocusVisible }" in UI
    assert "replying = renderedReply != null" in UI
    assert 'val inputPlaceholder = if (replying) "回复"' in UI
