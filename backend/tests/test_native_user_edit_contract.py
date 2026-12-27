"""Static boundaries complement real Kotlin intent, reconciliation and HTTP tests."""
from pathlib import Path
import pytest

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (NATIVE / "ui/ChatUi.kt").read_text()
UI = (NATIVE / "ui/ConversationPresentation.kt").read_text()
WIRE = (NATIVE / "AnswerReplacementApi.kt").read_text()
HISTORY = (NATIVE / "HistoryRevision.kt").read_text()
CANON = (NATIVE / "ui/AnswerReplacementCanonical.kt").read_text()
RECEIPT = (NATIVE / "RegenerationReceipt.kt").read_text()

def edit_guards(chat, ui, wire, history, canon, receipt):
    assert 'headers("X-Fenver-User-Edit-Stream").singleOrNull() == USER_EDIT_VERSION' in receipt
    assert "grant.version == if (editedContent == null) ANSWER_REPLACEMENT_VERSION else USER_EDIT_VERSION" in wire
    assert "expected.version != USER_EDIT_VERSION" in history
    assert "expected.version != ANSWER_REPLACEMENT_VERSION" in history
    assert "if ((if (edit) editCapability else replacementCapability) != route || !stillHere()" in chat
    assert "(if (edit) receipt.userRef else receipt.assistantRef) != ref" in chat
    assert "editingOffer = editOffer" in chat and "it.grant.userRef == m.messageRef" in chat
    assert "if (editAnswered) MessageMenuAction(\"编辑\"" in ui
    own = ui.split('if (m.role == "user" && !m.transient) {', 1)[1].split('if (m.role == "assistant") {', 1)[0]
    assert 'MessageMenuAction("编辑"' in own
    assert "onEdit = { onStartEdit(); menuOpen = false }" in ui
    assert "turnScope() == draftRecoveryScope && retainedEditDrafts[key] == text" in chat
    assert 'ToolBtn("复制编辑草稿")' in chat
    send = chat.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert "offer.lease.edit != edit" in send
    assert "(if (edit) editingOffer else replacementOffer) !== offer" in send
    assert "historyRows() != offer.snapshot" in send
    assert "retainedEditDrafts[draftKey] = editedContent" in send
    assert send.index("history.consumeEdit(") < send.index("Api.answerReplacement.prepare(")
    assert send.index("lockHistoryAfterMutation(ticket)") < send.index("call.readTerminal")
    assert send.index("Api.getMessageMetadata(sid, fixed)") < send.index("confirmedAnswerReplacementRows(") < send.index("messages = rows")
    assert "if (edit && !cancelled && retainedEditDrafts[draftKey] == editedContent) retainedEditDrafts.remove(draftKey)" in send
    assert "TaskResultScope(fixed.owner, sid), messages, editedContent, ::selected" in send
    assert "persist(" not in send and "streamInto(" not in send and "messages.take(" not in send and "sendNow(" not in send
    assert "outcome, editedContent) { row ->" in canon
    assert 'plainUser = !event && row.role == "user" && row.message_id == null' in canon
    assert 'provider = (row.source_provider_id as? JsonPrimitive)' in canon

def test_edit_requires_independent_owner_scoped_authority_and_explicit_save():
    edit_guards(CHAT, UI, WIRE, HISTORY, CANON, RECEIPT)

def test_independent_mutants_cannot_spend_or_publish_unproven_edits():
    args = [CHAT, UI, WIRE, HISTORY, CANON, RECEIPT]
    for idx, original in [
        (0, "if ((if (edit) editCapability else replacementCapability) != route || !stillHere()"),
        (0, "(if (edit) receipt.userRef else receipt.assistantRef) != ref"),
        (0, "offer.lease.edit != edit"),
        (0, "history.consumeEdit("),
        (0, "retainedEditDrafts[draftKey] = editedContent"),
        (1, 'if (editAnswered) MessageMenuAction("编辑"'),
        (2, "grant.version == if (editedContent == null) ANSWER_REPLACEMENT_VERSION else USER_EDIT_VERSION"),
        (3, "expected.version != USER_EDIT_VERSION"),
        (4, "outcome, editedContent) { row ->"),
        (5, 'headers("X-Fenver-User-Edit-Stream").singleOrNull() == USER_EDIT_VERSION'),
    ]:
        assert original in args[idx]
        mutated = args.copy()
        mutated[idx] = args[idx].replace(original, "MUTATED", 1)
        with pytest.raises((AssertionError, ValueError)):
            edit_guards(*mutated)

def assert_old_release_invariants(chat, canonical):
    row = chat.split("fun replacementRow(): Boolean =", 1)[1].split("val answered =", 1)[0]
    assert 'm.role == "assistant" &&\n                                    !m.isServerEvent' in row
    assert "fun editRow(): Boolean = editableRow() && !m.isServerEvent" in row
    cancel = chat.split("onCancelEdit = {", 1)[1].split("onDraftEdit = {", 1)[0]
    assert "if (currentRow() && editingLocalId == m.localId" in cancel
    assert "editingOffer?.lease?.route == turnScope()" in cancel
    edit = chat.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert edit.index("Api.getMessageMetadata(sid, fixed)") < edit.index("confirmedAnswerReplacementRows(") < edit.index("messages = rows")
    assert "createdAtMillis =" not in edit
    assert "projectCanonicalHistory(fresh.messages, scope)" in canonical
    stop = chat.split("val composerStopTicket", 1)[1].split("voiceMod = voiceHoldMod", 1)[0]
    for action, cap in (("retry", "Retry"), ("replacement", "Replacement")):
        click = stop.split(f"if (stop{cap} != null", 1)[1].split("scope.launch", 1)[0]
        assert f"{action}Active?.second === stop{cap} && {action}Active?.first == composerStopTicket" in click
        assert "composerStopTicket == outgoingPreflight.activeTicket" in click
        assert "composerStopTicket?.scope == turnScope() && drawerCurrent()" in click

def test_old_automation_time_leaving_card_and_exact_stop_invariants_have_negative_controls():
    assert_old_release_invariants(CHAT, CANON)
    for original, replacement in [
        ('m.role == "assistant" &&\n                                    !m.isServerEvent', 'm.role == "assistant"'),
        ("fun editRow(): Boolean = editableRow() && !m.isServerEvent", "fun editRow(): Boolean = editableRow()"),
        ("if (currentRow() && editingLocalId == m.localId", "if (true && editingLocalId == m.localId"),
        ("editingOffer?.lease?.route == turnScope()", "true"),
        ("replacementActive?.second === stopReplacement && replacementActive?.first == composerStopTicket", "true"),
        ("retryActive?.second === stopRetry && retryActive?.first == composerStopTicket", "true"),
    ]:
        assert original in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_old_release_invariants(CHAT.replace(original, replacement, 1), CANON)
    with pytest.raises((AssertionError, ValueError)):
        assert_old_release_invariants(CHAT, CANON.replace("projectCanonicalHistory(fresh.messages, scope)", "guessLocalRows()"))
