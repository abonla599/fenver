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
    assert "m.isServerEvent || index != messages.lastIndex" in HOST
    assert 'm.role == "assistant" && !m.isServerEvent' in HOST
    assert "if (feedbackAvailable)" in PRESENTATION
    assert "!row.isServerEvent" in (NATIVE / "ui/ModelFeedbackPolicy.kt").read_text()
