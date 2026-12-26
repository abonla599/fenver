package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class AutomationHistoryProjectionTest {
    private val scope = TaskResultScope("owner", "session")
    // Fixtures from the actual scheduled-action server's UUIDv5 receipt rules.
    private val aid = "9d56bf57-7e7a-51b7-9511-ce95dd1d4cbf"
    private val otherAid = "52d44e90-935b-561e-9cdd-4e037008fd0e"
    private val event1 = "f672a2db-4e0e-5d74-86b4-703e4554d53c"
    private val event2 = "cbcffbb6-a2ba-5133-8bf5-42b5b2215456"
    private val ref1 = "71caf463-39f1-5ab8-a10f-caa545cc48c2"
    private val ref2 = "ea0d9ebc-1585-56af-ab1c-ff34e6425b1c"
    private val taskId = "00000000-0000-4000-8000-000000000001"
    private val taskRef = "b1cfc9a3-1eb5-56ed-b5cf-eb2c153c4210"
    private val user = UiMsg("user", "question", messageRef = "u")
    private val answer = UiMsg("assistant", "answer", messageId = "done", messageRef = "a", feedback = 1)
    private val original = listOf(user, answer)
    private val storedUser = StoredMessage("user", "question", message_ref = "u")
    private val storedAnswer = StoredMessage("assistant", "answer", "done", message_ref = "a")
    private val notice1 = StoredMessage("assistant", "已创建计划", message_id = ref1,
        message_ref = ref1, automation_id = aid, automation_event_id = event1)
    private val notice2 = StoredMessage("assistant", "提醒", message_id = ref2,
        message_ref = ref2, automation_id = aid, automation_event_id = event2)
    private val task = StoredMessage("assistant", "任务结果", message_id = taskRef,
        message_ref = taskRef, task_result_id = taskId)

    @Test fun exactServerEventVectorsAndUuidVersions() {
        assertEquals(ref1, scope.expectedAutomationRef(aid, event1))
        assertEquals(ref2, scope.expectedAutomationRef(aid, event2))
        assertNotEquals(ref1, TaskResultScope("other", "session").expectedAutomationRef(aid, event1))
        assertNotEquals(ref1, TaskResultScope("owner", "other").expectedAutomationRef(aid, event1))
        assertNull(scope.expectedAutomationRef(taskId, event1))
        assertNull(scope.expectedAutomationRef(aid, taskId))
        assertNull(scope.expectedAutomationRef(aid, aid))
        assertNull(scope.expectedAutomationRef("invalid", event1))
    }

    @Test fun creationButtonTargetsOnlyGenuineScopedConfirmationNotOrdinaryRunOrModelText() {
        val confirmed = projectCanonicalHistory(listOf(notice1), scope).single()
        val run = projectCanonicalHistory(listOf(notice2), scope).single()
        val target = ScheduledAutomationTarget(aid, "session")
        assertEquals(target, scope.confirmedAutomationTarget(confirmed))
        assertNull(scope.confirmedAutomationTarget(run))
        assertNull(scope.confirmedAutomationTarget(UiMsg("assistant", "已创建计划", messageId = ref1,
            messageRef = ref1)))
        assertNull(scope.confirmedAutomationTarget(confirmed.copy(messageRef = null)))
        assertNull(scope.confirmedAutomationTarget(confirmed.copy(transient = true)))
        assertNull(scope.confirmedAutomationTarget(confirmed.copy(automationId = otherAid)))
        assertNull(scope.confirmedAutomationTarget(confirmed.copy(taskResultId = taskId)))
        assertNull(TaskResultScope("foreign", "session").confirmedAutomationTarget(confirmed))
        assertNull(TaskResultScope("owner", "other").confirmedAutomationTarget(confirmed))
        assertNull(scope.confirmedAutomationTarget(invalidateCanonicalMessageMetadata(listOf(confirmed)).single()))
    }

    @Test fun interleaveTaskAndAutomationEventsWithoutDuplicateOrFalseTurnProof() {
        val remote = listOf(notice1, storedUser, task, storedAnswer, notice2)
        val rows = (reconcileMessageMetadata(original, original, remote, scope) as MetadataReconciliation.Matched).rows
        assertEquals(listOf("已创建计划", "question", "任务结果", "answer", "提醒"), rows.map { it.content })
        assertEquals(user, rows[1])
        assertEquals(answer, rows[3])
        assertTrue(rows[0].isServerEvent)
        assertTrue(rows[2].isServerEvent)
        assertTrue(rows[4].isServerEvent)
        assertFalse(rows[3].isServerEvent)
        assertEquals("done", rows.lastOrNull { !it.transient && !it.isServerEvent }?.messageId)
        assertEquals(listOf(event1, event2), rows.mapNotNull { it.automationEventId })
        val repeat = reconcileMessageMetadata(rows, rows, remote, scope) as MetadataReconciliation.Matched
        assertEquals(rows, repeat.rows)
    }

    @Test fun invalidMarkersScopeAliasOrDualProvenanceFailClosed() {
        val malformed = listOf(
            notice1.copy(automation_id = null),
            notice1.copy(automation_event_id = null),
            notice1.copy(automation_id = taskId),
            notice1.copy(automation_event_id = taskId),
            notice1.copy(content = " "),
            notice1.copy(role = "user"),
            notice1.copy(message_ref = ref2),
            notice1.copy(message_id = "done"),
            notice1.copy(task_result_id = taskId),
            notice1.copy(reply_user_ref = "u"),
            notice1.copy(reply_to = ReplyTarget("u", "user", "question"))
        )
        for (row in malformed) assertTrue(reconcileMessageMetadata(original, original,
            listOf(storedUser, storedAnswer, row), scope) is MetadataReconciliation.Conflict)
        val canonical = listOf(storedUser, storedAnswer, notice1)
        for (wrongScope in listOf(null, TaskResultScope("other", "session"), TaskResultScope("owner", "other"))) {
            assertTrue(reconcileMessageMetadata(original, original, canonical, wrongScope) is MetadataReconciliation.Conflict)
        }
        assertTrue(reconcileMessageMetadata(original, original, canonical + notice1, scope) is MetadataReconciliation.Conflict)
        assertTrue(reconcileMessageMetadata(original, original, listOf(storedUser.copy(message_ref = ref1),
            storedAnswer, notice1), scope) is MetadataReconciliation.Conflict)
        assertTrue(reconcileMessageMetadata(original, original, listOf(storedUser.copy(message_id = ref1),
            storedAnswer, notice1), scope) is MetadataReconciliation.Conflict)
    }

    @Test fun knownAutomationCannotChangeOrDisappearAndOrdinaryConflictRemains() {
        val canonical = listOf(storedUser, notice1, storedAnswer, task)
        val rows = (reconcileMessageMetadata(original, original, canonical, scope) as MetadataReconciliation.Matched).rows
        for (remote in listOf(
            listOf(storedUser, notice1.copy(automation_id = otherAid), storedAnswer, task),
            listOf(storedUser, notice1.copy(content = "changed"), storedAnswer, task),
            listOf(storedUser, notice1.copy(automation_id = null, automation_event_id = null), storedAnswer, task),
            listOf(storedUser, storedAnswer, task),
            listOf(storedUser, notice1, storedAnswer.copy(content = "edited"), task),
            canonical + StoredMessage("assistant", "foreign ordinary row")
        )) assertTrue(reconcileMessageMetadata(rows, rows, remote, scope) is MetadataReconciliation.Conflict)
    }

    @Test fun fullReloadValidatesBothKindsAndOldServersStillWork() {
        val rows = projectCanonicalHistory(listOf(notice1, storedUser, task, storedAnswer, notice2), scope)
        assertEquals(listOf(event1, event2), rows.mapNotNull { it.automationEventId })
        assertEquals(listOf(taskId), rows.mapNotNull { it.taskResultId })
        assertThrows(IllegalArgumentException::class.java) { projectCanonicalHistory(listOf(notice1), null) }
        assertThrows(IllegalArgumentException::class.java) { projectCanonicalHistory(listOf(notice1, notice1), scope) }
        assertThrows(IllegalArgumentException::class.java) { projectCanonicalHistory(listOf(notice1.copy(task_result_id = taskId)), scope) }
        val legacy = projectCanonicalHistory(listOf(storedUser, storedAnswer))
        assertFalse(legacy.any { it.isServerEvent })
    }
}
