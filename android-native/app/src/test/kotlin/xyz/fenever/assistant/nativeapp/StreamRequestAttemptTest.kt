package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

class StreamRequestAttemptTest {
    @Test fun sealingAndWireEntryAreMutuallyExclusiveAcrossThreads() {
        repeat(150) {
            val attempt = StreamRequestAttempt()
            val go = CountDownLatch(1)
            val wire = AtomicBoolean(false)
            val seal = AtomicBoolean(false)
            val a = thread { go.await(); wire.set(attempt.enterNetwork()) }
            val b = thread { go.await(); seal.set(attempt.sealUnsent()) }
            go.countDown(); a.join(); b.join()
            assertTrue(wire.get() xor seal.get())
            assertFalse(attempt.sealUnsent())
            assertEquals(wire.get(), attempt.enterNetwork())
        }
    }
}
