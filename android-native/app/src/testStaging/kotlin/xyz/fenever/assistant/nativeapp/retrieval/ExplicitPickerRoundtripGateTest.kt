package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

class ExplicitPickerRoundtripGateTest {
    private class Harness(resumed: Boolean = true) {
        var identity = true
        var clock = 100L
        var retires = 0
        val gate = ExplicitPickerRoundtripGate({ identity }, { retires++ }, resumed) { clock }

        fun launch(): PickerRoundtripTicket {
            val ticket = checkNotNull(gate.begin(true))
            assertTrue(gate.markLaunched(ticket))
            return ticket
        }

        fun returnReceipt(resultBeforeResume: Boolean = true): PickerRoundtripTicket {
            val t = launch()
            gate.paused()
            gate.stopped()
            assertTrue(gate.scope())
            assertFalse(gate.workerScope())
            if (resultBeforeResume) {
                assertTrue(gate.acceptReceipt(t, true))
                assertFalse(gate.canApproveMetadata(t))
                gate.resumed()
            } else {
                gate.resumed()
                assertFalse(gate.canApproveMetadata(t))
                assertTrue(gate.acceptReceipt(t, true))
            }
            assertTrue(gate.canApproveMetadata(t))
            return t
        }

        fun ready(): PickerRoundtripTicket {
            val t = returnReceipt()
            assertTrue(gate.approveMetadata(t, true))
            assertTrue(gate.metadataReady(t, true))
            return t
        }
    }

    @Test fun initiallyInactiveRequiresRealResumeAndExplicitGesture() {
        val h = Harness(false)
        assertNull(h.gate.begin(true))
        assertFalse(h.gate.scope())
        assertFalse(h.gate.workerScope())
        h.gate.resumed()
        assertTrue(h.gate.scope())
        assertNull(h.gate.begin(false))
        assertNotNull(h.gate.begin(true))
        assertNull(h.gate.begin(true))
        assertFalse(h.gate.workerScope())
    }

    @Test fun resultBeforeResumeNeedsIndependentExplicitMetadataApproval() {
        val h = Harness()
        val t = h.returnReceipt(true)
        assertFalse(h.gate.workerScope())
        assertFalse(h.gate.canPublish(t))
        assertTrue(h.gate.approveMetadata(t, true))
        assertTrue(h.gate.workerScope())
        assertFalse(h.gate.canPublish(t))
        assertTrue(h.gate.metadataReady(t, true))
        assertTrue(h.gate.workerScope())
        assertTrue(h.gate.canPublish(t))
        assertEquals(0, h.retires)
    }

    @Test fun resultAfterResumeAndOptionalStopAccepted() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused()
        h.gate.resumed()
        assertFalse(h.gate.workerScope())
        assertTrue(h.gate.acceptReceipt(t, true))
        assertTrue(h.gate.canApproveMetadata(t))
        assertTrue(h.gate.approveMetadata(t, true))
        assertTrue(h.gate.metadataReady(t, true))
    }

    @Test fun ordinaryBackgroundBeforeLaunchRetiresIdleAndBegun() {
        for (started in listOf(false, true)) {
            val h = Harness()
            if (started) assertNotNull(h.gate.begin(true))
            h.gate.paused()
            h.gate.stopped()
            h.gate.resumed()
            assertFalse(h.gate.scope())
            assertNull(h.gate.begin(true))
            assertEquals(1, h.retires)
        }
    }

    @Test fun secondUnearnedBackgroundDuringPickerRetires() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused(); h.gate.stopped(); h.gate.resumed()
        h.gate.paused()
        assertFalse(h.gate.acceptReceipt(t, true))
        assertFalse(h.gate.workerScope())
        assertEquals(1, h.retires)
    }

    @Test fun duplicateStopAndResumeFailClosed() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused(); h.gate.stopped(); h.gate.stopped()
        assertFalse(h.gate.acceptReceipt(t, true))
        assertEquals(1, h.retires)
        val another = Harness()
        val r = another.launch()
        another.gate.paused(); another.gate.resumed(); another.gate.resumed()
        assertFalse(another.gate.acceptReceipt(r, true))
        assertEquals(1, another.retires)
    }

    @Test fun callbackBeforeObservedPauseOrBeforeLaunchRejected() {
        for (marked in listOf(false, true)) {
            val h = Harness()
            val t = checkNotNull(h.gate.begin(true))
            if (marked) assertTrue(h.gate.markLaunched(t))
            assertFalse(h.gate.acceptReceipt(t, true))
            assertFalse(h.gate.scope())
            assertEquals(1, h.retires)
        }
    }

    @Test fun foreignAndDuplicateReceiptsCannotBecomeNewAuthority() {
        val h = Harness()
        val t = h.launch()
        val foreign = PickerRoundtripTicket()
        assertFalse(h.gate.markLaunched(foreign))
        h.gate.paused()
        assertFalse(h.gate.acceptReceipt(foreign, true))
        assertTrue(h.gate.scope()) // foreign callback cannot cancel legitimate mount
        assertTrue(h.gate.acceptReceipt(t, true))
        assertFalse(h.gate.acceptReceipt(t, true))
        h.gate.resumed()
        assertFalse(h.gate.approveMetadata(t, true))
        assertEquals(1, h.retires)
    }

    @Test fun cancellationInvalidEnvelopeAndLaunchFailureRetireOnce() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused()
        assertFalse(h.gate.acceptReceipt(t, false))
        h.gate.close(); h.gate.resumed()
        assertFalse(h.gate.canApproveMetadata(t))
        assertEquals(1, h.retires)
        val launchFailure = Harness()
        val l = launchFailure.launch()
        launchFailure.gate.close()
        assertFalse(launchFailure.gate.acceptReceipt(l, true))
        assertEquals(1, launchFailure.retires)
    }

    @Test fun metadataBeforeResumeOrWithoutExplicitApprovalCannotStart() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused()
        assertTrue(h.gate.acceptReceipt(t, true))
        assertFalse(h.gate.approveMetadata(t, true))
        h.gate.resumed()
        assertFalse(h.gate.workerScope())
        assertEquals(1, h.retires)
        val refusal = Harness()
        val r = refusal.returnReceipt()
        assertFalse(refusal.gate.approveMetadata(r, false))
        assertFalse(refusal.gate.workerScope())
        assertEquals(1, refusal.retires)
    }

    @Test fun failedMetadataCompletionAndDuplicateApprovalRetire() {
        val h = Harness()
        val t = h.returnReceipt()
        assertTrue(h.gate.approveMetadata(t, true))
        assertFalse(h.gate.metadataReady(t, false))
        assertFalse(h.gate.canPublish(t))
        assertFalse(h.gate.workerScope())
        assertEquals(1, h.retires)
        val d = Harness()
        val r = d.returnReceipt()
        assertTrue(d.gate.approveMetadata(r, true))
        assertFalse(d.gate.approveMetadata(r, true))
        assertFalse(d.gate.metadataReady(r, true))
        assertEquals(1, d.retires)
    }

    @Test fun backgroundAfterReturnRetiresBeforeOrAfterWorkerPublication() {
        for (reading in listOf(false, true)) {
            val h = Harness()
            val t = h.returnReceipt()
            if (reading) assertTrue(h.gate.approveMetadata(t, true))
            h.gate.paused(); h.gate.resumed()
            assertFalse(h.gate.workerScope())
            assertFalse(h.gate.canApproveMetadata(t))
            assertFalse(h.gate.metadataReady(t, true))
            assertEquals(1, h.retires)
        }
        val ready = Harness()
        val q = ready.ready()
        ready.gate.paused()
        assertFalse(ready.gate.canPublish(q))
        assertEquals(1, ready.retires)
    }

    @Test fun scopeMismatchIrreversibleEvenIfIdentityReturns() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused()
        h.identity = false
        assertFalse(h.gate.scope())
        assertEquals(0, h.retires) // cannot retire under underlying handoff lock
        h.identity = true
        assertFalse(h.gate.scope())
        assertFalse(h.gate.acceptReceipt(t, true))
        assertEquals(1, h.retires)
        val q = Harness()
        val r = q.ready()
        q.identity = false
        assertFalse(q.gate.workerScope())
        q.identity = true
        assertFalse(q.gate.canPublish(r))
        q.gate.close()
        assertEquals(1, q.retires)
    }

    @Test fun boundedRoundtripTimeoutAndBackwardsClockReject() {
        val h = Harness()
        val t = h.launch()
        h.gate.paused()
        h.clock += ExplicitPickerRoundtripGate.ROUNDTRIP_MILLIS
        assertFalse(h.gate.scope())
        assertFalse(h.gate.acceptReceipt(t, true))
        assertEquals(1, h.retires)
        val r = Harness()
        val q = r.returnReceipt()
        r.clock = 99L
        assertFalse(r.gate.canApproveMetadata(q))
        assertFalse(r.gate.approveMetadata(q, true))
        assertEquals(1, r.retires)
    }

    @Test fun retireCallbackNotUnderGateMonitorAndDeliveredExactlyOnce() {
        val executor = Executors.newSingleThreadExecutor()
        lateinit var gate: ExplicitPickerRoundtripGate
        var called = 0
        gate = ExplicitPickerRoundtripGate({ true }, {
            // A different thread must be able to enter scope while close invokes retire.
            assertFalse(executor.submit<Boolean> { gate.scope() }.get(2, TimeUnit.SECONDS))
            called++
        }, true)
        try {
            val t = checkNotNull(gate.begin(true))
            gate.close(); gate.close()
            assertFalse(gate.acceptReceipt(t, true))
            assertEquals(1, called)
        } finally {
            executor.shutdownNow()
        }
    }
}
