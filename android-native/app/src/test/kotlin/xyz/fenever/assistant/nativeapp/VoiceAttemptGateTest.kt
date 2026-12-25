package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.VoiceAttemptGate
import xyz.fenever.assistant.nativeapp.ui.VoiceTextResult

class VoiceAttemptGateTest {
    @Test fun delayedCallbacksAndWatchdogCannotTouchAnotherPress() {
        val gate = VoiceAttemptGate()
        val a = gate.begin()!!
        assertTrue(gate.accepts(a))
        assertTrue(gate.close())
        val b = gate.begin()!!
        assertFalse(gate.accepts(a)); assertFalse(gate.isCurrent(a))
        assertFalse(gate.terminal(a)); assertNull(gate.retry(a))
        assertTrue(gate.accepts(b))
        assertNull(gate.begin())
        assertTrue(gate.close()); assertFalse(gate.close())
    }
    @Test fun earlyTerminalWaitsForReleaseAndRejectsLaterRecognition() {
        val gate = VoiceAttemptGate()
        val a = gate.begin()!!
        assertTrue(gate.terminal(a))
        assertTrue(gate.isCurrent(a))
        assertFalse(gate.accepts(a)); assertFalse(gate.terminal(a))
        assertNull(gate.retry(a))
        assertTrue(gate.close())
    }
    @Test fun retryReplacesRecognizerIdentityExactlyOncePerPress() {
        val gate = VoiceAttemptGate()
        val a = gate.begin()!!
        val retry = gate.retry(a)!!
        assertFalse(gate.isCurrent(a)); assertFalse(gate.accepts(a))
        assertTrue(gate.accepts(retry))
        assertNull(gate.retry(retry))
        assertTrue(gate.close())
        val next = gate.begin()!!
        assertNotNull(gate.retry(next))
    }
    @Test fun releasedFinalOnlyAttemptRetainsExactlyOneTicketForBoundedDrain() {
        val gate = VoiceAttemptGate()
        val a = gate.begin()!!
        assertSame(a, gate.beginFinalWait(10_000L, 1_200L))
        assertTrue(gate.isFinalWait(a))
        assertNull(gate.beginFinalWait(10_100L, 1_200L))
        assertNull(gate.retry(a))
        assertFalse(gate.finalWaitExpired(a, 11_199L))
        assertTrue(gate.finalWaitExpired(a, 11_200L))
        assertTrue(gate.terminal(a))
        assertFalse(gate.accepts(a))
        assertTrue(gate.isFinalWait(a))
        assertFalse(gate.terminal(a))
        assertTrue(gate.close())
        val b = gate.begin()!!
        assertFalse(gate.isFinalWait(a))
        assertFalse(gate.finalWaitExpired(a, Long.MAX_VALUE))
        assertFalse(gate.accepts(a))
        assertFalse(gate.isFinalWait(b))
    }

    @Test fun earlyTerminalOrCancellationCannotCreateDeferredAuthority() {
        val gate = VoiceAttemptGate()
        val a = gate.begin()!!
        assertTrue(gate.terminal(a))
        assertNull(gate.beginFinalWait(0L, 1200L))
        gate.close()
        assertNull(gate.beginFinalWait(0L, 1200L))
        val b = gate.begin()!!
        val c = gate.retry(b)!!
        assertSame(c, gate.beginFinalWait(0L, 1200L))
        assertFalse(gate.isFinalWait(b))
        gate.close()
        assertFalse(gate.accepts(c))
    }

    @Test fun emptyPartialOrFinalCannotEraseKnownWords() {
        assertEquals("已识别", VoiceTextResult.latest("已识别", null))
        assertEquals("已识别", VoiceTextResult.latest("已识别", "  "))
        assertEquals("确切终包", VoiceTextResult.latest("半截", "确切终包"))
        assertEquals("", VoiceTextResult.latest("", null))
    }
}
