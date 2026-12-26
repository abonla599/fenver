"""Anchored settled-message menu keeps the genuine interaction boundaries."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
P = (UI / "ConversationPresentation.kt").read_text()
A = (UI / "AnchoredMessageFocus.kt").read_text()
G = (UI / "MessageFocusLayout.kt").read_text()


def test_actual_surfaces_anchor_one_dialog_and_keep_the_original_slot_hidden():
    row = P.split("internal fun MessageRow(", 1)[1].split("private fun MessageActionsDialog(", 1)[0]
    assert "anchorTracker.body = it.focusScreenRect(anchorView)" in row
    assert "anchorTracker.attachments = it.focusScreenRect(anchorView)" in row
    assert ".then(messageGesture).then(bodyAnchor)" in row
    assert "WorkspaceResponse(messageGesture.then(bodyAnchor))" in row
    assert ".then(messageGesture).then(attachmentAnchor)" in row
    assert row.count("alpha = if (menuOpen) 0f else 1f") == 2
    assert "if (menuAnchor != null) return true" in row
    assert "menuAnchor = anchor" in row and "fun closeMenu() { menuAnchor = null }" in row
    assert "remember(m.localId, active, editing, m.messageRef, m.content, m.attachments)" in row
    assert "rememberUpdatedState(newValue = { openMenu() })" in row
    assert "WorkspaceResponse(modifier: Modifier" in P
    assert "Column(Modifier.then(modifier).widthIn(max = 560.dp).clip(shape)" in P


def test_window_offsets_safe_viewport_clamped_stack_and_blank_tap_are_independent():
    assert "getLocationOnScreen" in A and "getLocationInWindow" in A
    assert "positionInWindow()" in A and "anchor.relativeTo(bounds.left, bounds.top)" in A
    assert "usePlatformDefaultWidth = false" in A and "safeDrawingPadding()" in A
    assert "window.setDimAmount(0.62f)" in A
    assert "SubcomposeLayout" in A and "placeMessageFocus(" in A
    assert "detectTapGestures(onTap = { close() })" in A
    assert A.count("detectTapGestures(onTap = { })") == 3
    assert "minOf(208.dp.roundToPx(), usableWidth)" in A
    assert "bubbleBudget" in A and "maxHeight = bubbleBudget" in A
    assert "anchor.top - reaction.height - gap" in G
    assert ".coerceIn(margin, viewport.height - margin - totalHeight)" in G
    assert "anchor.right - bubble.width else anchor.left" in G
    assert "bubbleY + bubble.height + gap" in G


def test_full_reading_bubble_uses_cached_attachments_and_does_not_send():
    dialog = P.split("private fun MessageActionsDialog(", 1)[1].split("private fun WorkspaceResponse", 1)[0]
    preview = dialog.split("private fun FocusedMessagePreview(", 1)[1].split("internal fun ReplyFocusOverlay", 1)[0]
    assert "Text(m.content, style = MaterialTheme.typography.bodyLarge" in preview
    assert "RichText(m.content, scheme.onSurface)" in preview
    assert "verticalScroll(rememberScrollState())" in preview
    assert "maxLines = 5" not in preview and "take(" not in preview
    assert "AttPreview(attachment, cache, identity, eligible = false, current = current)" in preview
    assert "sendNow(" not in dialog and "Api." not in preview
    assert "Modifier.size(48.dp).clip(CircleShape)" in dialog
    assert "contentDescription = \"表情回应 $emoji\"; selected = chosen" in dialog
