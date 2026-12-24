package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test

class ExactDocumentBatchSelectionTest {
    private val a = "content://synthetic.documents/document/a"
    private val b = "content://synthetic.documents/document/b"
    private fun item(uri: String, read: Boolean = true, prefix: Boolean = false) =
        ExactPickerResult(uri, read, prefix, true)
    private fun result(vararg entries: ExactPickerResult, source: DocumentSelectionSource = DocumentSelectionSource.OPEN_DOCUMENT) =
        ExactDocumentBatchResult.validate(source, entries.toList())
    private class Fake : ExactDocumentMetadataResolver {
        val checks = mutableListOf<String>()
        val queries = mutableListOf<String>()
        val denied = mutableSetOf<String>()
        var read: (String) -> SelectedDocumentMetadata? = { SelectedDocumentMetadata("fixture.txt", null, null, null) }
        override fun hasExactReadGrant(uri: String): Boolean {
            checks += uri
            return uri !in denied
        }
        override fun queryMetadata(uri: String): SelectedDocumentMetadata? {
            queries += uri
            return read(uri)
        }
    }

    @Test fun boundedExactDedupAndOneShot() {
        val fake = Fake()
        val state = ExactDocumentBatchSelection(fake) { true }
        assertNull(state.begin(DocumentSelectionSource.OPEN_DOCUMENT, false))
        val ticket = state.begin(DocumentSelectionSource.OPEN_DOCUMENT, true)!!
        val batch = state.accept(ticket, result(item(a), item(b), item(a)))!!
        assertNull(state.accept(ticket, result(item(a))))
        assertNull(state.readMetadata(batch, false))
        val records = state.readMetadata(batch, true)!!
        assertEquals(2, records.size)
        assertNotSame(records[0].handle, records[1].handle)
        assertEquals(listOf(a, b), fake.queries)
        assertNull(state.readMetadata(batch, true))
        assertTrue(state.revalidate(batch, records[0].handle))
        assertFalse(records.toString().contains(a))
    }

    @Test fun malformedDuplicateConflictZeroOverLimitAndMixedSourceRejected() {
        assertNull(result())
        assertNull(result(item(a), item(a, read = false)))
        assertNull(result(item(a), item(b, prefix = true)))
        assertNull(result(item(a), item("content://synthetic.documents/tree/a")))
        assertNull(ExactDocumentBatchResult.validate(DocumentSelectionSource.OPEN_DOCUMENT,
            List(MAX_EXACT_DOCUMENT_BATCH + 1) { item(a) }))
        assertNotNull(ExactDocumentBatchResult.validate(DocumentSelectionSource.OPEN_DOCUMENT,
            List(MAX_EXACT_DOCUMENT_BATCH) { item("content://synthetic.documents/document/${it}") }))
        val fake = Fake()
        val state = ExactDocumentBatchSelection(fake) { true }
        val ticket = state.begin(DocumentSelectionSource.EXPLICIT_SHARE, true)!!
        assertNull(state.accept(ticket, result(item(a))))
        assertNull(state.accept(ticket, result(item(a), source = DocumentSelectionSource.EXPLICIT_SHARE)))
        assertTrue(fake.checks.isEmpty())
        assertTrue(fake.queries.isEmpty())
    }

    @Test fun mixedPermissionAndFinalRevocationNeverPublishPartial() {
        val fake = Fake()
        val state = ExactDocumentBatchSelection(fake) { true }
        fun batch() = state.accept(state.begin(DocumentSelectionSource.OPEN_DOCUMENT, true)!!,
            result(item(a), item(b)))!!
        fake.denied += b
        assertNull(state.readMetadata(batch(), true))
        assertTrue(fake.queries.isEmpty())
        fake.denied.clear()
        fake.read = {
            if (it == b) fake.denied += a
            SelectedDocumentMetadata("fixture.txt", null, null, null)
        }
        assertNull(state.readMetadata(batch(), true))
        assertEquals(listOf(a, b), fake.queries)
        fake.denied.clear()
        fake.read = { if (it == b) null else SelectedDocumentMetadata("fixture.txt", null, null, null) }
        assertNull(state.readMetadata(batch(), true))
    }

    @Test fun lateCallbackCancellationAndScopeLossCannotRevive() {
        var current = true
        val fake = Fake()
        val state = ExactDocumentBatchSelection(fake) { current }
        val old = state.begin(DocumentSelectionSource.OPEN_DOCUMENT, true)!!
        val latest = state.begin(DocumentSelectionSource.EXPLICIT_SHARE, true)!!
        assertNull(state.accept(old, result(item(a))))
        val batch = state.accept(latest, result(item(a), item(b), source = DocumentSelectionSource.EXPLICIT_SHARE))!!
        fake.read = {
            state.cancel()
            SelectedDocumentMetadata("fixture.txt", null, null, null)
        }
        assertNull(state.readMetadata(batch, true))
        assertEquals(listOf(a), fake.queries)
        val next = state.begin(DocumentSelectionSource.OPEN_DOCUMENT, true)!!
        current = false
        assertNull(state.accept(next, result(item(a))))
        current = true
        assertNull(state.begin(DocumentSelectionSource.OPEN_DOCUMENT, true))
    }

    @Test fun parserStrictlyReconcilesDataClipStreamAndExplicitShare() {
        val parser = ExactDocumentBatchParser
        assertNotNull(parser.picker(a, null, true, false))
        assertNotNull(parser.picker(a, listOf(a,b), true, false))
        assertNull(parser.picker(b, listOf(a,b), true, false))
        assertNull(parser.picker(a, emptyList(), true, false))
        assertNull(parser.picker(a, listOf(a,b), false, false))
        assertNull(parser.picker(a, listOf(a,b), true, true))
        assertNull(parser.share(false, true, listOf(a,b), null, null, true, false))
        assertNull(parser.share(true, false, listOf(a,b), null, null, true, false))
        assertNull(parser.share(true, true, listOf(a,b), b, null, true, false))
        assertNull(parser.share(true, true, listOf(a,b), a, listOf(b,a), true, false))
        assertNull(parser.share(true, true, listOf(a,b), a, listOf(a), true, false))
        assertNull(parser.share(true, true, listOf("content://file.provider/files/a"), null, null, true, false))
        assertNotNull(parser.share(true, true, listOf(a,b), a, listOf(a,b), true, false))
        assertNotNull(parser.share(true, false, listOf(a), null, null, true, false))
    }

    @Test fun sameNameCandidatesHaveDistinctSelectionOrdinalsNotProviderLabels() {
        val fake = Fake()
        val authority = RetrievalSessionAuthority("owner", "server", "route", "session", 1, Any())
        val port = DormantDocumentRetrievalPort(fake) { true }
        val controller = RetrievalSessionCoordinator(authority, { authority }, port)
        val request = controller.beginSelection(RetrievalSelectionKind.PICK, true)!!
        val ticket = port.begin(request, true)!!
        assertTrue(port.accept(request, ticket, result(item(a), item(b))))
        val grants = port.load(request, true)!!
        val metadata = grants.map { port.metadata(it)!! }
        assertEquals(listOf("fixture.txt", "fixture.txt"), metadata.map { it.displayName })
        assertEquals(listOf("本次已选文件 1", "本次已选文件 2"), metadata.map { it.sourceLabel })
        assertEquals(SelectionResult.Ready(2), controller.completeSelection(request, grants))
        val ambiguous = controller.search(RetrievalQuery(filenameFragment = "fixture.txt")) as RetrievalResult.Ambiguous
        assertEquals(setOf("本次已选文件 1", "本次已选文件 2"), ambiguous.candidates.map { it.sourceLabel }.toSet())
        assertTrue(ambiguous.candidates.none { it.sourceLabel.contains("synthetic.documents") })
    }

    @Test fun requestBoundPortWorksWithRealPureCoordinatorButNeverOpens() {
        val fake = Fake()
        fake.read = { SelectedDocumentMetadata(if (it == a) "fixture.pdf" else "other.txt",
            if (it == a) "application/pdf" else null, 10L, null) }
        val authority = RetrievalSessionAuthority("owner", "server", "route", "session", 1, Any())
        val port = DormantDocumentRetrievalPort(fake) { true }
        val controller = RetrievalSessionCoordinator(authority, { authority }, port)
        val request = controller.beginSelection(RetrievalSelectionKind.PICK, true)!!
        val ticket = port.begin(request, true)!!
        assertTrue(port.accept(request, ticket, result(item(a), item(b))))
        assertTrue(fake.queries.isEmpty())
        assertNull(port.load(request, false))
        val grants = port.load(request, true)!!
        assertEquals(2, grants.size)
        assertSame(request, grants[0].request)
        assertFalse(grants.toString().contains(a))
        assertEquals(MetadataType.PDF, port.metadata(grants[0])!!.declaredType)
        assertNull(port.metadata(grants[1])!!.declaredType)
        assertEquals(SelectionResult.Ready(2), controller.completeSelection(request, grants))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, port.open(grants[0]))
        assertEquals(listOf(a, b), fake.queries)
        assertNull(port.begin(request, true))
        val next = controller.beginSelection(RetrievalSelectionKind.PICK, true)!!
        val nextTicket = port.begin(next, true)!!
        assertFalse(port.accept(request, ticket, result(item(a))))
        assertEquals(RetrievalGrantState.MISSING, port.grantState(grants[0]))
        assertTrue(port.accept(next, nextTicket, result(item(a))))
        val replacement = port.load(next, true)!!.single()
        assertNotEquals(grants[0].grantId, replacement.grantId)
        fake.denied += a
        assertEquals(RetrievalGrantState.REVOKED, port.grantState(replacement))
        fake.denied.clear()
        assertNull(port.metadata(replacement))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, port.open(replacement))
    }
}
