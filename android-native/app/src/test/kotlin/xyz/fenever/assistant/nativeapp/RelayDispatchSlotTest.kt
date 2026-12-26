package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class RelayDispatchSlotTest {
    @Test fun onlyExactUnacceptedClaimMayBeRestored() {
        val slot = RelayDispatchSlot<String, String>()
        val first = slot.claim("fixture", "old")!!
        assertNull(slot.claim("another", "new"))
        assertTrue(slot.restoreUnaccepted(first))
        assertFalse(slot.restoreUnaccepted(first))
        val second = slot.claim("fixture", "old")!!
        assertFalse(slot.accept(first))
        assertTrue(slot.accept(second))
        assertFalse(slot.restoreUnaccepted(second))
        assertFalse(slot.finish(first))
        assertTrue(slot.finish(second))
        assertFalse(slot.finish(second))
    }
    @Test fun preWireFailureRestoresExactAcceptedHeadOnceAndRetainsOriginalFifo() {
        data class Item(val id: String, val text: String, val attachment: String?)
        val head = Item("first", "same text", "fixture-file")
        val next = Item("second", "same text", null)
        val queue = RelayQueueBuckets(mutableMapOf(), mutableMapOf(), Item::id) { it.text.length }
        val slot = RelayDispatchSlot<Item, String>()
        queue.enqueue("original", head)
        queue.enqueue("original", next)
        queue.resume("original")
        val claim = slot.claim(head, "original")!!
        assertTrue(queue.takeHead("original", head))
        assertTrue(slot.accept(claim))
        assertFalse(slot.restoreUnaccepted(claim))
        assertTrue(slot.restoreAcceptedBeforeNetwork(claim))
        queue.retain(claim.origin, claim.item)
        assertFalse(claim.requestAttempt.enterNetwork())
        assertFalse(slot.restoreAcceptedBeforeNetwork(claim))
        assertEquals(listOf(head, next), queue.items("original"))
        assertTrue(queue.isPaused("original"))
        assertTrue(queue.items("other").isEmpty())
        assertNull(slot.active)
        val retry = slot.claim(head, "original")!!
        assertTrue(slot.accept(retry))
        assertTrue(retry.requestAttempt.enterNetwork())
        assertFalse(slot.restoreAcceptedBeforeNetwork(retry))
        assertTrue(slot.finish(retry))
    }

    @Test fun normalTerminalReservesHeadBeforeNextManualSendCanOvertake() = runBlocking<Unit> {
        data class Item(val id: String)
        val identity = newTurnIdentity("owner", "https://example.invalid")
        val selected = TurnScope(identity, "session", 1)
        val queue = RelayQueueBuckets(mutableMapOf(), mutableMapOf(), Item::id) { 1 }
        val slot = RelayDispatchSlot<Item, TurnScope>()
        val lifecycle = StreamTurnLifecycle(identity)
        val pending = Item("head")
        assertTrue(queue.enqueue("session", pending))
        assertTrue(queue.enqueue("session", Item("second")))
        val old = lifecycle.reserve(selected, true, true)!!
        assertTrue(lifecycle.beginOpening(old, selected))
        assertTrue(lifecycle.markLegacyTransportStarted(old))
        assertTrue(lifecycle.enterLegacyReconciliation(old))
        assertTrue(lifecycle.releaseAfterLegacyReconciliation(old))

        val manual = launch {
            // This coroutine represents the next UI send event. It cannot
            // reserve a new foreground turn ahead of the queued head.
            assertEquals(ComposerSendLane.ENQUEUE, composerSendLane(
                true, true, true, false, false, true, true, false, true, true))
            assertNull(lifecycle.reserve(selected, true, true))
            assertTrue(queue.enqueue("session", Item("new-tap")))
        }

        lateinit var claimed: RelayDispatch<Item, TurnScope>
        lateinit var next: TurnTicket
        val handoff = launchRelayHandoff {
            assertTrue(canRelay(true, true, true, queue.isPaused("session"),
                lifecycle.busy, queue.items("session").isNotEmpty()))
            claimed = slot.claim(pending, selected)!!
            assertTrue(queue.takeHead("session", pending))
            next = lifecycle.reserve(selected, true, true, TurnQueueClaim(pending.id, selected))!!
            assertTrue(lifecycle.beginOpening(next, selected))
            assertTrue(lifecycle.markLegacyTransportStarted(next) { slot.accept(claimed) })
        }
        // No yield or sleep: the production handoff helper must synchronously
        // complete the exact reservation before returning control to the UI.
        assertEquals(next, lifecycle.activeTicket)
        assertSame(pending, claimed.item)
        assertFalse(slot.restoreUnaccepted(claimed))
        assertTrue(handoff.isCompleted)
        manual.join()
        assertEquals(listOf(Item("second"), Item("new-tap")), queue.items("session"))
        assertTrue(lifecycle.enterLegacyReconciliation(next))
        assertTrue(lifecycle.releaseAfterLegacyReconciliation(next))
        assertTrue(slot.finish(claimed))
        assertFalse(slot.finish(claimed))
    }

    @Test fun relayEligibilityNeverOpensOnAbnormalOrForeignOrPausedOrBackgroundTurn() {
        // Exhaust every normal/reconciled, exact-session, foreground,
        // pause, busy and nonempty combination, not just the happy path.
        for (bits in 0 until 64) {
            fun set(bit: Int) = bits and (1 shl bit) != 0
            val normal = set(0)
            val sameSession = set(1)
            val foreground = set(2)
            val paused = set(3)
            val busy = set(4)
            val hasItem = set(5)
            assertEquals(bits == 0b100111, canRelay(normal, sameSession, foreground,
                paused, busy, hasItem))
        }
    }

    @Test fun retiredUiScopeNeverExecutesImmediateHandoff() = runBlocking<Unit> {
        val retired = CoroutineScope(coroutineContext + Job().apply { cancel() })
        var sent = false
        val handoff = retired.launchRelayHandoff { sent = true }
        handoff.join()
        assertTrue(handoff.isCancelled)
        assertFalse(sent)
    }

    @Test fun interruptMustMatchExactFinishedTurnAndPromoteOnce() {
        val identity = newTurnIdentity("fixture", "https://fixture.invalid")
        val scope = TurnScope(identity, "session", 1)
        val turn = TurnTicket(scope, 1)
        val other = TurnTicket(scope, 2)
        val slot = RelayDispatchSlot<String, String>()
        val live = slot.claim("existing", "origin")!!
        assertTrue(slot.accept(live))
        val interrupt = slot.reserveInterrupt("fixture", "old", turn)!!
        assertNull(slot.reserveInterrupt("another", "new", turn))
        assertNull(slot.takeInterrupt(other))
        assertNull(slot.promote(interrupt))
        assertTrue(slot.finish(live))
        assertSame(interrupt, slot.takeInterrupt(turn))
        assertNull(slot.takeInterrupt(turn))
        val promoted = slot.promote(interrupt)!!
        assertEquals("old", promoted.origin)
        assertTrue(slot.restoreUnaccepted(promoted))
        assertNull(slot.promote(interrupt))
    }
}
