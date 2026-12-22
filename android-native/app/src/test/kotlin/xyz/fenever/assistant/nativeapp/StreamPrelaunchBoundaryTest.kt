package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class StreamPrelaunchBoundaryTest {
    private val identity = newTurnIdentity("fixture", "https://fixture.invalid")
    private val scope = TurnScope(identity, "s", 1)
    @Test fun callbackThrowReleasesOnlyProvenUnopenedTicket() {
        val phases = mutableListOf<TurnPhase?>()
        val lifecycle = StreamTurnLifecycle(identity) { phases.add(it) }
        val ticket = lifecycle.reserve(scope, true, true)!!
        assertTrue(lifecycle.beginOpening(ticket, scope))
        val boundary = StreamPrelaunchBoundary()
        try { boundary.invokeAccepted { error("fixture") } } catch (_: IllegalStateException) {}
        var cleaned = 0
        assertTrue(boundary.abortUnstarted({ lifecycle.abortOpeningBeforeTransport(ticket) }) {
            assertTrue(it); cleaned++
        })
        assertFalse(boundary.abortUnstarted({ lifecycle.abortOpeningBeforeTransport(ticket) }) { cleaned++ })
        assertEquals(1, cleaned)
        assertEquals(listOf(TurnPhase.PREPARING, TurnPhase.OPENING_OR_STREAMING, null), phases)
    }
    @Test fun markedTurnCannotBeAbortedAndRemainsOwnedThroughReconciliation() {
        val lifecycle = StreamTurnLifecycle(identity)
        val ticket = lifecycle.reserve(scope, true, true)!!
        assertTrue(lifecycle.beginOpening(ticket, scope))
        val boundary = StreamPrelaunchBoundary()
        boundary.invokeAccepted {}
        assertTrue(boundary.markStarted { lifecycle.markLegacyTransportStarted(ticket) })
        assertFalse(boundary.abortUnstarted({ lifecycle.abortOpeningBeforeTransport(ticket) }) { fail() })
        assertNull(lifecycle.reserve(scope, true, true))
        assertTrue(lifecycle.enterLegacyReconciliation(ticket))
        assertNull(lifecycle.reserve(scope, true, true))
        assertTrue(lifecycle.releaseAfterLegacyReconciliation(ticket))
        val newer = lifecycle.reserve(scope, true, true)!!
        assertFalse(lifecycle.releaseAfterLegacyReconciliation(ticket))
        assertTrue(lifecycle.canPublish(newer, scope))
    }
    @Test fun neverEnteredLaunchMayReleaseWithoutCallbackUndo() {
        val lifecycle = StreamTurnLifecycle(identity)
        val ticket = lifecycle.reserve(scope, true, true)!!
        assertTrue(lifecycle.beginOpening(ticket, scope))
        val boundary = StreamPrelaunchBoundary()
        assertTrue(boundary.abortUnstarted({ lifecycle.abortOpeningBeforeTransport(ticket) }) { assertFalse(it) })
        assertFalse(lifecycle.busy)
    }
}
