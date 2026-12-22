package xyz.fenever.assistant.nativeapp.ui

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
