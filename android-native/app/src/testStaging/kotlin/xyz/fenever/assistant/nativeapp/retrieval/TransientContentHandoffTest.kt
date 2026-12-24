package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test

class TransientContentHandoffTest {
    private val raw = "content://vendor.fixture/document/primary%3ADownload%2FFenver-B3-Test.txt"
    private fun result(rawUri: String = raw, clip: List<String>? = null,
                       read: Boolean = true, write: Boolean = false, persist: Boolean = false,
                       prefix: Boolean = false) =
        TransientContentResult.parse(rawUri, clip, read, write, persist, prefix)

    private class Fake : TransientContentMetadataResolver {
        var grant = true
        var name = "Fenver-B3-Test.txt"
        var size: Long? = 10L
        var mime: String? = "text/plain"
        var queryCalls = 0
        var typeCalls = 0
        var grantCalls = 0
        var queryAction: () -> Unit = {}
        var typeAction: () -> Unit = {}
        var grantAction: () -> Unit = {}
        var actualUri: String? = null
        override fun hasExactReadGrant(uri: String): Boolean {
            grantCalls++; grantAction(); return grant
        }
        override fun queryOpenableMetadata(uri: String): TransientOpenableMetadata {
            queryCalls++; actualUri = uri; queryAction(); return TransientOpenableMetadata(name, size)
        }
        override fun declaredMimeType(uri: String): String? {
            typeCalls++; typeAction(); return mime
        }
    }
    private class Scope {
        var current = true
        var worker = true
    }
    private fun handoff(fake: Fake, scope: Scope = Scope()) =
        TransientContentHandoff(fake, { scope.current }, { scope.worker })
    private fun accepted(h: TransientContentHandoff): TransientContentTicket =
        h.begin(true)!!.also { assertTrue(h.accept(it, result())) }

    @Test fun narrowLocatorAcceptanceAndRedaction() {
        assertTrue(TransientContentUri.valid(raw))
        assertTrue(TransientContentUri.valid("content://vendor.fixture/document/raw-id_01"))
        assertTrue(TransientContentUri.valid("content://vendor.fixture/document/primary%3AFolder%2F%E6%B5%8B%E8%AF%95.txt"))
        assertNotNull(result(clip = listOf(raw)))
        assertFalse(result().toString().contains(raw))
        assertFalse(TransientOpenableMetadata("secret", 5).toString().contains("secret"))
    }

    @Test fun malformedTreeTraversalAuthorityAndGenericPathsDenied() {
        listOf(
            "file:///document/foo", "content:///document/foo",
            "content://10@vendor.fixture/document/foo", "content://vendor.fixture:42/document/foo",
            "content://vendor%2Efixture/document/foo", "content://.vendor.fixture/document/foo",
            "content://xyz.fenever.assistant.native/document/foo", "content://vendor.fixture/tree/foo",
            "content://vendor.fixture/tree/foo/document/bar", "content://vendor.fixture/other/foo",
            "content://vendor.fixture/document/foo?x=1", "content://vendor.fixture/document/foo#bar",
            "content://vendor.fixture/document/foo/bar", "content://vendor.fixture/document/",
            "content://vendor.fixture/document/..", "content://vendor.fixture/document/%2e%2E",
            "content://vendor.fixture/document/primary%3Afoo%2F..%2Fbar",
            "content://vendor.fixture/document/primary%3Afoo%2Ftree%2Fbar",
            "content://vendor.fixture/document/primary%3Afoo%2F%2Fbar",
            "content://vendor.fixture/document/foo%5Cbar", "content://vendor.fixture/document/foo%00bar",
            "content://vendor.fixture/document/foo%2500bar", "content://vendor.fixture/document/%C0%AF",
            "content://vendor.fixture/document/%E2%80%8B", "content://vendor.fixture/document/%EF%BC%8F",
            "content://vendor.fixture/document/foo%3Fbar", "content://vendor.fixture/document/foo%23bar"
        ).forEach { assertFalse(it, TransientContentUri.valid(it)) }
    }

    @Test fun receiptRejectsMultipleContradictoryOrBroadGrants() {
        assertNull(result(clip = emptyList()))
        assertNull(result(clip = listOf(raw, raw)))
        assertNull(result(clip = listOf("content://vendor.fixture/document/another")))
        assertNull(result(read = false))
        assertNull(result(write = true))
        assertNull(result(persist = true))
        assertNull(result(prefix = true))
        assertNull(TransientContentResult.parse(null, listOf(raw), true, false, false, false))
    }

    @Test fun explicitSecondConfirmationAndFixedLocalSearch() {
        val fake = Fake()
        val h = handoff(fake)
        assertNull(h.begin(false))
        val t = accepted(h)
        assertEquals(0, fake.grantCalls)
        assertEquals(0, fake.queryCalls)
        assertTrue(h.complete(t, true))
        assertEquals(1, fake.queryCalls)
        assertEquals(1, fake.typeCalls)
        assertEquals(raw, fake.actualUri)
        val found = h.searchFixture(t, true)!!
        assertEquals("Fenver-B3-Test.txt", found.displayName)
        assertEquals("text/plain", found.mimeType)
        assertEquals(10L, found.sizeBytes)
        assertNull(found.modifiedAtMillis)
        assertNull(h.searchFixture(t, true))
        assertEquals(1, fake.queryCalls)
    }

    @Test fun unapprovedOrWrongWorkerDoesNotQuery() {
        val fake = Fake()
        val a = handoff(fake)
        assertFalse(a.complete(accepted(a), false))
        assertNull(a.begin(true))
        val s = Scope().apply { worker = false }
        val b = handoff(fake, s)
        assertFalse(b.complete(accepted(b), true))
        assertEquals(0, fake.queryCalls)
    }

    @Test fun foreignTicketCancellationAndDuplicatesCannotReuseLease() {
        val fake = Fake()
        val h = handoff(fake)
        val t = accepted(h)
        val foreign = TransientContentTicket()
        assertFalse(h.accept(foreign, result()))
        assertFalse(h.complete(foreign, true))
        assertFalse(h.accept(t, result()))
        assertFalse(h.complete(t, true))
        assertNull(h.begin(true))
        val b = handoff(fake)
        val bt = b.begin(true)!!
        assertFalse(b.accept(bt, null))
        assertFalse(b.accept(bt, result()))
        assertEquals(0, fake.queryCalls)
    }

    @Test fun wrongNamesNeverReadMimeAndNeverDisplay() {
        listOf("Private.txt", "Fenver-B3-Test.txt.exe", "Fenver-B3-Test/abc", "Fenver-B3-Test\n").forEach { bad ->
            val fake = Fake().apply { name = bad }
            val h = handoff(fake)
            val t = accepted(h)
            assertFalse(h.complete(t, true))
            assertEquals(0, fake.typeCalls)
            assertNull(h.searchFixture(t, true))
        }
    }

    @Test fun absentGrantOrRevocationDuringQueryNoMimeOrPublication() {
        val fake = Fake().apply { grant = false }
        val h = handoff(fake)
        assertFalse(h.complete(accepted(h), true))
        assertEquals(0, fake.queryCalls)
        val other = Fake().apply { queryAction = { grant = false } }
        val b = handoff(other)
        val t = accepted(b)
        assertFalse(b.complete(t, true))
        assertEquals(0, other.typeCalls)
        other.grant = true
        assertNull(b.searchFixture(t, true))
    }

    @Test fun scopeChangeDuringQueryOrTypeAndExplicitCloseDiscard() {
        val s = Scope()
        val fake = Fake().apply { queryAction = { s.current = false } }
        val h = handoff(fake, s)
        val t = accepted(h)
        assertFalse(h.complete(t, true))
        assertEquals(0, fake.typeCalls)
        s.current = true
        assertNull(h.searchFixture(t, true))
        val other = Fake().apply { typeAction = { grant = false } }
        val b = handoff(other)
        assertFalse(b.complete(accepted(b), true))
        val last = Fake()
        val c = handoff(last)
        val ct = accepted(c)
        last.queryAction = { c.close() }
        assertFalse(c.complete(ct, true))
        assertEquals(0, last.typeCalls)
    }

    @Test fun metadataValidationAndUnknownFields() {
        listOf("vnd.android.document/directory", "text/plain\n", "invalid").forEach { bad ->
            val f = Fake().apply { mime = bad }
            val h = handoff(f)
            assertFalse(h.complete(accepted(h), true))
        }
        val f = Fake().apply { size = -1 }
        val a = handoff(f)
        assertFalse(a.complete(accepted(a), true))
        val other = Fake().apply { size = null; mime = null }
        val b = handoff(other)
        val t = accepted(b)
        assertTrue(b.complete(t, true))
        assertNull(b.searchFixture(t, true)!!.sizeBytes)
    }

    @Test fun revocationAfterMetadataBeforeSearchFailsClosed() {
        val f = Fake()
        val h = handoff(f)
        val t = accepted(h)
        assertTrue(h.complete(t, true))
        f.grant = false
        assertNull(h.searchFixture(t, true))
        f.grant = true
        assertNull(h.searchFixture(t, true))
    }

    @Test fun resolverExceptionNoRetryAndCancellationPropagates() {
        val f = Fake().apply { queryAction = { throw SecurityException("synthetic") } }
        val a = handoff(f)
        val at = accepted(a)
        assertFalse(a.complete(at, true))
        assertFalse(a.complete(at, true))
        assertEquals(1, f.queryCalls)
        val bFake = Fake().apply { typeAction = { throw java.util.concurrent.CancellationException() } }
        val b = handoff(bFake)
        val bt = accepted(b)
        try {
            b.complete(bt, true)
            fail("expected cancellation")
        } catch (_: java.util.concurrent.CancellationException) { }
        assertNull(b.searchFixture(bt, true))
    }

    @Test fun diagnosticReasonsAreFiniteAndRetainExactAcceptance() {
        fun refused(raw: String?, clip: List<String>? = null, read: Boolean = true,
                    write: Boolean = false, persist: Boolean = false, prefix: Boolean = false): TransientContentRefusal {
            val result = TransientContentResult.parseDiagnostic(raw, clip, read, write, persist, prefix)
            assertNull(TransientContentResult.parse(raw, clip, read, write, persist, prefix))
            assertTrue(result is TransientContentParse.Refused)
            return (result as TransientContentParse.Refused).reason
        }
        assertEquals(TransientContentRefusal.URI_MISSING, refused(null))
        assertEquals(TransientContentRefusal.MISSING_READ_FLAG, refused(raw, read = false))
        assertEquals(TransientContentRefusal.UNEXPECTED_WRITE, refused(raw, write = true))
        assertEquals(TransientContentRefusal.UNEXPECTED_PERSIST, refused(raw, persist = true))
        assertEquals(TransientContentRefusal.UNEXPECTED_PREFIX, refused(raw, prefix = true))
        assertEquals(TransientContentRefusal.CLIP_SHAPE, refused(raw, listOf(raw, raw)))
        assertEquals(TransientContentRefusal.CLIP_SHAPE, refused(raw, listOf("content://vendor.fixture/document/another")))
        assertEquals(TransientContentRefusal.URI_LENGTH, refused(""))
        assertEquals(TransientContentRefusal.URI_RAW_CHARACTERS, refused("content://vendor.fixture/document/测试"))
        assertEquals(TransientContentRefusal.URI_MALFORMED, refused("content://vendor.fixture/document/%xx"))
        assertEquals(TransientContentRefusal.URI_SCHEME, refused("file://vendor.fixture/document/file"))
        assertEquals(TransientContentRefusal.URI_AUTHORITY, refused("content://10@vendor.fixture/document/file"))
        assertEquals(TransientContentRefusal.URI_QUERY_OR_FRAGMENT, refused("$raw?query"))
        assertEquals(TransientContentRefusal.URI_PATH_SHAPE, refused("content://vendor.fixture/tree/file"))
        assertEquals(TransientContentRefusal.URI_DOCUMENT_ID, refused("content://vendor.fixture/document/file!"))
        assertEquals(TransientContentRefusal.URI_DECODED_INVALID, refused("content://vendor.fixture/document/%FF"))
        assertEquals(TransientContentRefusal.URI_TRAVERSAL, refused("content://vendor.fixture/document/%2E%2E"))
        val accepted = TransientContentResult.parseDiagnostic(raw, listOf(raw), true, false, false, false)
        assertTrue(accepted is TransientContentParse.Accepted)
        assertEquals(raw, (accepted as TransientContentParse.Accepted).receipt.uri)
        assertFalse(accepted.toString().contains(raw))
        val rejected = TransientContentResult.parseDiagnostic(raw + "?private-opaque", null, true, false, false, false)
        assertFalse(rejected.toString().contains("private-opaque"))
    }

    @Test fun allReturnedUnexpectedGrantCombinationsStayRefusedWithFiniteDetails() {
        val reasons = listOf(
            TransientContentRefusal.UNEXPECTED_WRITE,
            TransientContentRefusal.UNEXPECTED_PERSIST,
            TransientContentRefusal.UNEXPECTED_WRITE_PERSIST,
            TransientContentRefusal.UNEXPECTED_PREFIX,
            TransientContentRefusal.UNEXPECTED_WRITE_PREFIX,
            TransientContentRefusal.UNEXPECTED_PERSIST_PREFIX,
            TransientContentRefusal.UNEXPECTED_WRITE_PERSIST_PREFIX,
        )
        for (bits in 1..7) {
            val write = bits and 1 != 0
            val persist = bits and 2 != 0
            val prefix = bits and 4 != 0
            for (read in listOf(false, true)) {
                for (locator in listOf(raw, "content://vendor.fixture/document/foo?PRIVATE_VALUE", "content://vendor.fixture/other/foo")) {
                    for (clip in listOf(null, listOf(locator), listOf("content://vendor.fixture/document/other"), emptyList())) {
                        val rejected = TransientContentResult.parseDiagnostic(locator, clip, read, write, persist, prefix)
                            as TransientContentParse.Refused
                        assertNull(TransientContentResult.parse(locator, clip, read, write, persist, prefix))
                        assertEquals(if (read) reasons[bits - 1] else TransientContentRefusal.MISSING_READ_FLAG, rejected.reason)
                        if (read) {
                            assertEquals(TransientContentUri.classify(locator), rejected.detail!!.uriRefusal)
                            val expectedClip = if (clip == null) TransientClipShape.CLIP_ABSENT
                                else if (clip == listOf(locator)) TransientClipShape.CLIP_AGREES else TransientClipShape.CLIP_CONTRADICTS
                            assertEquals(expectedClip, rejected.detail.clip)
                            assertEquals(rejected.reason.name + "__" +
                                (TransientContentUri.classify(locator)?.name ?: "URI_SHAPE_ACCEPTED") +
                                "__" + expectedClip.name, rejected.diagnosticCode())
                        } else assertNull(rejected.detail)
                        assertFalse(rejected.diagnosticCode().contains(locator))
                        assertFalse(rejected.toString().contains("PRIVATE_VALUE"))
                    }
                }
            }
        }
        assertNotNull(TransientContentResult.parse(raw, listOf(raw), true, false, false, false))
    }
}
