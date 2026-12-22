"""Static anchors for native message gestures and the additive server-owned metadata."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UI = (NATIVE / "ui/ChatUi.kt").read_text()
API = (NATIVE / "Api.kt").read_text()


def test_assistant_messages_cannot_edit_or_delete():
    assert 'fun editableRow(): Boolean = currentRow() && m.role == "user"' in UI
    assert 'if (!editableRow() || editingIndex != index) return@launch' in UI
    assert 'if (!editableRow()) return@launch' in UI
    assert 'else if (mine) ToolBtn("编辑"' in UI
    assert 'if (mine) ToolBtn("删除"' in UI
    assert 'if (m.role == "user") {' in UI.split("private fun MessageActionsDialog", 1)[1]


def test_completed_message_menu_and_text_selection():
    assert "active = live && !m.transient" in UI
    assert 'onLongClick = { menuOpen = true }' in UI
    assert 'ToolBtn("更多")' in UI
    assert 'ToolBtn("复制"' in UI
    assert 'ToolBtn("选择文本"' in UI
    assert "SelectionContainer {" in UI
    assert "else RichText(m.content, scheme.onSurface)" in UI


def test_reaction_write_is_scoped_and_reply_uses_canonical_reference():
    assert 'listOf("❤️", "👍", "👎", "‼️", "😂", "✅")' in API
    assert 'put("emoji", emoji?.let { JsonPrimitive(it) } ?: JsonNull)' in API
    assert '"/messages/" + enc(ref) + "/reaction", body, "PUT", scope' in API
    assert 'taskWriteTransport.exchangeMethod(path, body, scope.server, scope.token, method, scope::current)' in API
    assert 'emoji.takeUnless { it == messages[index].reaction }' in UI
    assert 'message_ref?.let { put("message_ref", JsonPrimitive(it)) }' in API
    assert '"reply_to" to s(replyTo)' in API
    assert 'replyTo = replyRef' in UI
    assert 'replyScope?.current() == true' in UI
    assert 'sendNow(item.text, reply = null)' in UI
    assert 'if (replyRef != null) {' in UI
    assert 'messageScope != null && (!messageScope.current() || st.runId.isEmpty())' in API
    assert 'detail.messages.zip(snapshot)' in UI
    assert "refreshMessageMetadata(replyScope)" in UI
    assert "awaitingReplySync" in UI
