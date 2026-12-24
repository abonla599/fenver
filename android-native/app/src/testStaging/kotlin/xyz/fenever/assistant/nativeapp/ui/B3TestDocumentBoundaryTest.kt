package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.retrieval.singleFileMetadataWorker
import xyz.fenever.assistant.nativeapp.retrieval.*

class B3TestDocumentBoundaryTest {
    @Test fun callbackSlotIsOneShotAndDisposalDropsLateReceipt() {
        val firstMount = B3SingleReceiptSlot<Any>()
        val first = Any()
        assertTrue(firstMount.arm(first))
        firstMount.close()
        assertNull(firstMount.take())
        assertFalse(firstMount.arm(Any()))
        val secondMount = B3SingleReceiptSlot<Any>()
        val second = Any()
        assertTrue(secondMount.arm(second))
        // Old dispatch still bound to the old mount; a new slot neither sees it
        // nor needs to reuse the registry key.
        assertNull(firstMount.take())
        assertSame(second, secondMount.take())
        assertNull(secondMount.take())
        assertFalse(secondMount.arm(Any()))
    }

    @Test fun routeChangeBeforeWorkerPublicationIrreversiblyRetiresMount() {
        val lease = B3MountLease(true)
        assertTrue(lease.isLive())
        assertFalse(lease.allowsPublication(false))
        assertFalse(lease.isLive())
        assertFalse(lease.allowsPublication(true))
        val newMount = B3MountLease(true)
        assertTrue(newMount.allowsPublication(true))
        newMount.retire()
        assertFalse(newMount.allowsPublication(true))
    }

    @Test fun noQueuedWorkerOrSecondWorkerWhileProviderBlocked() {
        val worker = B3BoundedMetadataWorker()
        val admitted = CountDownLatch(1)
        val release = CountDownLatch(1)
        val completed = CountDownLatch(1)
        assertFalse(worker.isWorker())
        try {
            assertTrue(worker.tryExecute {
                try {
                    assertTrue(worker.isWorker())
                    admitted.countDown()
                    release.await(5, TimeUnit.SECONDS)
                } finally { completed.countDown() }
            })
            assertTrue(admitted.await(5, TimeUnit.SECONDS))
            assertFalse(worker.tryExecute { fail("second action must not be queued") })
            assertFalse(worker.isWorker())
        } finally {
            release.countDown()
        }
        assertTrue(completed.await(5, TimeUnit.SECONDS))
    }

    @Test fun displayContainsOnlyExactFixedFixtureNameAndMetadata() {
        fun candidate(name: String) = RetrievalCandidate("本次已选文件 1", name,
            MetadataType.TEXT, 12L, 17L, emptySet(), MatchBasis.EXACT_STEM,
            CandidateTicket(Any(), 0, SyntheticDocumentKey("selected", "fake")))
        val good = b3FixtureDisplay(RetrievalResult.SingleCandidate(candidate("Fenver-B3-Test.txt")))
        assertEquals("Fenver-B3-Test.txt", good?.name)
        assertEquals(MetadataType.TEXT, good?.type)
        assertEquals(17L, good?.sizeBytes)
        assertEquals(12L, good?.modifiedAtMillis)
        assertNull(b3FixtureDisplay(RetrievalResult.SingleCandidate(candidate("private-fenver-b3-test.txt"))))
        assertNull(b3FixtureDisplay(RetrievalResult.SingleCandidate(candidate("Fenver-B3-Test.txt.exe"))))
        assertNull(b3FixtureDisplay(RetrievalResult.NoMatch))
        assertNull(b3FixtureDisplay(RetrievalResult.Ambiguous(listOf(candidate("Fenver-B3-Test.txt"), candidate("Fenver-B3-Test.pdf")))))
    }

    @Test fun stageAndProductShareCapacityButNotWorkerIdentity() {
        val stage = B3BoundedMetadataWorker()
        val product = singleFileMetadataWorker
        fun awaitAdmission(submit: (() -> Unit) -> Boolean, job: () -> Unit): Boolean {
            val end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
            do {
                if (submit(job)) return true
                Thread.sleep(1)
            } while (System.nanoTime() < end)
            return false
        }
        fun exercise(stageFirst: Boolean) {
            val admitted = CountDownLatch(1)
            val release = CountDownLatch(1)
            val finished = CountDownLatch(1)
            val validThread = java.util.concurrent.atomic.AtomicBoolean(false)
            val first: (() -> Unit) -> Boolean = if (stageFirst) stage::tryExecute else product::tryExecute
            val second: (() -> Unit) -> Boolean = if (stageFirst) product::tryExecute else stage::tryExecute
            try {
                assertTrue(awaitAdmission(first) {
                    validThread.set(stage.isWorker() == stageFirst && product.isWorker() != stageFirst)
                    admitted.countDown()
                    try { release.await(5, TimeUnit.SECONDS) } finally { finished.countDown() }
                })
                assertTrue(admitted.await(5, TimeUnit.SECONDS))
                assertTrue(validThread.get())
                assertFalse(second { fail("shared executor must not queue or overlap") })
                assertFalse(stage.isWorker())
                assertFalse(product.isWorker())
            } finally { release.countDown() }
            assertTrue(finished.await(5, TimeUnit.SECONDS))
        }
        exercise(true)
        exercise(false)
    }
}
