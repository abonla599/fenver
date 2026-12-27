"""Scope-bound scheduler notices share safe async projection without ordinary-turn proof."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
HOST = (NATIVE / "ui/ChatUi.kt").read_text()
PROJECTION = (NATIVE / "ui/MessageHistoryProjection.kt").read_text()
IDENTITY = (NATIVE / "ui/TaskResultIdentity.kt").read_text()
API = (NATIVE / "Api.kt").read_text()
PRESENTATION = (NATIVE / "ui/ConversationPresentation.kt").read_text()


def test_only_read_scoped_automation_metadata_is_adopted():
    assert "val automation_id: String? = null" in API
    assert "val automation_event_id: String? = null" in API
    writer = (NATIVE / "SessionApi.kt").read_text()
    assert "automation_id" not in writer and "automation_event_id" not in writer
    assert 'listOf("fenver-automation", owner, sessionId, eventId)' in IDENTITY
    assert "id.version() == 5" in IDENTITY
    assert "events.add(event) && row.task_result_id == null" in IDENTITY
    assert 'row.role == "assistant" && row.content.isNotBlank()' in IDENTITY
    assert "row.message_id == ref && row.message_ref == ref" in IDENTITY
    assert "messageIds[ref] == 1 && refs[ref] == 1" in IDENTITY
    assert "if (!validAutomationRows(stored, taskScope)) return conflict()" in PROJECTION
    assert "!validTaskResultRows(rows, taskScope)" in PROJECTION and "!validAutomationRows(rows, taskScope)" in PROJECTION
    assert "snapshot[it].automationId != matchedStored[it].automation_id" in PROJECTION
    assert "snapshot[it].automationEventId != matchedStored[it].automation_event_id" in PROJECTION
    assert "row.automation_event_id !in knownEventSet" in PROJECTION


def test_automation_results_do_not_prove_or_regenerate_ordinary_response():
    assert "val isServerEvent: Boolean get() = taskResultId != null || automationId != null || automationEventId != null" in HOST
    assert "val latestCanonical = messages.lastOrNull { !it.transient && !it.isServerEvent }" in HOST
    assert "canonicalHistoryMatchesThisTurn(doneId," in HOST
    # Server eligibility is authoritative; a validated event may follow the
    # latest ordinary pair, but is never itself a model edit/replay target.
    replacement = HOST.split("fun replacementRow(): Boolean =", 1)[1].split("val answered =", 1)[0]
    assert 'm.role == "assistant" &&\n                                    !m.isServerEvent' in replacement
    assert 'fun editRow(): Boolean = editableRow() && !m.isServerEvent' in replacement
    assert 'it.grant.userRef == m.messageRef' in replacement
    assert 'it.grant.assistantRef == m.messageRef' in HOST
    request = HOST.split("suspend fun requestReplacementMenu(", 1)[1].split("fun openSession(", 1)[0]
    assert "(if (edit) receipt.userRef else receipt.assistantRef) != ref" in request
    assert 'it.role == (if (edit) "user" else "assistant") && !it.isServerEvent' in request
    canon = (NATIVE / "ui/AnswerReplacementCanonical.kt").read_text()
    assert "validTaskResultRows(fresh.messages, scope)" in canon and "validAutomationRows(fresh.messages, scope)" in canon
    recon = (NATIVE / "AnswerReplacementReconciliation.kt").read_text()
    assert "val ordinary = old.filterNot { it.serverEvent }" in recon
    assert "if (feedbackAvailable)" in PRESENTATION
    assert "!row.isServerEvent" in (NATIVE / "ui/ModelFeedbackPolicy.kt").read_text()
