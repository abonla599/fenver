package xyz.fenever.assistant.nativeapp.retrieval

import java.util.concurrent.CancellationException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import org.junit.Assert.*
import org.junit.Test

class DormantRetrievalHandoffTest {
    private val a = "content://synthetic.documents/document/a"
    private val b = "content://synthetic.documents/document/b"
    private val authority = RetrievalSessionAuthority("owner", "server", "route", "session", 1, Any())

    private class Fake : ExactDocumentMetadataResolver {
        val checked = mutableListOf<String>()
        val queried = mutableListOf<String>()
        val denied = mutableSetOf<String>()
        var query: () -> Unit = {}
        var grant: () -> Unit = {}
        override fun hasExactReadGrant(uri: String): Boolean {
            checked += uri
            grant()
            return uri !in denied
        }
        override fun queryMetadata(uri: String): SelectedDocumentMetadata? {
            queried += uri
            query()
            return SelectedDocumentMetadata("fixture.txt", "text/plain", 12L, null)
        }
    }

    private fun result(kind: DocumentSelectionSource = DocumentSelectionSource.OPEN_DOCUMENT,
                       vararg uris: String): ExactDocumentBatchResult =
        ExactDocumentBatchResult.validate(kind, uris.map { ExactPickerResult(it, true, false, true) })!!

    @Test fun explicitOneShotEndToEndNoPortOrCoreTicketAndNoOpen() {
        val fake = Fake()
        val handoff = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        assertNull(handoff.begin(RetrievalSelectionKind.PICK, false))
        val ticket = handoff.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff.accept(ticket, result(uris = arrayOf(a,b))))
        assertTrue(fake.checked.isEmpty())
        assertTrue(fake.queried.isEmpty())
        assertEquals(SelectionResult.Ready(2), handoff.complete(ticket, true))
        assertEquals(listOf(a,b), fake.queried)
        val found = handoff.search(RetrievalQuery(filenameFragment = "fixture.txt")) as RetrievalResult.Ambiguous
        assertEquals(setOf("本次已选文件 1", "本次已选文件 2"), found.candidates.map { it.sourceLabel }.toSet())
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, handoff.open())
        assertEquals(SelectionResult.NoAuthorizedScope, handoff.complete(ticket, true))
        assertEquals(RetrievalResult.NoAuthorizedScope, handoff.search(RetrievalQuery(filenameFragment = "fixture")))
        assertNull(handoff.begin(RetrievalSelectionKind.PICK, true))
        assertEquals(listOf(a,b), fake.queried)
    }

    @Test fun noWorkerOrNoExplicitCompletionRetiresWithoutAnyMetadata() {
        val fake = Fake()
        val blocked = DormantRetrievalHandoff(authority, { authority }, fake)
        val t = blocked.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(blocked.accept(t, result(uris = arrayOf(a))))
        assertEquals(SelectionResult.NoAuthorizedScope, blocked.complete(t, true))
        assertNull(blocked.begin(RetrievalSelectionKind.PICK, true))
        val notExplicit = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val t2 = notExplicit.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(notExplicit.accept(t2, result(uris = arrayOf(a))))
        assertEquals(SelectionResult.NoAuthorizedScope, notExplicit.complete(t2, false))
        assertTrue(fake.checked.isEmpty())
        assertTrue(fake.queried.isEmpty())
    }

    @Test fun kindMismatchCancellationAndForeignLateCallbackDoNotCrossMount() {
        val fake = Fake()
        val first = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val old = first.begin(RetrievalSelectionKind.SHARE, true)!!
        assertFalse(first.accept(old, result(uris = arrayOf(a))))
        assertFalse(first.accept(old, result(DocumentSelectionSource.EXPLICIT_SHARE, a)))
        assertNull(first.begin(RetrievalSelectionKind.SHARE, true))
        val live = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val fresh = live.begin(RetrievalSelectionKind.SHARE, true)!!
        assertFalse(live.accept(old, result(DocumentSelectionSource.EXPLICIT_SHARE, a)))
        assertTrue(live.accept(fresh, result(DocumentSelectionSource.EXPLICIT_SHARE, a)))
        live.cancel()
        assertEquals(SelectionResult.NoAuthorizedScope, live.complete(fresh, true))
        assertTrue(fake.queried.isEmpty())
    }

    @Test fun malformedOrDuplicateAdmittedCallbackRetiresInstance() {
        val fake = Fake()
        val empty = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val emptyTicket = empty.begin(RetrievalSelectionKind.PICK, true)!!
        assertFalse(empty.accept(emptyTicket, null))
        assertNull(empty.begin(RetrievalSelectionKind.PICK, true))
        val duplicate = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val same = duplicate.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(duplicate.accept(same, result(uris = arrayOf(a))))
        assertFalse(duplicate.accept(same, result(uris = arrayOf(a))))
        assertEquals(SelectionResult.NoAuthorizedScope, duplicate.complete(same, true))
        assertTrue(fake.checked.isEmpty())
        assertTrue(fake.queried.isEmpty())
    }

    @Test fun scopeMismatchOrGrantFailureRetiresBothSidesAndCannotRevive() {
        val fake = Fake()
        var current = authority
        val handoff = DormantRetrievalHandoff(authority, { current }, fake) { true }
        val ticket = handoff.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff.accept(ticket, result(uris = arrayOf(a,b))))
        current = authority.copy(host = Any())
        assertEquals(SelectionResult.NoAuthorizedScope, handoff.complete(ticket, true))
        current = authority
        assertNull(handoff.begin(RetrievalSelectionKind.PICK, true))
        assertTrue(fake.queried.isEmpty())
        val handoff2 = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val t2 = handoff2.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff2.accept(t2, result(uris = arrayOf(a,b))))
        fake.denied += b
        assertEquals(SelectionResult.Rejected, handoff2.complete(t2, true))
        fake.denied.clear()
        assertEquals(SelectionResult.NoAuthorizedScope, handoff2.complete(t2, true))
        assertNull(handoff2.begin(RetrievalSelectionKind.PICK, true))
        assertTrue(fake.queried.isEmpty())
    }

    @Test fun cancelCanRetireWhileWorkerIsInFakeQueryAndDiscardsLateResult() {
        val fake = Fake()
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        fake.query = { entered.countDown(); check(release.await(5, TimeUnit.SECONDS)) }
        val handoff = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val ticket = handoff.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff.accept(ticket, result(uris = arrayOf(a,b))))
        val outcome = AtomicReference<SelectionResult>()
        val completed = CountDownLatch(1)
        val worker = Thread {
            try { outcome.set(handoff.complete(ticket, true)) }
            finally { completed.countDown() }
        }
        worker.start()
        try {
            assertTrue(entered.await(5, TimeUnit.SECONDS))
            // Close without waiting for fake query to return. If the wrapper held
            // its monitor across worker IO, this would not finish before release.
            val cancelled = CountDownLatch(1)
            val canceller = Thread { handoff.cancel(); cancelled.countDown() }
            canceller.start()
            assertTrue(cancelled.await(2, TimeUnit.SECONDS))
            canceller.join()
        } finally { release.countDown() }
        assertTrue(completed.await(5, TimeUnit.SECONDS))
        worker.join()
        assertFalse(outcome.get() is SelectionResult.Ready)
        assertEquals(listOf(a), fake.queried)
        assertEquals(RetrievalResult.NoAuthorizedScope, handoff.search(RetrievalQuery(filenameFragment = "fixture")))
        assertNull(handoff.begin(RetrievalSelectionKind.PICK, true))
    }

    @Test fun lifecycleCloseDoesNotWaitForCoreMonitorDuringGrantCheck() {
        val fake = Fake()
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        // Single item: four checks in batch load (preflight, before/after query,
        // final all). Fifth check is core.completeSelection's synchronized port
        // grant check. Block there, not in the earlier bare port worker.
        fake.grant = {
            if (fake.checked.size == 5) {
                entered.countDown()
                check(release.await(5, TimeUnit.SECONDS))
            }
        }
        val handoff = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val ticket = handoff.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff.accept(ticket, result(uris = arrayOf(a))))
        val outcome = AtomicReference<SelectionResult>()
        val completed = CountDownLatch(1)
        val worker = Thread {
            try { outcome.set(handoff.complete(ticket, true)) }
            finally { completed.countDown() }
        }
        worker.start()
        try {
            assertTrue(entered.await(5, TimeUnit.SECONDS))
            assertEquals(listOf(a), fake.queried)
            val cancelled = CountDownLatch(1)
            val canceller = Thread { handoff.cancel(); cancelled.countDown() }
            canceller.start()
            assertTrue(cancelled.await(2, TimeUnit.SECONDS))
            canceller.join()
            assertNull(handoff.begin(RetrievalSelectionKind.PICK, true))
            assertEquals(RetrievalResult.NoAuthorizedScope, handoff.search(RetrievalQuery(filenameFragment = "fixture")))
        } finally { release.countDown() }
        assertTrue(completed.await(5, TimeUnit.SECONDS))
        worker.join()
        assertFalse(outcome.get() is SelectionResult.Ready)
        assertEquals(5, fake.checked.size)
        assertEquals(SelectionResult.NoAuthorizedScope, handoff.complete(ticket, true))
    }

    @Test fun lifecycleCloseDoesNotWaitDuringCoreSearchGrantCheck() {
        val fake = Fake()
        val handoff = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val ticket = handoff.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff.accept(ticket, result(uris = arrayOf(a))))
        assertEquals(SelectionResult.Ready(1), handoff.complete(ticket, true))
        val initialChecks = fake.checked.size
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        fake.grant = {
            // Wrapper preflight first; second is synchronized core.search.
            if (fake.checked.size == initialChecks + 2) {
                entered.countDown()
                check(release.await(5, TimeUnit.SECONDS))
            }
        }
        val outcome = AtomicReference<RetrievalResult>()
        val completed = CountDownLatch(1)
        val worker = Thread {
            try { outcome.set(handoff.search(RetrievalQuery(filenameFragment = "fixture"))) }
            finally { completed.countDown() }
        }
        worker.start()
        try {
            assertTrue(entered.await(5, TimeUnit.SECONDS))
            // A concurrent search is refused without overlapping worker publication.
            assertEquals(RetrievalResult.NoAuthorizedScope, handoff.search(RetrievalQuery(filenameFragment = "fixture")))
            val cancelled = CountDownLatch(1)
            val canceller = Thread { handoff.close(); cancelled.countDown() }
            canceller.start()
            assertTrue(cancelled.await(2, TimeUnit.SECONDS))
            canceller.join()
        } finally { release.countDown() }
        assertTrue(completed.await(5, TimeUnit.SECONDS))
        worker.join()
        assertEquals(RetrievalResult.NoAuthorizedScope, outcome.get())
        assertEquals(initialChecks + 2, fake.checked.size)
        assertEquals(RetrievalResult.NoAuthorizedScope, handoff.search(RetrievalQuery(filenameFragment = "fixture")))
    }

    @Test fun thrownCancellationAndPostReadyRevocationNeverRevive() {
        val fake = Fake()
        fake.query = { throw CancellationException("synthetic") }
        val handoff = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val ticket = handoff.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(handoff.accept(ticket, result(uris = arrayOf(a))))
        try { handoff.complete(ticket, true); fail("cancel must propagate") }
        catch (_: CancellationException) {}
        assertNull(handoff.begin(RetrievalSelectionKind.PICK, true))
        fake.query = {}
        val ready = DormantRetrievalHandoff(authority, { authority }, fake) { true }
        val t2 = ready.begin(RetrievalSelectionKind.PICK, true)!!
        assertTrue(ready.accept(t2, result(uris = arrayOf(a,b))))
        assertEquals(SelectionResult.Ready(2), ready.complete(t2, true))
        fake.denied += b
        assertEquals(RetrievalResult.NoAuthorizedScope, ready.search(RetrievalQuery(filenameFragment = "fixture")))
        fake.denied.clear()
        assertEquals(RetrievalResult.NoAuthorizedScope, ready.search(RetrievalQuery(filenameFragment = "fixture")))
        assertNull(ready.begin(RetrievalSelectionKind.PICK, true))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, ready.open())
    }
}
