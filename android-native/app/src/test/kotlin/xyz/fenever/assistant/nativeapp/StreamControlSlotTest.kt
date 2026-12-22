package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class StreamControlSlotTest {
    private class FakeScope(val label: String)
    private class FakeJob

    @Test fun delayedOldStopCannotDetachNewJobEvenSameSessionAndEpoch() {
        val slot = StreamControlSlot<FakeScope, FakeJob>()
        val a = slot.begin(FakeScope("scope-a"), FakeJob(), "same", 1)
        assertTrue(slot.observeRun(a, "run-a"))
        assertTrue(slot.observeRun(a, "run-a"))
        assertFalse(slot.observeRun(a, "run-b"))
        assertEquals("run-a", a.runId)
        assertTrue(a.claimStop())
        assertFalse(a.claimStop())
        slot.release(a)
        val b = slot.begin(FakeScope("scope-b"), FakeJob(), "same", 1)
        assertFalse(slot.current(a))
        slot.release(a)
        assertTrue(slot.current(b))
        assertNotSame(a.job, b.job)
        assertNotSame(a.scope, b.scope)
        assertFalse(b.stopClaimed)
    }

    @Test fun staleRenderedApprovalCannotClaimReplacementOrReplayedTicket() {
        val slot = StreamControlSlot<FakeScope, FakeJob>()
        val a = slot.begin(FakeScope("scope-a"), FakeJob(), "session", 1)
        assertTrue(a.observeApproval("ticket-a"))
        assertTrue(a.claimApproval("ticket-a"))
        assertFalse(a.claimApproval("ticket-a"))
        assertFalse(a.observeApproval("ticket-a"))
        assertTrue(a.observeApproval("ticket-b"))
        assertFalse(a.isApproval("ticket-a"))
        assertFalse(a.claimApproval("ticket-a"))
        assertFalse(a.observeApproval("ticket-a"))
        assertTrue(a.claimApproval("ticket-b"))
    }

    @Test fun stopPreventsNewApprovalClaimAndDoesNotAuthorizeOtherRun() {
        val slot = StreamControlSlot<FakeScope, FakeJob>()
        val a = slot.begin(FakeScope("scope-a"), FakeJob(), "session-a", 1)
        assertTrue(a.observeApproval("ticket-a"))
        assertTrue(a.claimStop())
        assertFalse(a.claimApproval("ticket-a"))
        assertFalse(a.observeApproval("ticket-b"))
        slot.release(a)
        val b = slot.begin(FakeScope("scope-b"), FakeJob(), "session-b", 2)
        assertFalse(slot.current(a))
        assertFalse(b.claimApproval("ticket-a"))
        assertTrue(b.observeApproval("ticket-b"))
        assertTrue(b.claimApproval("ticket-b"))
    }

    @Test fun ioPublishesRunBeforeMainStopAndLateCallbackCannotRebind() {
        val slot = StreamControlSlot<FakeScope, FakeJob>()
        val first = slot.begin(FakeScope("a"), FakeJob(), "session", 1)
        val published = java.util.concurrent.CountDownLatch(1)
        val releaseOldCallback = java.util.concurrent.CountDownLatch(1)
        val executor = java.util.concurrent.Executors.newSingleThreadExecutor()
        try {
            val callback = executor.submit<Boolean> {
                check(slot.observeRun(first, "run-a"))
                published.countDown()
                check(releaseOldCallback.await(5, java.util.concurrent.TimeUnit.SECONDS))
                slot.observeRun(first, "run-a")
            }
            assertTrue(published.await(5, java.util.concurrent.TimeUnit.SECONDS))
            assertEquals("run-a", first.runId)
            assertTrue(first.claimStop())
            slot.release(first)
            val second = slot.begin(FakeScope("b"), FakeJob(), "session", 1)
            assertNull(second.runId)
            releaseOldCallback.countDown()
            assertFalse(callback.get(5, java.util.concurrent.TimeUnit.SECONDS))
            assertTrue(slot.current(second))
            assertNull(second.runId)
            assertTrue(slot.observeRun(second, "run-b"))
            assertEquals("run-b", second.runId)
        } finally {
            releaseOldCallback.countDown()
            executor.shutdownNow()
        }
    }

    @Test fun concurrentConflictingRunIdsAdmitExactlyOne() {
        val slot = StreamControlSlot<FakeScope, FakeJob>()
        val owner = slot.begin(FakeScope("a"), FakeJob(), "session", 1)
        val barrier = java.util.concurrent.CyclicBarrier(2)
        val pool = java.util.concurrent.Executors.newFixedThreadPool(2)
        try {
            val left = pool.submit<Boolean> {
                barrier.await(5, java.util.concurrent.TimeUnit.SECONDS)
                slot.observeRun(owner, "left")
            }
            val right = pool.submit<Boolean> {
                barrier.await(5, java.util.concurrent.TimeUnit.SECONDS)
                slot.observeRun(owner, "right")
            }
            val l = left.get(5, java.util.concurrent.TimeUnit.SECONDS)
            val r = right.get(5, java.util.concurrent.TimeUnit.SECONDS)
            assertTrue(l.xor(r))
            assertEquals(if (l) "left" else "right", owner.runId)
        } finally {
            pool.shutdownNow()
        }
    }
}
