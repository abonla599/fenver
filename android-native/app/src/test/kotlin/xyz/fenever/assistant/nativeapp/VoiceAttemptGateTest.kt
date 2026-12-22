package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.VoiceAttemptGate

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
}
