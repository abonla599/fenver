package xyz.fenever.assistant.nativeapp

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
}
