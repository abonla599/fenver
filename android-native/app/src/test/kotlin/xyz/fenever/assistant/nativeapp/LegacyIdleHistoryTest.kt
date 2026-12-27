package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class LegacyIdleHistoryTest {
    // Synthetic SessionRoutes GETs before/after a remote turn and published task.
    private fun fixture(name: String) = checkNotNull(javaClass.getResource("/legacy/$name")).readText()
    private fun read(name: String, text: String = fixture("$name.json")) =
        Json { ignoreUnknownKeys = true }.decodeMessageMetadata(text).apply {
            historyRevision = fixture("$name.rev")
        }
    private val opened = read("open")
    private val scope = TaskResultScope("synthetic-owner", opened.session_id)
    private val rows = projectCanonicalHistory(opened.messages, scope)

    private val who = RenewalIdentity(scope.owner, "https://fixture.invalid", 3)
    private val history = HistoryRevision<UiMsg>().apply {
        reconcile(beginRead(), who, scope.sessionId, 7, rows, opened.historyRevision, legacyWire = opened.legacyWire)
    }
    private val ticket = history.beginRead()
    private val prefix = history.legacyPrefix(ticket, who, scope.sessionId, 7, rows)

    @Test fun legacyPutThenRemoteTurnAndTask() {
        val poll = read("poll")
        val result = reconcileIdleHistory(rows, rows, poll, scope, prefix)
        assertTrue("expected append, got ${result.javaClass.simpleName}", result is MetadataReconciliation.Matched)
        val merged = (result as MetadataReconciliation.Matched).rows
        assertEquals(poll.messages.map { it.content }, merged.map { it.content })
        rows.indices.forEach { assertSame(rows[it], merged[it]); assertNull(merged[it].createdAtMillis) }
        assertTrue(merged.drop(rows.size).all { it.createdAtMillis != null })
        assertNotNull(merged.last().taskResultId)
    }

    @Test fun onlyThePublishedGetCanProveThePrefix() {
        assertNotNull(prefix)
        for (other in listOf(who.copy(owner = "other"), who.copy(server = "https://other.invalid"),
            who.copy(generation = 4))) assertNull(history.legacyPrefix(ticket, other, scope.sessionId, 7, rows))
        assertNull(history.legacyPrefix(ticket, who, "other", 7, rows))
        assertNull(history.legacyPrefix(ticket, who, scope.sessionId, 8, rows))
        assertNull(history.legacyPrefix(ticket, who, scope.sessionId, 7, rows.reversed()))
        history.beginRead()
        assertNull(history.legacyPrefix(ticket, who, scope.sessionId, 7, rows))
        assertTrue(reconcileIdleHistory(rows, rows, read("poll"), scope) is MetadataReconciliation.Conflict)
    }

    private fun changed(index: Int, update: MutableMap<String, JsonElement>.() -> Unit): SessionDetail {
        val document = Json.parseToJsonElement(fixture("poll.json")).jsonObject
        val messages = document.getValue("messages").jsonArray.toMutableList()
        messages[index] = JsonObject(messages[index].jsonObject.toMutableMap().apply(update))
        return read("poll", JsonObject(document + ("messages" to JsonArray(messages))).toString())
    }

    @Test fun rejectHiddenChangesUnsupportedRowsAndUndatedSuffix() {
        fun reject(detail: SessionDetail) {
            assertTrue(reconcileIdleHistory(rows, rows, detail, scope, prefix) is MetadataReconciliation.Conflict)
        }
        reject(changed(1) { put("memory_ids", JsonArray(listOf(JsonPrimitive("changed")))) })
        reject(changed(1) { put("future", JsonNull) })
        reject(changed(1) { put("attachments", JsonArray(emptyList())) })
        reject(changed(1) { put("created_at", JsonNull) })
        for (i in rows.size until read("poll").messages.size) reject(changed(i) { remove("created_at") })
        reject(changed(4) { put("task_result_id", JsonPrimitive(scope.sessionId)) })
        assertNull(read("open", fixture("open.json").replace("reaction", "future")).legacyWire)
    }
}
