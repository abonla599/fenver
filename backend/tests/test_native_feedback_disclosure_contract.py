"""Native long-press reactions and answer rating are separate explicit actions."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / 'android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui'
SOURCE = (UI / 'ConversationPresentation.kt').read_text()
HOST = (UI / 'ChatUi.kt').read_text()


def test_long_press_menu_has_one_feedback_entry_not_second_thumb_pair():
    menu = SOURCE.split('private fun MessageActionsDialog(', 1)[1].split('private fun AnswerFeedbackDialog(', 1)[0]
    assert 'MESSAGE_REACTIONS.forEach' in menu
    assert 'onReaction(emoji)' in menu
    assert 'if (feedbackAvailable)' in menu
    assert 'MessageMenuAction("评价回答", enabled = feedbackEnabled, onClick = onOpenFeedback)' in menu
    assert 'FenverIcon.ThumbUp' not in menu and 'FenverIcon.ThumbDown' not in menu
    assert 'onFeedback(' not in menu
    assert '用于改进后续回答' not in menu
    assert 'MessageMenuAction("选择文本", onClick = onSelect)' in menu


def test_feedback_disclosure_only_opens_on_explicit_action_and_is_scope_bound():
    row = SOURCE.split('internal fun MessageRow(', 1)[1].split('private fun MessageActionsDialog(', 1)[0]
    assert 'remember(m.localId, m.messageRef, m.messageId, m.content, active, feedbackAvailable)' in row
    assert 'onOpenFeedback = { menuOpen = false; feedbackOpen = true }' in row
    assert 'if (active && feedbackOpen && !editing && feedbackAvailable)' in row
    assert 'onDismiss = { feedbackOpen = false }' in row
    assert 'onFeedback = { rating -> feedbackOpen = false; onFeedback(rating) }' in row
    assert 'onReaction = { emoji -> menuOpen = false; onReaction(emoji) }' in row
    assert 'onFeedback = { if (currentRow()) sendFeedback(m, it) }' in HOST


def test_explicit_feedback_dialog_preserves_selected_rating_and_availability():
    dialog = SOURCE.split('private fun AnswerFeedbackDialog(', 1)[1].split('private fun MessageMenuAction(', 1)[0]
    assert 'Dialog(onDismissRequest = onDismiss)' in dialog
    assert 'Text("用于改进后续回答", style = MaterialTheme.typography.bodySmall' in dialog
    assert 'MessageMenuAction("有帮助", enabled = enabled, chosen = rating == 1)' in dialog
    assert 'MessageMenuAction("没有帮助", enabled = enabled, chosen = rating == -1)' in dialog
    assert '{ onFeedback(1) }' in dialog and '{ onFeedback(-1) }' in dialog
    assert 'onReaction' not in dialog
    menu_action = SOURCE.split('private fun MessageMenuAction(', 1)[1].split('private fun FocusedMessagePreview(', 1)[0]
    assert 'Modifier.semantics { selected = chosen }' in menu_action
    assert '.clickable(enabled = enabled, role = Role.Button, onClick = onClick)' in menu_action
