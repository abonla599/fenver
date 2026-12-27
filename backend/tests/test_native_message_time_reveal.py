"""Source contract: no local timestamps and passive gesture isolation."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (NATIVE / "ui/ChatUi.kt").read_text()
PROJECTION = (NATIVE / "ui/MessageHistoryProjection.kt").read_text()
PRESENTATION = (NATIVE / "ui/ConversationPresentation.kt").read_text()
GESTURE = (NATIVE / "ui/MessageTimeRevealUi.kt").read_text()
POLICY = (NATIVE / "ui/MessageTimePolicy.kt").read_text()
API = (NATIVE / "Api.kt").read_text()
SESSION_API = (NATIVE / "SessionApi.kt").read_text()


def test_without_scoped_canonical_time_no_ui_time_or_outbound_timestamp():
    dto = API.split("@Serializable data class StoredMessage(", 1)[1].split("@Serializable data class SessionDetail", 1)[0]
    assert "val created_at: String? = null" in dto
    assert "val createdAtMillis: Long? = null" in CHAT
    assert "createdAtMillis = m.message_ref?.takeIf { it.isNotBlank() }?.let { parseCanonicalMessageTime(m.created_at) }" in PROJECTION
    assert "createdAtMillis = remote?.message_ref?.takeIf { it.isNotBlank() }" in PROJECTION
    assert "parseCanonicalMessageTime(remote.created_at)" in PROJECTION
    assert "replyUserRef = null, createdAtMillis = null" in PROJECTION
    # Edited questions no longer get an optimistic local row at all. Both
    # new rows receive a timestamp only via a fresh canonical projection.
    edit = CHAT.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert edit.index("Api.getMessageMetadata(sid, fixed)") < edit.index("confirmedAnswerReplacementRows(") < edit.index("messages = rows")
    assert edit.count("messages =") == 1 and "editedUserMessage(" not in edit
    assert "currentTimeMillis" not in edit and "createdAtMillis =" not in edit
    canonical = (NATIVE / "ui/AnswerReplacementCanonical.kt").read_text()
    assert "projectCanonicalHistory(fresh.messages, scope)" in canonical
    assert "retainVerifiedRows(visible, projected) { it.messageRef }" in canonical
    intent = (NATIVE / "AnswerReplacementIntent.kt").read_text()
    assert "created_at" not in intent and "createdAtMillis" not in intent
    assert "invalidateMessageReactionTarget(messages, target)" in CHAT
    replace = SESSION_API.split("suspend fun replaceMessages(", 1)[1].split("\n    }", 1)[0]
    assert 'm.message_ref?.let' in replace and 'created_at' not in replace
    assert "currentTimeMillis" not in POLICY and "currentTimeMillis" not in GESTURE
    assert "if (label != null)" in GESTURE
    assert 'if (showMessageTime) MessageTimeGutter(m.createdAtMillis.takeIf {' in PRESENTATION
    assert '!m.transient && !m.messageRef.isNullOrBlank() && !editing' in PRESENTATION


def test_horizontal_reveal_is_passive_and_bound_to_current_view():
    assert "awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Final)" in GESTURE
    assert "awaitPointerEvent(PointerEventPass.Final)" in GESTURE
    assert "movementConsumed = moved && change.isConsumed" in GESTURE
    assert "fingers = event.changes.count { it.pressed }" in GESTURE
    assert ".consume(" not in GESTURE
    assert "if (!change.pressed) break" in GESTURE
    assert "finally {\n                gesture.cancel()\n                if (revealed) onReveal(false)" in GESTURE
    assert "if (totalX < 0f) TimeRevealDragState.REVEALED" in POLICY
    assert "gestureMessageTimes by remember(card.sid, sessionEpoch)" in CHAT
    assert "accessibleMessageTimes by remember(card.sid, sessionEpoch)" in CHAT
    assert "canRevealMessageTimes = live && foreground && hasMessageTimes" in CHAT
    assert "focusMessage == null && editingLocalId == null && !voice.listening" in CHAT
    assert ".messageTimeReveal(canRevealMessageTimes, card.sid to sessionEpoch)" in CHAT
    assert 'if (accessibleMessageTimes) "隐藏消息时间" else "显示消息时间"' in CHAT
    assert 'showMessageTime = showMessageTimes' in CHAT
    assert "Modifier.width(76.dp)" in GESTURE
