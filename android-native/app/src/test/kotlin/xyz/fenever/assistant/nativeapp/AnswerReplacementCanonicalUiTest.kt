package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

/** Real DTO / canonical projection / UI row identities, no model or device. */
class AnswerReplacementCanonicalUiTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val assistant = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val oldId = "9d146ad8-d870-4191-8514-0298be35e868"
    private val newId = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val newRef = "821e7e75-50a0-4826-bc0c-01bb7688438f"
    private val task = "00000000-0000-4000-8000-000000000001"
    private val otherTask = "00000000-0000-4000-8000-000000000002"
    private val rev = "a".repeat(64)
    private val later = "b".repeat(64)
    private val scope = TaskResultScope("owner", sid)
    private val target = AnswerReplacementTarget(sid, user, assistant, rev)
    private val question = StoredMessage("user", "question", message_ref = user,
        source_provider_id = JsonPrimitive("fixture-provider"))
    private val old = StoredMessage("assistant", "old", message_id = oldId, message_ref = assistant)
    private val new = StoredMessage("assistant", "new", message_id = newId, message_ref = newRef)
    private fun event(id: String, text: String): StoredMessage {
        val ref = checkNotNull(scope.expectedRef(id))
        return StoredMessage("assistant", text, message_id = ref, message_ref = ref, task_result_id = id)
    }
    private val existing = event(task, "existing task")
    private val added = event(otherTask, "new task")
    private fun detail(rows: List<StoredMessage>, revision: String = rev) =
        SessionDetail(session_id = sid, messages = rows).apply { historyRevision = revision }
    private val completed = AnswerReplacementIntent.Terminal.Completed(newId, "new")

    @Test fun confirmedReplacementKeepsOtherRowsKeysAndFeedbackNotOldAnswerIdentity() {
        val before = detail(listOf(question, existing, old))
        val visible = projectCanonicalHistory(before.messages, scope).map { row ->
            if (row.messageRef == assistant) row.copy(feedback = 1, traceExpanded = true) else row
        }
        val fresh = detail(listOf(question, existing, new, added), later)
        val rows = checkNotNull(confirmedAnswerReplacementRows(before, fresh, target, completed, scope, visible) { true })
        assertSame(visible[0], rows[0])
        assertSame(visible[1], rows[1])
        assertEquals(newRef, rows[2].messageRef)
        assertEquals(newId, rows[2].messageId)
        assertNotEquals(visible[2].localId, rows[2].localId)
        assertNull(rows[2].feedback)
        assertEquals(otherTask, rows[3].taskResultId)
        assertTrue(rows.none { it.messageRef == assistant })
        assertEquals("old", visible[2].content)
    }

    @Test fun cancelledFailureAndStaleScopeCannotPublishPartial() {
        val before = detail(listOf(question, old, existing))
        val visible = projectCanonicalHistory(before.messages, scope)
        val cancelled = AnswerReplacementIntent.Terminal.Cancelled
        val unchanged = checkNotNull(confirmedAnswerReplacementRows(before,
            detail(before.messages + added, later), target, cancelled, scope, visible) { true })
        assertSame(visible[1], unchanged[1])
        assertNull(confirmedAnswerReplacementRows(before, detail(listOf(question, new, existing), later),
            target, cancelled, scope, visible) { true })
        assertNull(confirmedAnswerReplacementRows(before, before,
            target, AnswerReplacementIntent.Terminal.Unknown, scope, visible) { true })
        assertNull(confirmedAnswerReplacementRows(before, detail(listOf(question, new, existing), later),
            target, completed, scope.copy(owner = "foreign"), visible) { true })
        assertNull(confirmedAnswerReplacementRows(before, detail(listOf(question, new, existing), later),
            target, completed, scope, visible) { false })
    }

    @Test fun changedSnapshotForgedEventOrWrongNewAnswerCannotPublish() {
        val before = detail(listOf(question, existing, old))
        val visible = projectCanonicalHistory(before.messages, scope)
        val fresh = detail(listOf(question, existing, new), later)
        assertNull(confirmedAnswerReplacementRows(before, fresh, target, completed, scope,
            visible.map { if (it.messageRef == user) it.copy(content = "edited") else it }) { true })
        assertNull(confirmedAnswerReplacementRows(before, fresh, target, completed, scope,
            visible + UiMsg("assistant", "transient", transient = true)) { true })
        assertNull(confirmedAnswerReplacementRows(before, detail(fresh.messages + added.copy(message_ref = assistant), later),
            target, completed, scope, visible) { true })
        assertNull(confirmedAnswerReplacementRows(before, detail(listOf(question, existing, new.copy(content = "wrong")), later),
            target, completed, scope, visible) { true })
        assertNull(confirmedAnswerReplacementRows(before, detail(fresh.messages, rev), target,
            completed, scope, visible) { true })
    }
    @Test fun editedPairRequiresDistinctNewUserRefProviderAndTerminalAssistant() {
        val before = detail(listOf(question, existing, old))
        val visible = projectCanonicalHistory(before.messages, scope)
        val edited = question.copy(content = "edited question", message_ref = "6b306514-a960-43ec-89bb-784447422062")
        val fresh = detail(listOf(edited, existing, new), later)
        val rows = checkNotNull(confirmedAnswerReplacementRows(before, fresh, target, completed,
            scope, visible, "edited question") { true })
        assertEquals(edited.message_ref, rows[0].messageRef)
        assertNotEquals(visible[0].localId, rows[0].localId)
        assertSame(visible[1], rows[1])
        assertNotEquals(visible[2].localId, rows[2].localId)
        for (bad in listOf(edited.copy(source_provider_id = JsonPrimitive("other")),
            edited.copy(message_id = newId), edited.copy(message_ref = user), edited.copy(content = "wrong"))) {
            assertNull(confirmedAnswerReplacementRows(before, detail(listOf(bad, existing, new), later),
                target, completed, scope, visible, "edited question") { true })
        }
        assertNull(confirmedAnswerReplacementRows(before, fresh, target, completed, scope, visible, "edited question") { false })
        assertNull(confirmedAnswerReplacementRows(before, fresh, target,
            AnswerReplacementIntent.Terminal.Cancelled, scope, visible, "edited question") { true })
    }
    @Test fun newEditedRowsUseOnlyCanonicalTimestampsAndNeverKeepOldTimes() {
        val oldQuestionWithTime = question.copy(created_at = "2026-12-01T00:00:00Z")
        val oldAnswerWithTime = old.copy(created_at = "2026-12-01T00:01:00Z")
        val before = detail(listOf(oldQuestionWithTime, oldAnswerWithTime))
        val visible = projectCanonicalHistory(before.messages, scope)
        assertNotNull(visible[0].createdAtMillis)
        assertNotNull(visible[1].createdAtMillis)
        val edited = question.copy(content = "edited", message_ref = "6b306514-a960-43ec-89bb-784447422062")
        val fresh = detail(listOf(edited, new.copy(created_at = "2026-12-27T12:00:00Z")), later)
        val rows = checkNotNull(confirmedAnswerReplacementRows(before, fresh, target, completed,
            scope, visible, "edited") { true })
        assertNull(rows[0].createdAtMillis)
        assertNotNull(rows[1].createdAtMillis)
        assertNotEquals(visible[1].createdAtMillis, rows[1].createdAtMillis)
    }
}
