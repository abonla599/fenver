package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class MessageHistoryProjectionTest {
    @Test fun canonicalReloadRestoresServerOwnedRowsAndAttachmentsAndTrace() {
        val quote = ReplyTarget(message_ref = "target", role = "assistant", excerpt = "原消息")
        val trace = listOf(buildJsonObject { put("kind", "search"); put("source", "bing"); put("query", "test") })
        val remote = StoredMessage("user", "消息", "id", "m",
            attachments = listOf(AttachmentDto("file", "a.jpg", "image", 123)),
            trace = trace, message_ref = "ref", reaction = "✅", reply_to = quote)
        val rows = projectCanonicalHistory(listOf(remote, remote.copy(message_ref = "ref2")))
        assertEquals(2, rows.size)
        assertNotEquals(rows[0].localId, rows[1].localId)
        val row = rows[0]
        assertEquals("user", row.role)
        assertEquals("消息", row.content)
        assertEquals("id", row.messageId)
        assertEquals("m", row.model)
        assertEquals(listOf(AttItem("file", "a.jpg", "image", 123)), row.attachments)
        assertEquals("bing", row.trace.single().source)
        assertEquals("ref", row.messageRef)
        assertEquals("✅", row.reaction)
        assertEquals(quote, row.replyTo)
        assertFalse(row.transient)
        val legacy = projectCanonicalHistory(listOf(StoredMessage("user", "legacy"))).single()
        assertTrue(legacy.attachments.isEmpty())
        assertTrue(legacy.trace.isEmpty())
        assertNull(legacy.messageRef)
    }

    @Test fun timeOnlyComesFromExactCanonicalReferenceAndClearsOnConflictOrMissingTime() {
        val stamp = "2026-12-25T15:03:04+00:00"
        val remote = StoredMessage("user", "a", message_ref = "ref", created_at = stamp)
        val millis = parseCanonicalMessageTime(stamp)!!
        assertEquals(millis, projectCanonicalHistory(listOf(remote)).single().createdAtMillis)
        assertNull(projectCanonicalHistory(listOf(remote.copy(message_ref = null))).single().createdAtMillis)
        assertNull(projectCanonicalHistory(listOf(remote.copy(created_at = "invalid"))).single().createdAtMillis)
        val original = UiMsg("user", "a")
        val matched = reconcileMessageMetadata(listOf(original), listOf(original), listOf(remote)) as MetadataReconciliation.Matched
        val row = matched.rows.single()
        assertEquals(millis, row.createdAtMillis)
        assertEquals(original.localId, row.localId)
        val legacy = reconcileMessageMetadata(listOf(row), listOf(row), listOf(remote.copy(created_at = null))) as MetadataReconciliation.Matched
        assertNull(legacy.rows.single().createdAtMillis)
        val conflict = reconcileMessageMetadata(listOf(row), listOf(row), listOf(remote.copy(message_ref = "other"))) as MetadataReconciliation.Conflict
        assertNull(conflict.rows.single().createdAtMillis)
    }

    @Test fun ordinaryRefreshRejectsEditOrAppendDuringRead() {
        val original = UiMsg("user", "a")
        val stored = listOf(StoredMessage("user", "a", message_ref = "r"))
        assertSame(MetadataReconciliation.Stale,
            reconcileMessageMetadata(listOf(original), listOf(original.copy(content = "b")), stored))
        assertSame(MetadataReconciliation.Stale,
            reconcileMessageMetadata(listOf(original), listOf(original, UiMsg("assistant", "new")), stored))
    }

    @Test fun normalMatchOverlaysOnlyAuthorizedMetadataKeepsLocalKeysAndTrace() {
        val original = UiMsg("assistant", "a", model = "local", feedback = 1,
            attachments = listOf(AttItem("a", "a", "image", 5)),
            trace = listOf(TraceItem("thinking", "local trace")), traceExpanded = true)
        val warning = UiMsg("assistant", "warning", transient = true)
        val quote = ReplyTarget("q", "user", "excerpt")
        val stored = listOf(StoredMessage("assistant", "a", model = "remote",
            message_ref = "r", reaction = "❤️", reply_to = quote))
        val matched = reconcileMessageMetadata(listOf(original), listOf(original, warning), stored)
            as MetadataReconciliation.Matched
        assertEquals(original.copy(messageRef = "r", reaction = "❤️", replyTo = quote), matched.rows[0])
        assertSame(warning, matched.rows[1])
    }

    @Test fun confirmedReferenceConflictInvalidatesOnlyPersistedMetadata() {
        val quote = ReplyTarget("q", "assistant", "excerpt")
        val row = UiMsg("user", "a", messageRef = "r", reaction = "❤️", replyTo = quote)
        val warning = UiMsg("assistant", "warning", transient = true)
        val original = listOf(row, warning)
        val remote = listOf(StoredMessage("user", "a", message_ref = "other"))
        val conflict = reconcileMessageMetadata(listOf(row), original, remote)
            as MetadataReconciliation.Conflict
        assertEquals(row.copy(messageRef = null, reaction = null, replyTo = null), conflict.rows[0])
        assertSame(warning, conflict.rows[1])
        assertEquals("r", original[0].messageRef)
    }

    @Test fun ambiguousOrLegacyRowsDoNotAcquireReferencesOrReactions() {
        val a = UiMsg("user", "same")
        val b = UiMsg("user", "same")
        val c = UiMsg("assistant", "unique", reaction = "👍")
        val rows = listOf(a, b, c)
        val stored = listOf(StoredMessage("user", "same", message_ref = "a", reaction = "❤️"),
            StoredMessage("user", "same", message_ref = "b", reaction = "✅"),
            StoredMessage("assistant", "unique"))
        val matched = reconcileMessageMetadata(rows, rows, stored) as MetadataReconciliation.Matched
        assertEquals(listOf(a, b, c.copy(reaction = null)), matched.rows)
        assertEquals(rows.map { it.localId }, matched.rows.map { it.localId })
    }

    @Test fun localUserReceiptReconcilesExactRowWithoutDuplicateOrFalseRef() {
        val ref = "00000000-0000-4000-8000-000000000001"
        val local = UiMsg("user", "same", localSend =
            LocalSendPresentation("queue-1", canonicalRefRequired = true).observeStart(ref))
        val sibling = UiMsg("user", "same", messageRef = "known")
        val snapshot = listOf(sibling, local)
        val stored = listOf(StoredMessage("user", "same", message_ref = "known"),
            StoredMessage("user", "same", message_ref = ref))
        val matched = reconcileMessageMetadata(snapshot, snapshot, stored) as MetadataReconciliation.Matched
        assertEquals(2, matched.rows.size)
        assertEquals(local.localId, matched.rows.last().localId)
        assertEquals("queue-1", matched.rows.last().localSend?.queueIntentId)
        assertEquals(LocalSendPhase.CANONICAL, matched.rows.last().localSend?.phase)
        assertEquals(ref, matched.rows.last().messageRef)
        assertTrue(reconcileMessageMetadata(snapshot, snapshot,
            listOf(stored[0], stored[1].copy(message_ref = "different"))) is MetadataReconciliation.Conflict)
        // The receipt never becomes the actionable ref before canonical matching.
        assertNull(local.messageRef)
    }

    @Test fun legacyCanonicalReadCanConfirmWithoutPretendingAnEarlyReceipt() {
        val local = UiMsg("user", "legacy", localSend = LocalSendPresentation("legacy-queue"))
        val stored = listOf(StoredMessage("user", "legacy"))
        val matched = reconcileMessageMetadata(listOf(local), listOf(local), stored) as MetadataReconciliation.Matched
        assertNull(matched.rows.single().messageRef)
        assertEquals(LocalSendPhase.CANONICAL, matched.rows.single().localSend?.phase)
        assertEquals("legacy-queue", matched.rows.single().localSend?.queueIntentId)
    }


    @Test fun explicitReadonlyDisplayKeepsOriginalAndClearsStalePresentation() {
        val typed = Json.parseToJsonElement("""{"version":1,"type":"List","items":["薄荷","罗勒"]}""")
        val remote = StoredMessage("assistant", "完整原文", "answer", message_ref = "ref",
            readonly_display = typed)
        val row = projectCanonicalHistory(listOf(remote)).single()
        assertEquals("完整原文", row.content)
        assertEquals(ReadonlyDisplay.Items(listOf("薄荷", "罗勒")),
            parseReadonlyDisplay(row.readonlyDisplaySource))
        assertNull(projectCanonicalHistory(listOf(remote.copy(readonly_display = null))).single().readonlyDisplaySource)
        assertNull(canonicalReadonlyDisplaySource(remote.copy(role = "user")))
        assertNull(canonicalReadonlyDisplaySource(remote.copy(message_id = null)))
        assertNull(canonicalReadonlyDisplaySource(remote.copy(task_result_id = "task")))
        assertNull(canonicalReadonlyDisplaySource(remote.copy(readonly_display = JsonPrimitive(typed.toString()))))
        assertNull(canonicalReadonlyDisplaySource(remote.copy(readonly_display =
            Json.parseToJsonElement("""{"version":2,"type":"Text","text":"unknown"}"""))))
        val matched = reconcileMessageMetadata(listOf(row), listOf(row),
            listOf(remote.copy(readonly_display = null))) as MetadataReconciliation.Matched
        assertEquals("完整原文", matched.rows.single().content)
        assertNull(matched.rows.single().readonlyDisplaySource)
        assertNull(invalidateCanonicalMessageMetadata(listOf(row)).single().readonlyDisplaySource)
    }

    @Test fun readonlyFieldDoesNotRelaxLegacyIdleWireClassification() {
        val json = Json { ignoreUnknownKeys = true }
        val ordinary = """{"role":"assistant","content":"original","message_id":"answer","message_ref":"ref"}"""
        val typed = ordinary.dropLast(1) + ""","readonly_display":{"version":1,"type":"Text","text":"view"}}"""
        val old = json.decodeMessageMetadata("""{"messages":[$ordinary]}""")
        val next = json.decodeMessageMetadata("""{"messages":[$typed]}""")
        assertEquals(IdleFields.PLAIN, old.idleFields)
        assertEquals(IdleFields.EVENTS_ONLY, next.idleFields)
        assertEquals("original", projectCanonicalHistory(next.messages).single().content)
        assertNotNull(projectCanonicalHistory(next.messages).single().readonlyDisplaySource)
    }
}
