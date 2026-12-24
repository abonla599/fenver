package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class SingleFileMetadataHandoffTest {
    private val raw = "content://vendor.documents/document/primary%3ADownload%2F123"
    private fun receipt(uri: String = raw, read: Boolean = true, write: Boolean = false,
                        persist: Boolean = true, prefix: Boolean = false, clip: List<String>? = null) =
        SingleFileReceipt.parse(uri, clip, read, write, persist, prefix)

    private class Fake : SingleFileMetadataResolver {
        var granted = true
        var name = "项目冬.pdf"
        var size: Long? = 35
        var mime: String? = "application/pdf"
        var grantCalls = 0
        var queryCalls = 0
        var mimeCalls = 0
        var locator: String? = null
        var afterQuery: () -> Unit = {}
        var afterMime: () -> Unit = {}
        override fun hasExactReadGrant(uri: String): Boolean {
            grantCalls++; return granted
        }
        override fun queryOpenableMetadata(uri: String): SingleFileOpenableMetadata {
            queryCalls++; locator = uri; afterQuery(); return SingleFileOpenableMetadata(name, size)
        }
        override fun declaredMimeType(uri: String): String? {
            mimeCalls++; afterMime(); return mime
        }
    }
    private class Scope { var live = true; var worker = true }
    private fun handoff(f: Fake, scope: Scope = Scope()) =
        SingleFileMetadataHandoff(f, { scope.live }, { scope.worker })
    private fun selected(h: SingleFileMetadataHandoff): SingleFileTicket = h.begin(true)!!.also {
        assertTrue(h.accept(it, receipt()))
    }

    @Test fun exactUriAndSingleReadReceiptPolicy() {
        assertTrue(SingleFileUri.valid(raw))
        assertNotNull(receipt(clip = listOf(raw)))
        assertNotNull(receipt(persist = false))
        assertNull(receipt(read = false))
        assertNull(receipt(write = true))
        assertNull(receipt(prefix = true))
        assertNull(receipt(clip = listOf(raw, raw)))
        assertNull(receipt(clip = emptyList()))
        assertNull(receipt(clip = listOf("content://vendor.documents/document/other")))
        assertFalse(receipt().toString().contains(raw))
        for (bad in listOf(
            "file:///document/abc", "content://10@vendor.documents/document/abc",
            "content://xyz.fenever.assistant.native/document/abc",
            "content://vendor.documents:80/document/abc", "content://vendor.documents/tree/abc",
            "content://vendor.documents/files/report.txt", "content://media/external/file/123",
            raw + "?q=1", raw + "#x", "content://vendor.documents/document/%2e%2e",
            "content://vendor.documents/document/primary%3Aa%2F..%2Fb",
            "content://vendor.documents/document/a%5Cb", "content://vendor.documents/document/%FF",
            "content://vendor.documents/document/a%252F", "content://vendor.documents/document/a%2Ftree%2Fb",
            "content://vendor.documents/document/a%2F%2Fb", "content://vendor.documents/document/a%00b"
        )) assertNull(bad, receipt(bad))
    }

    @Test fun noProviderCallBeforeSecondApprovalAndMetadataNeverRefetchedBySearch() {
        val f = Fake()
        val h = handoff(f)
        assertNull(h.begin(false))
        val t = selected(h)
        assertEquals(0, f.grantCalls)
        assertEquals(0, f.queryCalls)
        assertTrue(h.complete(t, true))
        assertEquals(raw, f.locator)
        assertEquals(1, f.queryCalls)
        assertEquals(1, f.mimeCalls)
        assertEquals(SingleFileSearchResult.NoMatch, h.search(t, SingleFileQuery("夏"), true))
        assertEquals(SingleFileSearchResult.InvalidQuery, h.search(t, SingleFileQuery(""), true))
        val found = h.search(t, SingleFileQuery(stemSuffix = "冬"), true) as SingleFileSearchResult.Match
        assertEquals("项目冬.pdf", found.metadata.name)
        assertEquals("application/pdf", found.metadata.declaredMime)
        assertEquals(35L, found.metadata.sizeBytes)
        assertFalse(found.toString().contains("项目冬"))
        assertTrue(h.search(t, SingleFileQuery(filenameFragment = "项目"), true) is SingleFileSearchResult.Match)
        assertEquals(1, f.queryCalls)
        assertEquals(1, f.mimeCalls)
    }

    @Test fun localQueriesAreBoundedLiteralUnicodeAndConjunctive() {
        assertTrue(SingleFileMetadataValidator.matches("Ｆｅｅ 冬.PDF", SingleFileQuery("fee", "冬")))
        assertFalse(SingleFileMetadataValidator.matches("Ｆｅｅ 冬.PDF", SingleFileQuery("fee", "春")))
        assertTrue(SingleFileMetadataValidator.matches("中文冬.txt", SingleFileQuery("冬")))
        assertFalse(SingleFileMetadataValidator.matches("中文冬.txt", SingleFileQuery(stemSuffix = "txt")))
        assertTrue(SingleFileMetadataValidator.matches("中文冬", SingleFileQuery(stemSuffix = "冬")))
        assertFalse(SingleFileMetadataValidator.matches("中文冬.txt", SingleFileQuery(".*")))
        for (bad in listOf("", " ", "a".repeat(129), "a/b", "a\\b", "a:b", "a\n",
            "a\u202E", "a\uFF0Fb", "..", "\uD800")) {
            assertFalse(SingleFileMetadataValidator.validQuery(SingleFileQuery(bad)))
        }
    }

    @Test fun unsafeProviderNamesAndMalformedFieldsNeverDisplay() {
        for (name in listOf("", " ", ".", "..", "a/b", "a\\b", "a:b", "a\u202Epdf",
            "a\uFF0Fb", "a\n", "\uD800", "a".repeat(257))) {
            val f = Fake().apply { this.name = name }
            val h = handoff(f)
            val t = selected(h)
            assertFalse(h.complete(t, true))
            assertEquals(0, f.mimeCalls)
            assertEquals(SingleFileSearchResult.NoAuthorizedScope, h.search(t, SingleFileQuery("a"), true))
        }
        for (mime in listOf("vnd.android.document/directory", "text/plain\n", "text", "application/*")) {
            val f = Fake().apply { this.mime = mime }
            val h = handoff(f)
            assertFalse(h.complete(selected(h), true))
        }
        val negative = Fake().apply { size = -1 }
        val h = handoff(negative)
        assertFalse(h.complete(selected(h), true))
    }

    @Test fun missingProviderMetadataFieldsStayUnknown() {
        val f = Fake().apply { mime = null; size = null }
        val h = handoff(f)
        val t = selected(h)
        assertTrue(h.complete(t, true))
        val found = h.search(t, SingleFileQuery("冬"), true) as SingleFileSearchResult.Match
        assertNull(found.metadata.declaredMime)
        assertNull(found.metadata.sizeBytes)
    }

    @Test fun refusalRevocationScopeAndForeignTicketsNeverRevive() {
        val f = Fake().apply { granted = false }
        val a = handoff(f)
        assertFalse(a.complete(selected(a), true))
        assertEquals(0, f.queryCalls)
        val next = Fake().apply { afterQuery = { granted = false } }
        val b = handoff(next)
        val bt = selected(b)
        assertFalse(b.complete(bt, true))
        assertEquals(0, next.mimeCalls)
        next.granted = true
        assertEquals(SingleFileSearchResult.NoAuthorizedScope, b.search(bt, SingleFileQuery("冬"), true))
        val scope = Scope()
        val late = Fake().apply { afterMime = { scope.live = false } }
        val c = handoff(late, scope)
        val ct = selected(c)
        assertFalse(c.complete(ct, true))
        scope.live = true
        assertEquals(SingleFileSearchResult.NoAuthorizedScope, c.search(ct, SingleFileQuery("冬"), true))
        val d = handoff(Fake())
        val dt = d.begin(true)!!
        assertFalse(d.accept(SingleFileTicket(), receipt()))
        assertTrue(d.accept(dt, receipt()))
        assertFalse(d.complete(SingleFileTicket(), true))
        assertFalse(d.complete(dt, false))
    }

    @Test fun grantLostAfterMetadataBeforeSearchClearsAndNoRetry() {
        val f = Fake()
        val h = handoff(f)
        val t = selected(h)
        assertTrue(h.complete(t, true))
        f.granted = false
        assertEquals(SingleFileSearchResult.NoAuthorizedScope, h.search(t, SingleFileQuery("冬"), true))
        f.granted = true
        assertEquals(SingleFileSearchResult.NoAuthorizedScope, h.search(t, SingleFileQuery("冬"), true))
    }

    @Test fun boundedWorkerNoQueueAndWorkerIdentity() {
        val worker = SingleFileMetadataWorker()
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val done = CountDownLatch(1)
        assertFalse(worker.isWorker())
        assertTrue(worker.tryExecute {
            assertTrue(worker.isWorker())
            started.countDown()
            try { release.await(5, TimeUnit.SECONDS) } finally { done.countDown() }
        })
        try {
            assertTrue(started.await(5, TimeUnit.SECONDS))
            assertFalse(worker.tryExecute { fail("queued work must not execute") })
        } finally { release.countDown() }
        assertTrue(done.await(5, TimeUnit.SECONDS))
    }
}
