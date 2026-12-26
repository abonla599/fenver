package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class OutgoingMessagePresentationTest {
    data class Item(val id: String, val content: String)
    private val first = Item("1", "same")
    private val second = Item("2", "same")
    private val third = Item("3", "third")

    @Test fun sameContentIndependentIntentsKeepOrderAndNoDoubleClaimBubble() {
        val queue = projectPendingChatRows(listOf(first, second, third), null, emptySet(),
            paused = false, retryAllowed = true, Item::id)
        assertEquals(listOf("1","2","3"), queue.map { it.item.id })
        assertTrue(queue.all { it.canEditOrDelete && !it.canRetry })
        val claimed = projectPendingChatRows(listOf(second, third), first, emptySet(),
            paused = false, retryAllowed = false, Item::id)
        assertEquals(listOf(first, second, third), claimed.map { it.item })
        assertEquals(PendingChatPhase.CLAIMED, claimed.first().phase)
        assertFalse(claimed.first().canEditOrDelete)
        val accepted = projectPendingChatRows(listOf(second, third), first, setOf("1"),
            paused = false, retryAllowed = false, Item::id)
        assertEquals(listOf(second, third), accepted.map { it.item })
        assertEquals(listOf(second, third), projectPendingChatRows(listOf(second, third), null, setOf("1"),
            paused = false, retryAllowed = false, Item::id).map { it.item })
    }

    @Test fun onlyExactPausedHeadCanRetryAndUnknownHistoryDisablesRetry() {
        val queue = projectPendingChatRows(listOf(first, second), null, emptySet(),
            paused = true, retryAllowed = true, Item::id)
        assertEquals(PendingChatPhase.RETRY_REQUIRED, queue.first().phase)
        assertTrue(queue.first().canRetry)
        assertFalse(queue.last().canRetry)
        assertTrue(queue.all { it.canEditOrDelete })
        assertFalse(projectPendingChatRows(listOf(first, second), null, emptySet(),
            paused = true, retryAllowed = false, Item::id).any { it.canRetry })
    }

    @Test fun onlyRealStartReferenceAndCanonicalReadCanAcknowledge() {
        val sent = LocalSendPresentation("1", canonicalRefRequired = true)
        assertEquals(sent, sent.observeStart("not-a-receipt"))
        assertEquals(sent, sent.observeStart(null))
        val ref = "00000000-0000-4000-8000-000000000001"
        val ack = sent.observeStart(ref)
        assertEquals(LocalSendPhase.SERVER_ACCEPTED, ack.phase)
        assertEquals(ref, ack.expectedCanonicalRef())
        assertEquals(ack, ack.observeStart("00000000-0000-4000-8000-000000000002"))
        assertEquals(ack, ack.unresolved()) // server saved user even if later reply fails
        assertEquals(LocalSendPhase.UNCONFIRMED, sent.unresolved().phase)
        assertEquals("1", ack.reconciled().queueIntentId)
        assertEquals(LocalSendPhase.CANONICAL, ack.reconciled().phase)
        assertNull(sent.copy(canonicalRefRequired = false).observeStart(ref).expectedCanonicalRef())
    }

    @Test fun projectionDoesNotMutateQueueOrPermitClaimEdit() {
        val input = listOf(first, second, first)
        val rows = projectPendingChatRows(input, first, emptySet(),
            paused = true, retryAllowed = false, Item::id)
        assertEquals(listOf(first, second), rows.map { it.item })
        assertEquals(listOf(first, second, first), input)
        assertFalse(rows.first().canEditOrDelete)
        assertFalse(rows.any { it.canRetry })
    }
}
