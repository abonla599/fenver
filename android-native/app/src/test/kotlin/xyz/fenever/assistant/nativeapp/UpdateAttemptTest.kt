package xyz.fenever.assistant.nativeapp.update

import java.io.IOException
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class UpdateAttemptTest {
    private val origin = RenewalIdentity("owner","https://one.invalid",1)
    private class FakeConnection { var closes = 0 }
    private fun lease() = UpdateAttempt<FakeConnection>(origin) { it.closes++ }

    @Test fun cancelBeforeConnectionAttachClosesItAndNeverAllowsWire() {
        val op = lease()
        op.cancel()
        val c = FakeConnection()
        assertFalse(op.attach(c,origin))
        assertEquals(1,c.closes)
        assertThrows(IOException::class.java) { op.requireCurrent(origin) }
    }
    @Test fun cancelAfterAttachDisconnectsOnceAndRejectsCompletion() {
        val op = lease()
        val c = FakeConnection()
        assertTrue(op.attach(c,origin))
        op.cancel()
        op.release(c)
        op.cancel()
        assertEquals(1,c.closes)
        assertFalse(op.current(origin))
    }
    @Test fun changedServerOrGenerationCannotAttachOrComplete() {
        for (stale in listOf(origin.copy(server="https://other.invalid"),origin.copy(generation=2),origin.copy(owner="other"))) {
            val op = lease()
            val c = FakeConnection()
            assertFalse(op.attach(c,stale)); assertEquals(1,c.closes)
            assertFalse(op.current(stale))
        }
    }
    @Test fun olderCancellationOrCloseCannotTouchNewAttempt() {
        val old = lease()
        val fresh = lease()
        assertNotEquals(old.id,fresh.id)
        val a = FakeConnection()
        val b = FakeConnection()
        assertTrue(old.attach(a,origin)); assertTrue(fresh.attach(b,origin))
        old.cancel(); old.release(a)
        assertEquals(1,a.closes); assertEquals(0,b.closes)
        assertTrue(fresh.current(origin)); fresh.release(b); assertEquals(1,b.closes)
    }
    @Test fun cooldownBoundToOriginalStampAndFirstCheckAtZeroAllowed() {
        val cooldown=30L*60*1000
        assertTrue(updateMayAsk(null,origin,0,cooldown))
        val last = UpdateAskStamp(origin,0)
        assertFalse(updateMayAsk(last,origin,1,cooldown))
        assertTrue(updateMayAsk(last,origin,cooldown,cooldown))
        assertTrue(updateMayAsk(last,origin.copy(server="https://other.invalid"),1,cooldown))
        assertTrue(updateMayAsk(last,origin.copy(generation=2),1,cooldown))
    }
}
