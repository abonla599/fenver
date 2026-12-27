"""Source integration guards for server-declared answered replacement menu.
The actual canonical DTO/UI-row tests exercise positive/negative snapshots;
no local history truncation or old ordinary send fallback is permitted.
"""
from pathlib import Path
import pytest

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (NATIVE / "ui/ChatUi.kt").read_text()
PRESENTATION = (NATIVE / "ui/ConversationPresentation.kt").read_text()
CANON = (NATIVE / "ui/AnswerReplacementCanonical.kt").read_text()


def assert_ui_contract(chat: str, presentation: str, canon: str):
    read = chat.split("suspend fun requestReplacementMenu(", 1)[1].split("fun openSession(", 1)[0]
    replace = chat.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert "if ((if (edit) editCapability else replacementCapability) != route || !stillHere() || !foreground" in read
    assert "replacementRead === lease && stillHere() && foreground" in read
    assert read.index("Api.getMessageMetadata(route.sessionId, fixed)") < read.index("replacementCanonicalSnapshotMatches(")
    assert read.index("replacementCanonicalSnapshotMatches(") < read.index("Api.answerReplacement.readEligibility(detail, fixed, ::selected, edit = edit)")
    assert read.index("(if (edit) receipt.userRef else receipt.assistantRef) != ref") < read.index("history.bindReplacement(read, identity")
    assert "snapshot.none { it.role == \"user\" && it.messageRef == receipt.userRef }" in read
    assert "messages = comparison.rows" in read  # metadata conflict invalidation only
    assert "if (comparison is MetadataReconciliation.Conflict)" in read
    assert "persist(" not in read and "streamInto(" not in read and "sendNow(" not in read
    assert "val selectedOffer = if (edit) editingOffer === offer else replacementOffer === offer || accepted" in replace
    assert "!selectedOffer" in replace and "offer.lease.route != turnScope()" in replace
    assert "val accepted = fresh && consent != null && currentChatConsent === consent" in replace
    assert "consent.offer === offer && consent.ref == ref && consent.editedContent == editedContent" in replace
    assert "if (consent != null && !accepted) return" in replace
    assert replace.index("if (fresh && !accepted)") < replace.index("outgoingPreflight.reserve(")
    assert "val contextPolicy = if (accepted) CURRENT_CHAT_POLICY else null" in replace
    assert "routeCurrent() && outgoingPreflight.activeTicket == ticket && stillHere()" in replace
    assert replace.index("history.consumeReplacement(") < replace.index("Api.answerReplacement.prepare(")
    assert replace.index("lockHistoryAfterMutation(ticket)") < replace.index("call.readTerminal")
    assert replace.index("call.readTerminal") < replace.index("Api.getMessageMetadata(sid, fixed)")
    assert replace.index("Api.getMessageMetadata(sid, fixed)") < replace.index("confirmedAnswerReplacementRows(") < replace.index("messages = rows")
    assert "if (terminal === AnswerReplacementIntent.Terminal.Unknown)" in replace
    assert "historyRows() != offer.snapshot" in replace
    assert replace.count("messages =") == 1
    assert replace.index("outgoingPreflight.abandonPreparation(ticket)") < replace.index("outgoingPreflight.resolveHistory(route, turnScope(), sid, verifiedSettled = true)")
    assert "if (released && routeCurrent()" in replace and "confirmed?.let" in replace
    assert "persist(" not in replace and "streamInto(" not in replace and "sendNow(" not in replace
    assert "messages.take(" not in replace and "input =" not in replace and "pending =" not in replace
    assert "it.grant.assistantRef == m.messageRef" in chat
    assert "val answered = replacementOffer?.takeIf { foreground && replacementRow()" in chat
    assert "replacementStop === stopReplacement" in chat and "stopReplacement.cancel()" in chat
    assert "replacementRead == null && replacementOffer == null" in chat
    assert "LaunchedEffect(menuToken) { latestRequest(menuToken) }" in presentation
    assert "DisposableEffect(menuToken) { onDispose { latestDismiss(menuToken) } }" in presentation
    assert 'if (replaceAnswered) MessageMenuAction("重新生成", enabled = supported && !streaming' in presentation
    assert "onReplaceAnswer = { onReplaceAnswer(); menuOpen = false }" in presentation
    assert "replacementCanonicalSnapshotMatches(before, visible, scope)" in canon
    assert "confirmedAnswerReplacementHistory(before, fresh, target, outcome, scope, editedContent, stillCurrent)" in canon
    assert "AnswerReplacementReconciliation.retainVerifiedRows(visible, projected) { it.messageRef } ?: return null" in canon
    assert "return rows.takeIf { stillCurrent() }" in canon


def test_v2_long_press_replacement_uses_only_current_server_proof_and_fresh_terminal():
    assert_ui_contract(CHAT, PRESENTATION, CANON)


def test_v2_source_negative_controls_preserve_guards():
    for before, after in (
        ("(if (edit) editCapability else replacementCapability) != route", "false"),
        ("(if (edit) receipt.userRef else receipt.assistantRef) != ref", "false"),
        ("val selectedOffer = if (edit) editingOffer === offer else replacementOffer === offer || accepted", "val selectedOffer = true"),
        ("val accepted = fresh && consent != null && currentChatConsent === consent", "val accepted = true"),
        ("consent.offer === offer && consent.ref == ref && consent.editedContent == editedContent", "true"),
        ("if (consent != null && !accepted) return", ""),
        ("if (fresh && !accepted)", "if (false)"),
        ("val contextPolicy = if (accepted) CURRENT_CHAT_POLICY else null", "val contextPolicy = CURRENT_CHAT_POLICY"),
        ("offer.lease.route != turnScope()", "false"),
        ("if (released && routeCurrent()", "if (released"),
        ("call.readTerminal {\n                        withContext(Dispatchers.Main.immediate) {\n                            if (selected()) replacementStop = call", "call.startAgain {\n                        withContext(Dispatchers.Main.immediate) {\n                            if (selected()) replacementStop = call"),
        ("if (terminal === AnswerReplacementIntent.Terminal.Unknown)", "if (false)"),
        ("confirmedAnswerReplacementRows(offer.before, fresh, call.target, terminal,", "guessReplacementRows(offer.before, fresh, call.target, terminal,"),
    ):
        assert before in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_ui_contract(CHAT.replace(before, after, 1), PRESENTATION, CANON)


def test_assistant_never_receives_user_delete_or_unproven_edit_action():
    dialog = PRESENTATION.split("private fun MessageActionsDialog(", 1)[1].split("private fun WorkspaceResponse", 1)[0]
    own = dialog.split('if (m.role == "user" && !m.transient) {', 1)[1].split('if (m.role == "assistant") {', 1)[0]
    other = dialog.split('if (m.role == "assistant") {', 1)[1]
    assert 'MessageMenuAction("删除"' in own
    assert 'MessageMenuAction("删除"' not in other and 'MessageMenuAction("编辑"' not in other
    assert 'if (!editableRow()) return@launch' in CHAT
