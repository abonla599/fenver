package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class TaskResultHistoryTest {
    private val scope = TaskResultScope("owner", "session")
    private val tid1 = "00000000-0000-4000-8000-000000000001"
    private val tid2 = "00000000-0000-4000-8000-000000000002"
    private val ref1 = "b1cfc9a3-1eb5-56ed-b5cf-eb2c153c4210"
    private val ref2 = "e7171ddb-1ed7-5c02-8ad1-86f8e0da842c"
    private val user = UiMsg("user", "question", messageRef = "user-ref")
    private val answer = UiMsg("assistant", "answer", messageId = "done", messageRef = "answer-ref", feedback = 1)
    private val serverUser = StoredMessage("user", "question", message_ref = "user-ref")
    private val serverAnswer = StoredMessage("assistant", "answer", "done", message_ref = "answer-ref")
    private val result1 = StoredMessage("assistant", "result one", message_id = ref1,
        message_ref = ref1, task_result_id = tid1)
    private val result2 = StoredMessage("assistant", "result two", message_id = ref2,
        message_ref = ref2, task_result_id = tid2)
    private val snapshot = listOf(user, answer)

    @Test fun unansweredRetrySkipsOnlyVerifiedEvents() {
        val route = TaskResultScope("owner", tid1)
        val eventRef = checkNotNull(route.expectedRef(tid2))
        val event = result2.copy(message_ref = eventRef, message_id = eventRef)
        val question = serverUser.copy(message_ref = tid2, source_provider_id = JsonPrimitive("fixture-provider"))
        fun receipt(vararg rows: StoredMessage): String? {
            projectCanonicalHistory(rows.toList(), route)
            return SessionDetail(session_id = tid1, messages = rows.toList()).apply {
                historyRevision = "a".repeat(64)
                retrySession = tid1
            }.retryRef()
        }
        assertEquals(tid2, receipt(question, event))
        assertNull(receipt(question, serverAnswer, event))
        assertThrows(CanonicalHistoryIntegrityException::class.java) { receipt(question, result2) }
    }

    @Test fun serverUuid5ProtocolVectorsAreScopeBound() {
        // Independent Python-side uuid.uuid5 namespace + JSON fixtures.
        assertEquals(ref1, scope.expectedRef(tid1))
        assertEquals(ref2, scope.expectedRef(tid2))
        assertEquals("ce84694e-6104-5ba0-9681-61ee7157749a", TaskResultScope("owner-2", "session").expectedRef(tid1))
        assertEquals("d4787bde-a383-5dd2-bc6e-9e9a360718eb", TaskResultScope("owner", "session-2").expectedRef(tid1))
        assertEquals("1cef5b2e-2c4a-51dc-ba6f-534942dc9d8b",
            TaskResultScope("用户 \"x\"\\", "会话\n").expectedRef(tid1))
        assertNull(scope.expectedRef("0-0-4000-8000-1"))
        assertNull(scope.expectedRef(ref1))
        assertNull(TaskResultScope("", "session").expectedRef(tid1))
    }

    @Test fun onlyNewCanonicalResultsSpliceInActualOrderAndNeverDuplicate() {
        val remote = listOf(result1, serverUser, serverAnswer, result2)
        val first = reconcileMessageMetadata(snapshot, snapshot, remote, scope) as MetadataReconciliation.Matched
        assertEquals(listOf("result one", "question", "answer", "result two"), first.rows.map { it.content })
        assertEquals(user.localId, first.rows[1].localId)
        assertEquals(answer, first.rows[2]) // local UI feedback survives metadata refresh
        assertEquals(listOf(tid1, tid2), first.rows.mapNotNull { it.taskResultId })
        val repeat = reconcileMessageMetadata(first.rows, first.rows, remote, scope) as MetadataReconciliation.Matched
        assertEquals(first.rows, repeat.rows)
        assertEquals(first.rows.map { it.localId }, repeat.rows.map { it.localId })
    }

    @Test fun interleavedOrdinaryTurnRetainsItsIndependentDoneProof() {
        val remote = listOf(serverUser, result1, serverAnswer, result2)
        val rows = (reconcileMessageMetadata(snapshot, snapshot, remote, scope) as MetadataReconciliation.Matched).rows
        assertEquals(listOf("question", "result one", "answer", "result two"), rows.map { it.content })
        val latestOrdinary = rows.lastOrNull { !it.transient && it.taskResultId == null }
        assertEquals(answer.localId, latestOrdinary?.localId)
        assertEquals("done", latestOrdinary?.messageId)
        // A result receipt must never act as an ordinary stream's done proof.
        assertNotEquals(ref2, latestOrdinary?.messageId)
    }

    @Test fun unknownOrdinaryAppendEditReorderOrRemovalStillConflicts() {
        val candidates = listOf(
            listOf(serverUser, serverAnswer, result1, StoredMessage("assistant", "foreign")),
            listOf(serverUser, serverAnswer.copy(content = "edited"), result1),
            listOf(serverAnswer, result1, serverUser),
            listOf(serverAnswer, result1),
            listOf(serverUser.copy(message_ref = "different"), serverAnswer, result1)
        )
        for (remote in candidates) {
            val conflict = reconcileMessageMetadata(snapshot, snapshot, remote, scope) as MetadataReconciliation.Conflict
            assertEquals(snapshot.map { it.content }, conflict.rows.map { it.content })
            assertTrue(conflict.rows.all { it.messageRef == null })
        }
    }

    @Test fun wrongScopeMalformedRoleReceiptOrDuplicateResultsCannotAppend() {
        val malformed = listOf(
            result1.copy(role = "user"), result1.copy(task_result_id = "x"),
            result1.copy(message_ref = ref2), result1.copy(message_id = "done"),
            result1.copy(content = " "), result1.copy(message_id = null)
        )
        for (row in malformed) assertTrue(reconcileMessageMetadata(snapshot, snapshot,
            listOf(serverUser, serverAnswer, row), scope) is MetadataReconciliation.Conflict)
        val remote = listOf(serverUser, serverAnswer, result1)
        for (wrongScope in listOf(null, TaskResultScope("owner-2", "session"), TaskResultScope("owner", "session-2")))
            assertTrue(reconcileMessageMetadata(snapshot, snapshot, remote, wrongScope) is MetadataReconciliation.Conflict)
        assertTrue(reconcileMessageMetadata(snapshot, snapshot, remote + result1, scope) is MetadataReconciliation.Conflict)
        assertTrue(reconcileMessageMetadata(snapshot, snapshot,
            listOf(serverUser.copy(message_id = ref1), serverAnswer, result1), scope) is MetadataReconciliation.Conflict)
        assertTrue(reconcileMessageMetadata(snapshot, snapshot,
            listOf(serverUser.copy(message_ref = ref1), serverAnswer, result1), scope) is MetadataReconciliation.Conflict)
    }

    @Test fun knownResultCannotChangeContentBeReclassifiedOrDisappear() {
        val remote = listOf(serverUser, result1, serverAnswer)
        val rows = (reconcileMessageMetadata(snapshot, snapshot, remote, scope) as MetadataReconciliation.Matched).rows
        for (changed in listOf(
            listOf(serverUser, result1.copy(content = "tampered"), serverAnswer),
            listOf(serverUser, result1.copy(task_result_id = null), serverAnswer),
            listOf(serverUser, serverAnswer),
            listOf(serverUser, serverAnswer, result1)
        )) assertTrue(reconcileMessageMetadata(rows, rows, changed, scope) is MetadataReconciliation.Conflict)
    }

    @Test fun inFlightChangesAreStaleAndLocalTransientRowsArePreserved() {
        val remote = listOf(serverUser, serverAnswer, result1)
        assertSame(MetadataReconciliation.Stale, reconcileMessageMetadata(snapshot,
            snapshot + UiMsg("user", "another turn"), remote, scope))
        val transient = UiMsg("assistant", "local warning", transient = true)
        val rows = (reconcileMessageMetadata(snapshot, snapshot + transient, remote, scope)
            as MetadataReconciliation.Matched).rows
        assertSame(transient, rows[2])
        assertEquals(tid1, rows[3].taskResultId)
    }

    @Test fun reopenLoadsCanonicalResultButRejectsInvalidMarker() {
        val rows = projectCanonicalHistory(listOf(serverUser, result1, serverAnswer), scope)
        assertEquals(tid1, rows[1].taskResultId)
        assertEquals(ref1, rows[1].messageRef)
        assertThrows(IllegalArgumentException::class.java) {
            projectCanonicalHistory(listOf(result1), TaskResultScope("other", "session"))
        }
        assertThrows(IllegalArgumentException::class.java) { projectCanonicalHistory(listOf(result1, result1), scope) }
    }
}
