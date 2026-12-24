package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test

class ExactDocumentSelectionTest {
    private val exact = "content://synthetic.documents/document/folder%3Afake%2Fnote"
    private val metadata = SelectedDocumentMetadata("fixture.txt", "text/plain", 12L, null)
    private class FakeResolver : ExactDocumentMetadataResolver {
        var allowed = true
        var checks = mutableListOf<String>()
        var queries = mutableListOf<String>()
        var response: SelectedDocumentMetadata? = null
        var onQuery: () -> Unit = {}
        var failQuery = false
        override fun hasExactReadGrant(uri: String): Boolean {
            checks += uri
            return allowed
        }
        override fun queryMetadata(uri: String): SelectedDocumentMetadata? {
            queries += uri
            onQuery()
            if (failQuery) throw SecurityException("fixture revoke")
            return response
        }
    }
    private fun result(raw: String = exact, read: Boolean = true, prefix: Boolean = false,
                       one: Boolean = true) = ExactPickerResult(raw, read, prefix, one)

    @Test fun explicitSingleExactMetadataOneShot() {
        val fake = FakeResolver().also { it.response = metadata }
        val state = ExactDocumentSelection(fake) { true }
        assertNull(state.begin(false))
        val ticket = state.begin(true)!!
        val handle = state.accept(ticket, result())!!
        assertNull(state.accept(ticket, result()))
        assertNull(state.readMetadata(handle, false))
        assertTrue(fake.queries.isEmpty())
        assertEquals(metadata, state.readMetadata(handle, true))
        assertEquals(listOf(exact), fake.queries)
        assertEquals(listOf(exact, exact), fake.checks)
        assertNull(state.readMetadata(handle, true))
        assertTrue(state.revalidate(handle))
        assertEquals(1, fake.queries.size)
        assertFalse(handle.toString().contains(exact))
        assertFalse(metadata.toString().contains("fixture.txt"))
    }

    @Test fun cancellationAndLateResultsNeverQuery() {
        val fake = FakeResolver()
        val state = ExactDocumentSelection(fake) { true }
        val old = state.begin(true)!!
        val newer = state.begin(true)!!
        assertNull(state.accept(old, result()))
        assertNull(state.accept(newer, null))
        assertNull(state.accept(newer, result()))
        val ticket = state.begin(true)!!
        val handle = state.accept(ticket, result())!!
        state.cancel()
        assertNull(state.readMetadata(handle, true))
        assertFalse(state.revalidate(handle))
        assertTrue(fake.checks.isEmpty())
        assertTrue(fake.queries.isEmpty())
    }

    @Test fun rejectsNonExactTreeNoGrantAndMultipleWithoutResolver() {
        val fake = FakeResolver()
        val state = ExactDocumentSelection(fake) { true }
        val rejected = listOf(
            result("file:///data/fixture"), result("https://example.invalid/document/a"),
            result("content:///document/a"), result("content://a/tree/a"),
            result("content://a/tree/a/document/b"), result("content://a/document/a/children"),
            result("content://a/document/a?query=1"), result("content://a/document/a#x"),
            result("content://user@a/document/a"), result("content://a/document/%00"),
            result(read = false), result(prefix = true), result(one = false))
        rejected.forEach { assertNull(state.accept(state.begin(true)!!, it)) }
        assertTrue(fake.checks.isEmpty())
        assertTrue(fake.queries.isEmpty())
    }

    @Test fun providerRevokeBeforeAndDuringReadIsFailClosed() {
        val fake = FakeResolver().also { it.response = metadata; it.allowed = false }
        val state = ExactDocumentSelection(fake) { true }
        val first = state.accept(state.begin(true)!!, result())!!
        assertNull(state.readMetadata(first, true))
        assertTrue(fake.queries.isEmpty())
        fake.allowed = true
        assertFalse(state.revalidate(first))
        val second = state.accept(state.begin(true)!!, result())!!
        fake.onQuery = { fake.allowed = false }
        assertNull(state.readMetadata(second, true))
        assertEquals(listOf(exact), fake.queries)
        fake.allowed = true
        assertFalse(state.revalidate(second))
    }

    @Test fun scopeChangeAndCancellationDuringQueryDontPublish() {
        var current = true
        val fake = FakeResolver().also { it.response = metadata }
        val state = ExactDocumentSelection(fake) { current }
        val first = state.accept(state.begin(true)!!, result())!!
        current = false
        assertNull(state.readMetadata(first, true))
        assertTrue(fake.queries.isEmpty())
        current = true
        assertNull(state.begin(true))
        val newMount = ExactDocumentSelection(fake) { current }
        val second = newMount.accept(newMount.begin(true)!!, result())!!
        lateinit var replacement: SelectedDocumentHandle
        fake.onQuery = {
            newMount.cancel()
            replacement = newMount.accept(newMount.begin(true)!!, result())!!
        }
        assertNull(newMount.readMetadata(second, true))
        fake.onQuery = {}
        assertEquals(metadata, newMount.readMetadata(replacement, true))
        val third = newMount.accept(newMount.begin(true)!!, result())!!
        fake.onQuery = { newMount.close() }
        assertNull(newMount.readMetadata(third, true))
        assertNull(newMount.begin(true))
    }

    @Test fun unknownMetadataStaysUnknownAndMalformedOrProviderFailureReject() {
        val fake = FakeResolver()
        val state = ExactDocumentSelection(fake) { true }
        val malformed = listOf(
            metadata.copy(displayName = "../fixture"),
            metadata.copy(displayName = "fullwidth／slash"),
            metadata.copy(displayName = "fullwidth：colon"),
            metadata.copy(displayName = "bidi\u202E.txt"),
            metadata.copy(displayName = "format\u200D.txt"),
            metadata.copy(displayName = "lone\uD800.txt"),
            metadata.copy(mimeType = "not mime"),
            metadata.copy(mimeType = "vnd.android.document/directory"),
            metadata.copy(sizeBytes = -1),
            metadata.copy(modifiedAtMillis = -1))
        malformed.forEach {
            fake.response = it
            val handle = state.accept(state.begin(true)!!, result())!!
            assertNull(state.readMetadata(handle, true))
            assertFalse(state.revalidate(handle))
        }
        val unknown = metadata.copy(mimeType = null, sizeBytes = null, modifiedAtMillis = null)
        fake.response = unknown
        assertEquals(unknown, state.readMetadata(state.accept(state.begin(true)!!, result())!!, true))
        fake.failQuery = true
        assertNull(state.readMetadata(state.accept(state.begin(true)!!, result())!!, true))
    }
}
