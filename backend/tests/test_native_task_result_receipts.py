"""Server-owned task result sync: scoped read, no ordinary-history exemption."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
HOST = (NATIVE / "ui/ChatUi.kt").read_text()
PROJECTION = (NATIVE / "ui/MessageHistoryProjection.kt").read_text()
IDENTITY = (NATIVE / "ui/TaskResultIdentity.kt").read_text()
API = (NATIVE / "Api.kt").read_text()


def test_task_result_marker_is_read_only_and_bound_to_current_get():
    assert "val task_result_id: String? = null" in API
    assert "task_result_id" not in (NATIVE / "SessionApi.kt").read_text()
    refresh = HOST.split("suspend fun refreshMessageMetadata(", 1)[1].split("/* 会话/模型选择", 1)[0]
    assert refresh.index("detail.session_id != sid) return false") < refresh.index("if (!publishCurrent()) return false")
    assert refresh.index("if (!publishCurrent()) return false") < refresh.index("TaskResultScope(requestScope.owner, sid)")
    assert "TaskResultScope(catalogIdentity.owner, request.sessionId)" in HOST
    assert "row.role == \"assistant\"" in IDENTITY
    assert "row.message_id == ref && row.message_ref == ref" in IDENTITY
    assert "messageIds[ref] == 1 && refs[ref] == 1" in IDENTITY
    assert "id.version() == 4" in IDENTITY
    assert "UUID.fromString" in IDENTITY
    assert 'listOf("fenver-task-result", owner, sessionId, taskId)' in IDENTITY


def test_idle_poll_is_current_read_only_and_cannot_publish_during_new_send():
    poll = HOST.split("// Background task results are appended by the server", 1)[1].split("/* 会话/模型选择", 1)[0]
    assert "LaunchedEffect(identityId, navigationServer, sessionId, sessionEpoch, foreground)" in poll
    assert "delay(8_000)" in poll
    assert "navigation.current(pollTicket, ::identityCurrent)" in poll
    assert "outgoingPreflight.activeTicket == null" in poll
    assert "!busy && !preparingSend && !streamVisible" in poll
    assert "!awaitingReplySync && !historyWritesBlocked()" in poll
    assert "refreshMessageMetadata(publishCurrent = ::pollCurrent)" in poll
    assert "persist(" not in poll and "sendNow(" not in poll


def test_projection_validates_result_only_exception_and_preserves_ordinary_proof():
    assert "if (!validTaskResultRows(stored, taskScope)) return conflict()" in PROJECTION
    assert "row.task_result_id != null && row.task_result_id !in knownResultSet" in PROJECTION
    assert "snapshot[it].taskResultId != matchedStored[it].task_result_id" in PROJECTION
    assert "if (match == null) return conflict()" in PROJECTION
    assert "rows.add(projectStoredMessage(stored[remoteIndex++]))" in PROJECTION
    assert "val latestCanonical = messages.lastOrNull { !it.transient && !it.isServerEvent }" in HOST
    assert "canonicalHistoryMatchesThisTurn(doneId," in HOST
    assert '!m.isServerEvent &&' in HOST
