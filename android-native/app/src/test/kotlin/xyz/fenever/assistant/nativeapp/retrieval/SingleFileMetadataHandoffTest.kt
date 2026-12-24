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
            "content://vendor.documents/files/report", "content://media/external/file/123",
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

    private val literal = "content://vendor.files/external_files/Download/Report-2026.pdf"

    @Test fun literalFilenameAlternativeOnlyAdmitsStrictAsciiFilenameAndExactFlags() {
        assertNotNull(receipt(literal))
        assertTrue(SingleFileUri.matchesDeclaredName(literal, "Report-2026.pdf"))
        assertFalse(SingleFileUri.matchesDeclaredName(literal, "report-2026.pdf"))
        assertFalse(SingleFileUri.matchesDeclaredName(literal, "Other.pdf"))
        assertNotNull(receipt("content://vendor.files/123.txt"))
        assertNotNull(receipt("content://vendor.files/a/b/c/d/e/f/g/File.txt"))
        assertNotNull(receipt("content://vendor.files/document/primary%3ADownload%2F%E5%86%AC.txt"))
        assertTrue(SingleFileUri.matchesDeclaredName(raw, "中文文件.pdf"))
        for (bits in 0..15) {
            val read = bits and 1 != 0
            val write = bits and 2 != 0
            val persist = bits and 4 != 0
            val prefix = bits and 8 != 0
            for (clip in listOf(null, listOf(literal), listOf(raw), emptyList(), listOf(literal, literal))) {
                assertEquals(read && !write && !prefix && (clip == null || clip == listOf(literal)),
                    receipt(literal, read, write, persist, prefix, clip) != null)
            }
        }
    }

    @Test fun literalAlternativeRejectsAmbiguousCollectionAndEncodedPathFormsBeforeMetadata() {
        val badUris = listOf(
            "content://vendor.files", "content://vendor.files/",
            "content://vendor.files/a/b/c/d/e/f/g/h/File.txt",
            "content://vendor.files/" + "a".repeat(129) + "/File.txt",
            "content://vendor.files/" + "a".repeat(128) + ".txt",
            "content://vendor.files/files/123", "content://vendor.files/files/Report",
            "content://vendor.files/files/.hidden", "content://vendor.files/files/.hidden.txt",
            "content://vendor.files/files/Report.", "content://vendor.files/files/Report..txt",
            "content://vendor.files/files/Report.abcdefghijk",
            "content://vendor.files/files/../Report.txt", "content://vendor.files/files/./Report.txt",
            "content://vendor.files/files//Report.txt", "content://vendor.files/files/Report.txt/",
            "content://vendor.files/.hidden/Report.txt", "content://vendor.files/path./Report.txt",
            "content://vendor.files/path..name/Report.txt", "content://vendor.files/files/Report%20Name.txt",
            "content://vendor.files/files/%52eport.txt", "content://vendor.files/files/a%2Fb.txt",
            "content://vendor.files/files/a%5Cb.txt", "content://vendor.files/files/a%252Fb.txt",
            "content://vendor.files/files/%E5%86%AC.txt", "content://vendor.files/files/冬.txt",
            "content://vendor.files/%2e%2e/File.txt", "content://vendor.files/files/a:b.txt",
            literal + "?extra", literal + "#extra", "content://10@vendor.files/files/Report.txt",
            "content://vendor.files:42/files/Report.txt", "content://xyz.fenever.assistant.native/files/Report.txt",
            "CONTENT://vendor.files/files/Report.txt", "file:///files/Report.txt"
        ) + listOf("tree", "children", "root", "ROOTS", "search", "recent", "document", "collection",
            "collections", "list", "items", "directory", "directories").map {
            "content://vendor.files/$it/more/Report.txt"
        } + listOf("tree", "collection", "directory").map {
            "content://vendor.files/files/$it.txt"
        }
        val f = Fake()
        for (uri in badUris) {
            val h = handoff(f)
            val t = h.begin(true)!!
            assertNull(uri, receipt(uri))
            assertFalse(uri, h.accept(t, receipt(uri)))
            assertFalse(uri, h.complete(t, true))
        }
        assertEquals(0, f.grantCalls)
        assertEquals(0, f.queryCalls)
        assertEquals(0, f.mimeCalls)
    }

    @Test fun literalProviderNameMustExactlyMatchTerminalBeforeMime() {
        for (name in listOf("report-2026.pdf", "Report-2026.PDF", "Other.pdf",
            "Ｒeport-2026.pdf", " Report-2026.pdf", "Report-2026.pdf ", "Report-2026.pdf/child")) {
            val f = Fake().apply { this.name = name }
            val h = handoff(f)
            val t = h.begin(true)!!
            assertTrue(h.accept(t, receipt(literal)))
            assertEquals(0, f.queryCalls)
            assertFalse(h.complete(t, true))
            assertEquals(1, f.queryCalls)
            assertEquals(0, f.mimeCalls)
            assertEquals(SingleFileSearchResult.NoAuthorizedScope, h.search(t, SingleFileQuery("Report"), true))
        }
    }

    @Test fun literalRequiresProviderDeclaredNonDirectoryMimeAndDoesNotInferType() {
        for (mime in listOf(null, "vnd.android.document/directory", "inode/directory",
            "vnd.android.cursor.dir/vnd.vendor.files", "application/x-directory", "application/collection",
            "application/x-folder", "text/plain\n", "bad")) {
            val f = Fake().apply { name = "Report-2026.pdf"; this.mime = mime }
            val h = handoff(f)
            val t = h.begin(true)!!
            assertTrue(h.accept(t, receipt(literal)))
            assertFalse(h.complete(t, true))
            assertEquals(1, f.mimeCalls)
            assertEquals(SingleFileSearchResult.NoAuthorizedScope, h.search(t, SingleFileQuery("Report"), true))
        }
        val f = Fake().apply { name = "Report-2026.pdf"; mime = "text/plain"; size = null }
        val h = handoff(f)
        val t = h.begin(true)!!
        assertTrue(h.accept(t, receipt(literal)))
        assertTrue(h.complete(t, true))
        val snapshot = (h.search(t, SingleFileQuery("Report"), true) as SingleFileSearchResult.Match).metadata
        assertEquals("text/plain", snapshot.declaredMime)
        assertNull(snapshot.sizeBytes)
    }

    @Test fun literalSecondApprovalGrantRevalidationAndCapturedMetadataRemainBound() {
        val notApproved = Fake()
        val a = handoff(notApproved)
        val at = a.begin(true)!!
        assertTrue(a.accept(at, receipt(literal)))
        assertFalse(a.complete(at, false))
        assertEquals(0, notApproved.queryCalls)

        val missingGrant = Fake().apply { granted = false }
        val b = handoff(missingGrant)
        val bt = b.begin(true)!!
        assertTrue(b.accept(bt, receipt(literal)))
        assertFalse(b.complete(bt, true))
        assertEquals(0, missingGrant.queryCalls)

        val cancelled = Fake().apply { name = "Report-2026.pdf"; afterQuery = { granted = false } }
        val c = handoff(cancelled)
        val ct = c.begin(true)!!
        assertTrue(c.accept(ct, receipt(literal)))
        assertFalse(c.complete(ct, true))
        assertEquals(0, cancelled.mimeCalls)

        val f = Fake().apply { name = "Report-2026.pdf"; size = 35; mime = "application/pdf" }
        val h = handoff(f)
        val t = h.begin(true)!!
        assertTrue(h.accept(t, receipt(literal)))
        assertTrue(h.complete(t, true))
        assertEquals(literal, f.locator)
        // Later provider mutations do not trigger a re-read; results describe
        // the captured immutable metadata only, while every search rechecks grant.
        f.name = "Changed.pdf"
        f.size = 90
        f.mime = "application/octet-stream"
        assertEquals(SingleFileSearchResult.NoMatch, h.search(t, SingleFileQuery("Changed"), true))
        val snap = (h.search(t, SingleFileQuery("Report"), true) as SingleFileSearchResult.Match).metadata
        assertEquals("Report-2026.pdf", snap.name)
        assertEquals(35L, snap.sizeBytes)
        assertEquals("application/pdf", snap.declaredMime)
        assertEquals(1, f.queryCalls)
        assertEquals(1, f.mimeCalls)
        f.granted = false
        assertEquals(SingleFileSearchResult.NoAuthorizedScope, h.search(t, SingleFileQuery("Report"), true))
    }
}
