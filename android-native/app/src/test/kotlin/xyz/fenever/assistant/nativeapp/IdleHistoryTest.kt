package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class IdleHistoryTest {
    private fun id(n: Int) = "00000000-0000-4000-8000-" + n.toString().padStart(12, '0')
    private val scope = TaskResultScope("owner", id(1))
    private val stamp = "2026-12-25T15:03:04+00:00"
    private val previous = StoredMessage("user", "old", message_ref = id(2), created_at = stamp)
    private val question = previous.copy(content = "remote", message_ref = id(3),
        source_provider_id = JsonPrimitive("synthetic"))
    private val answer = StoredMessage("assistant", "answer", id(4), message_ref = id(5), created_at = stamp)
    private val ref = scope.expectedRef(id(6))
    private val task = StoredMessage("assistant", "finished", ref, message_ref = ref,
        task_result_id = id(6), created_at = stamp)
    private val initial = projectCanonicalHistory(listOf(previous), scope)
    private val latest = listOf(previous, question, answer, task)

    private val json = Json { ignoreUnknownKeys = true }
    private fun detail(remote: List<StoredMessage>, extra: String = ""): SessionDetail {
        val text = json.encodeToString(SessionDetail.serializer(), SessionDetail(scope.sessionId, messages = remote))
        return json.decodeMessageMetadata(text.replace("\"remote\"", "\"remote\"" + extra)).apply {
            historyRevision = "a".repeat(64)
        }
    }

    @Test fun ordinaryAndTaskInOneReadOrAcrossPolls() {
        fun poll(rows: List<UiMsg>, remote: List<StoredMessage>) =
            (reconcileIdleHistory(rows, rows, detail(remote), scope) as MetadataReconciliation.Matched).rows
        val traced = answer.copy(trace = listOf(buildJsonObject { put("kind", "thinking"); put("text", "step") }))
        assertEquals("step", poll(initial, listOf(previous, question, traced, task))[2].trace.single().text)
        val direct = poll(initial, latest)
        assertEquals(latest.map { it.content }, direct.map { it.content })
        assertEquals(initial.single(), direct.first())
        val partial = poll(initial, latest.take(2))
        val complete = poll(poll(partial, latest.take(3)), latest)
        assertEquals(direct.map { it.messageRef }, complete.map { it.messageRef })
        assertEquals(complete, poll(complete, latest))
    }

    @Test fun rejectUnverifiedRowsChangedPrefixAndForeignReceipts() {
        fun rejected(read: SessionDetail, route: TaskResultScope = scope) {
            val result = reconcileIdleHistory(initial, initial, read, route) as MetadataReconciliation.Conflict
            assertEquals(initial.map { it.content }, result.rows.map { it.content })
            assertNull(result.rows.single().messageRef)
        }
        rejected(detail(latest, ",\"future_field\":null"))
        rejected(detail(latest).apply { historyRevision = null })
        rejected(detail(latest), scope.copy(owner = "other"))
        rejected(detail(listOf(previous, task.copy(model = "unsupported"))))
        rejected(detail(latest + task))
        rejected(detail(latest + answer.copy(message_ref = id(7))))
        rejected(detail(latest + answer.copy(message_ref = id(4), message_id = id(7))))
        rejected(detail(latest.dropLast(1) + task.copy(message_id = id(7))))
        for (changed in listOf(previous.copy(content = "changed"), previous.copy(message_ref = id(7)),
            previous.copy(created_at = "2026-12-25T15:03:05+00:00")))
            rejected(detail(listOf(changed) + latest.drop(1)))
        for (bad in listOf(question.copy(source_provider_id = null), question.copy(message_ref = id(2)),
            question.copy(source_provider_id = JsonPrimitive(3)), question.copy(reaction = "unknown"),
            question.copy(upload_ids = JsonArray(emptyList())), question.copy(created_at = "bad"),
            answer.copy(trace = listOf(buildJsonObject { put("kind", "future") })),
            answer.copy(message_id = null), answer.copy(message_ref = "bad"), answer.copy(content = " ")))
            rejected(detail(listOf(previous, bad, task)))
    }

    @Test fun supersededPollCannotPublishEvenWhenRowsAreIdentical() {
        val history = HistoryRevision<UiMsg>()
        val poll = history.beginRead()
        val latestRead = history.beginRead()
        assertFalse(history.isCurrentRead(poll))
        assertTrue(history.isCurrentRead(latestRead))
        val who = RenewalIdentity(scope.owner, "https://fixture.invalid", 1)
        history.reconcile(latestRead, who, scope.sessionId, 1, initial, "a".repeat(64))
        assertNotNull(history.consume(who, scope.sessionId, 1, initial))
        assertFalse(history.isCurrentRead(latestRead))
    }

    @Test fun localStateAndStaleReads() {
        val old = initial.single().copy(traceExpanded = true, feedback = 1, model = "local label")
        val warning = UiMsg("assistant", "local", transient = true)
        val active = listOf(old, warning)
        val read = detail(listOf(previous, question, task, answer))
        val rows = (reconcileIdleHistory(listOf(old), active, read, scope) as MetadataReconciliation.Matched).rows
        assertSame(old, rows[0])
        assertSame(warning, rows[1])
        assertEquals(listOf("remote", "finished", "answer"), rows.drop(2).map { it.content })
        assertSame(MetadataReconciliation.Stale, reconcileIdleHistory(listOf(old), rows, read, scope))
        assertSame(MetadataReconciliation.Stale, reconcileIdleHistory(initial, initial, read, scope.copy(sessionId = id(7))))
        val sending = listOf(old.copy(localSend = LocalSendPresentation()))
        assertTrue(reconcileIdleHistory(sending, sending, read, scope) is MetadataReconciliation.Conflict)
        assertTrue(reconcileMessageMetadata(initial, initial, latest, scope) is MetadataReconciliation.Conflict)
    }
}
