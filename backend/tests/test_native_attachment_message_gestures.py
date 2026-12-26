"""True attachment-only messages are actionable without an empty phantom bubble."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
P = (UI / "ConversationPresentation.kt").read_text()
HOST = (UI / "ChatUi.kt").read_text()


def test_attachment_only_messages_have_native_long_press_and_bounded_preview():
    row = P.split("internal fun MessageRow(", 1)[1].split("private fun MessageActionsDialog(", 1)[0]
    assert "if (m.content.isNotEmpty() || m.attachments.isEmpty()) FenverCard(" in row
    attachment = row.split("if (m.attachments.isNotEmpty()) {", 1)[1].split("// The selected emoji", 1)[0]
    assert "widthIn(max = if (mine) 320.dp else 560.dp)" in attachment
    assert "heightIn(min = 48.dp).then(messageGesture)" in attachment
    assert ".horizontalScroll(rememberScrollState())" in attachment
    assert "AttPreview(a, thumbnailCache, thumbnailIdentity, thumbnailEligible, thumbnailCurrent)" in attachment
    gesture = row.split("val messageGesture =", 1)[1].split("else Modifier", 1)[0]
    assert "if (active && !editing)" in gesture and "onLongClick(label" in gesture
    assert "onTap" not in gesture
    dialog = P.split("private fun MessageActionsDialog(", 1)[1].split("private fun MessageMenuAction(", 1)[0]
    assert "if (m.content.isNotEmpty()) {" in dialog
    assert 'MessageMenuAction("复制", icon = FenverIcon.Copy, onClick = onCopy)' in dialog
    assert 'MessageMenuAction("选择文本", icon = FenverIcon.SelectText, onClick = onSelect)' in dialog
    assert 'MessageMenuAction("回复", enabled = supported && !streaming' in dialog
    preview = P.split("internal fun AttPreview(", 1)[1].split("private fun decodeAttachmentPreview", 1)[0]
    assert "Text(a.name," in preview and "maxLines = 1, overflow = TextOverflow.Ellipsis" in preview
    assert "a.kind != \"image\"" in preview  # no invented video playback


def test_reply_focus_formats_real_assistant_text_without_reprojecting_each_stream_frame():
    focus = P.split("private fun ReplyThreadBubble(", 1)[1].split("private fun WorkspaceResponse(", 1)[0]
    assert 'if (row.role == "assistant") RichText(row.content, scheme.onSurface)' in focus
    assert 'else Text(row.content' in focus
    assert "AttPreview(a, thumbnailCache, thumbnailIdentity, thumbnailCurrent(row))" in focus
    assert "remember(card.msgs, focusMessage.messageRef)" in HOST
    assert "relatedReplyRows(card.msgs, focusMessage)" in HOST
    assert "ReplyFocusOverlay(focusMessage, relatedReplies," in HOST
