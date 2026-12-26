package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ReplyTarget
import xyz.fenever.assistant.nativeapp.StoredMessage
import kotlin.random.Random
import kotlin.coroutines.*

class CanonicalIntegrityAuditTest {
    private val scope = TaskResultScope("synthetic-owner", "synthetic-session")
    private val newReceipt = "00000000-0000-4000-8000-000000000011"
    private val foreignReceipt = "00000000-0000-4000-8000-000000000012"
    private val taskId = "00000000-0000-4000-8000-000000000001"
    private val aid = "9d56bf57-7e7a-51b7-9511-ce95dd1d4cbf"
    private val eventId = "f672a2db-4e0e-5d74-86b4-703e4554d53c"
    private val taskRef = scope.expectedRef(taskId)!!
    private val eventRef = scope.expectedAutomationRef(aid, eventId)!!
    private val target = StoredMessage("assistant", "original", "answer-id", message_ref = "target",
        created_at = "2026-12-25T15:00:00+00:00")
    private val quote = ReplyTarget("target", "assistant", "original")
    private val reply = StoredMessage("user", "same text", message_ref = newReceipt, reply_to = quote,
        created_at = "2026-12-25T15:01:00+00:00")
    private val other = reply.copy(message_ref = foreignReceipt, created_at = "2026-12-25T15:02:00+00:00")
    private val answer = StoredMessage("assistant", "answer", "done-id", message_ref = "reply-answer",
        reply_to = quote, reply_user_ref = newReceipt, created_at = "2026-12-25T15:03:00+00:00")
    private val task = StoredMessage("assistant", "task result", taskRef, message_ref = taskRef,
        task_result_id = taskId, created_at = "2026-12-25T15:04:00+00:00")
    private val event = StoredMessage("assistant", "event", eventRef, message_ref = eventRef,
        automation_id = aid, automation_event_id = eventId, created_at = "2026-12-25T15:05:00+00:00")

    private fun localQuoteSnapshot(receipt: String? = newReceipt): List<UiMsg> = listOf(
        projectCanonicalHistory(listOf(target), scope).single(),
        UiMsg("user", "same text", replyTo = quote,
            localSend = LocalSendPresentation().observeStart(receipt)),
        UiMsg("assistant", "answer", messageId = "done-id"))

    @Test fun exactReceiptWinsEvenWithOtherDeviceIdenticalReplyButNeverLegacyOrWrongReceipt() {
        val snapshot = localQuoteSnapshot()
        val accepted = reconcileCanonicalReplyHistory(snapshot, snapshot,
            listOf(target, reply, task, other, answer, event), scope, "target", newReceipt)!!
        assertEquals(listOf("original", "same text", "task result", "same text", "answer", "event"), accepted.map { it.content })
        val thread = relatedReplyRows(accepted, accepted.first())
        assertEquals(listOf(newReceipt, foreignReceipt, "reply-answer"), thread.map { it.messageRef })
        assertEquals("done-id", accepted.last { !it.isServerEvent }.messageId)
        assertEquals(parseCanonicalMessageTime(reply.created_at), accepted[1].createdAtMillis)
        assertNull(reconcileCanonicalReplyHistory(snapshot, snapshot,
            listOf(target, other, answer), scope, "target", newReceipt))
        assertNull(reconcileCanonicalReplyHistory(snapshot, snapshot,
            listOf(target, reply, answer), scope, "target", foreignReceipt))
        val legacy = localQuoteSnapshot(null)
        assertNull(reconcileCanonicalReplyHistory(legacy, legacy,
            listOf(target, reply, answer), scope, "target", null))
        assertNull(reconcileCanonicalReplyHistory(legacy, legacy,
            listOf(target, reply, answer), scope, "target", newReceipt))
    }

    @Test fun quoteTerminalRequiresActualLinkedAssistantNotAnOrdinaryDuplicateIdOrEvent() {
        val linked = projectCanonicalHistory(listOf(target, reply, answer), scope).last()
        assertTrue(canonicalQuotedAnswerMatchesReceipt(linked, "target", newReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked, "target", foreignReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked.copy(replyUserRef = null), "target", newReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked.copy(replyTo = null), "target", newReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked.copy(messageRef = null), "target", newReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked.copy(taskResultId = taskId), "target", newReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked, "different-target", newReceipt))
        assertFalse(canonicalQuotedAnswerMatchesReceipt(linked, "target", null))
    }

    @Test fun deletedOrAlteredTargetStaleReadAndDuplicateRefsNeverPublishQuote() {
        val snapshot = localQuoteSnapshot()
        val candidates = listOf(listOf(reply, answer),
            listOf(target.copy(content = "edited same ref"), reply, answer),
            listOf(target.copy(message_id = "different"), reply, answer),
            listOf(target.copy(role = "user"), reply, answer),
            listOf(target, reply, reply, answer), listOf(target, target, reply, answer))
        for (canonical in candidates) assertNull(reconcileCanonicalReplyHistory(snapshot, snapshot,
            canonical, scope, "target", newReceipt))
        val editedDuringRead = snapshot.toMutableList().apply { this[0] = this[0].copy(content = "local edit") }
        assertNull(reconcileCanonicalReplyHistory(snapshot, editedDuringRead, listOf(target, reply, answer),
            scope, "target", newReceipt))
        assertEquals("local edit", editedDuringRead.first().content)
    }

    @Test fun eventRowsCannotMasqueradeAsQuotedAssistantAndLegacyNoRefIsNotPending() {
        val badTask = task.copy(reply_to = quote, reply_user_ref = newReceipt)
        assertThrows(CanonicalHistoryIntegrityException::class.java) {
            projectCanonicalHistory(listOf(target, reply, badTask, answer), scope)
        }
        val rows = projectCanonicalHistory(listOf(target, reply, task, answer), scope)
        // Even a malformed local row cannot enter a focused reply projection.
        val malformed = rows[2].copy(replyTo = quote, replyUserRef = newReceipt)
        assertFalse(relatedReplyRows(rows.mapIndexed { i, row -> if (i == 2) malformed else row }, rows[0]).contains(malformed))
        val missingRef = UiMsg("user", "legacy", replyTo = quote)
        assertFalse(relatedReplyRows(rows + missingRef, rows[0]).contains(missingRef))
        assertTrue(relatedReplyRows(rows, rows[0].copy(content = "stale target")).isEmpty())
    }

    @Test fun duplicateMessageIdCannotCollideWithLocalOrIntentKeysAndDuplicateRefRejected() {
        val remote = listOf(target, target.copy(message_ref = "different-ref"),
            target.copy(message_id = "intent-q", message_ref = "another-ref"))
        val rows = projectCanonicalHistory(remote, scope)
        val keys = rows.map { chatMessageRenderKey(it.localId, it.localSend?.queueIntentId) }
        assertEquals(rows.size, keys.toSet().size)
        assertFalse("intent-q" in keys)
        val pendingKey = chatMessageRenderKey(77L, "q")
        assertEquals("intent-q", pendingKey)
        assertEquals(pendingKey, chatMessageRenderKey(99L, "q"))
        assertThrows(CanonicalHistoryIntegrityException::class.java) {
            projectCanonicalHistory(listOf(target, target.copy(content = "other")), scope)
        }
        assertThrows(CanonicalHistoryIntegrityException::class.java) {
            projectCanonicalHistory(listOf(target, target.copy(message_ref = taskRef), task), scope)
        }
    }

    @Test fun mixedAsyncInterleavingsKeepCanonicalOrderTimestampAndStableOrdinaryKeys() {
        val ordinary = listOf(target, reply, answer)
        val local = projectCanonicalHistory(ordinary, scope)
        val random = Random(20261226)
        repeat(100) {
            val remote = ordinary.toMutableList()
            for (serverEvent in listOf(task, event).shuffled(random)) remote.add(random.nextInt(remote.size + 1), serverEvent)
            val projected = reconcileMessageMetadata(local, local, remote, scope) as MetadataReconciliation.Matched
            assertEquals(remote.map { it.message_ref }, projected.rows.map { it.messageRef })
            assertEquals(remote.map { parseCanonicalMessageTime(it.created_at) }, projected.rows.map { it.createdAtMillis })
            assertEquals(local.map { it.localId }, projected.rows.filterNot { it.isServerEvent }.map { it.localId })
            assertEquals(projected.rows, (reconcileMessageMetadata(projected.rows, projected.rows, remote, scope)
                as MetadataReconciliation.Matched).rows)
            assertSame(MetadataReconciliation.Stale, reconcileMessageMetadata(local, projected.rows, ordinary, scope))
            for (otherScope in listOf(TaskResultScope("other", scope.sessionId), TaskResultScope(scope.owner, "other"))) {
                val rejected = reconcileMessageMetadata(local, local, remote, otherScope) as MetadataReconciliation.Conflict
                assertEquals(local.map { it.content }, rejected.rows.map { it.content })
                assertTrue(rejected.rows.all { it.messageRef == null && it.createdAtMillis == null })
            }
        }
    }

    @Test fun rejectedCanonicalReadCanRetainLastContentButNotStaleActionOrTimestamp() {
        val rows = projectCanonicalHistory(listOf(target, reply, answer), scope)
        val localNotice = UiMsg("assistant", "local notice", transient = true)
        val preserved = invalidateCanonicalMessageMetadata(rows + localNotice)
        assertEquals(rows.map { it.localId }, preserved.dropLast(1).map { it.localId })
        assertEquals(rows.map { it.content }, preserved.dropLast(1).map { it.content })
        assertTrue(preserved.dropLast(1).all { it.messageRef == null && it.replyTo == null &&
            it.replyUserRef == null && it.reaction == null && it.createdAtMillis == null })
        assertSame(localNotice, preserved.last())
    }

    @Test fun syntheticDeferredHistoryReadsDoNotPublishAcrossOwnerOrSessionChange() {
        var state = SessionNavigationSnapshot<UiMsg>(scope.sessionId)
        var currentOwner = scope.owner
        val nav = SessionNavigation(scope.owner, "synthetic-origin", { state }, { state = it })
        val continuations = mutableMapOf<SessionReadTicket, Continuation<SessionReadResult<UiMsg>>>()
        val outcomes = mutableMapOf<SessionReadTicket, SessionReadOutcome>()
        val repository = SessionReadRepository<UiMsg> { ticket -> suspendCoroutine { continuations[ticket] = it } }
        fun launch(id: String): SessionReadTicket {
            val ticket = nav.beginRead(id)
            val call: suspend () -> SessionReadOutcome = { nav.load(ticket, repository) { currentOwner == scope.owner } }
            call.startCoroutine(object : Continuation<SessionReadOutcome> {
                override val context = EmptyCoroutineContext
                override fun resumeWith(result: Result<SessionReadOutcome>) { outcomes[ticket] = result.getOrThrow() }
            })
            return ticket
        }
        val old = launch(scope.sessionId)
        val fresh = launch("other-session")
        val latest = projectCanonicalHistory(listOf(target.copy(message_ref = "other-ref")),
            TaskResultScope(scope.owner, "other-session"))
        continuations.getValue(fresh).resume(SessionReadResult("other-session", latest))
        val saved = state
        continuations.getValue(old).resume(SessionReadResult(scope.sessionId,
            projectCanonicalHistory(listOf(target, task, event), scope)))
        assertEquals(SessionReadOutcome.Stale, outcomes[old])
        assertEquals(saved, state)
        val oldOwner = launch(scope.sessionId)
        currentOwner = "replacement"
        val before = state
        continuations.getValue(oldOwner).resume(SessionReadResult(scope.sessionId,
            projectCanonicalHistory(listOf(target, task, event), scope)))
        assertEquals(SessionReadOutcome.Stale, outcomes[oldOwner])
        assertEquals(before, state)
    }
}
