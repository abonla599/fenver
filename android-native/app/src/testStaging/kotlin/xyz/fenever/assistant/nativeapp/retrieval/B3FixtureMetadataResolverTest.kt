package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CancellationException

class B3FixtureMetadataResolverTest {
    private val exact = "content://com.android.externalstorage.documents/document/primary%3ADownload%2FFenver-B3-Test.txt"

    private class Resolver : ExactDocumentMetadataResolver {
        var granted = true
        var queryCount = 0
        var grantCount = 0
        var name = "Fenver-B3-Test.txt"
        var revokedDuringQuery = false
        var failQuery: RuntimeException? = null
        override fun hasExactReadGrant(uri: String): Boolean { grantCount++; return granted }
        override fun queryMetadata(uri: String): SelectedDocumentMetadata {
            queryCount++
            failQuery?.let { throw it }
            if (revokedDuringQuery) granted = false
            return SelectedDocumentMetadata(name, "text/plain", 123, 456)
        }
    }

    @Test fun nameConventionRawAsciiExactAndCaseInsensitive() {
        listOf("Fenver-B3-Test", "Fenver-B3-Test.txt", "FENVER-b3-TEST.PDF", "fenver-b3-test.1234567890")
            .forEach { assertTrue(isB3FixtureName(it)) }
        listOf("", " Fenver-B3-Test", "Fenver-B3-Test ", "Fenver-B3-Test.", "Fenver-B3-Test.txt.pdf",
            "Fenver-B3-Test.12345678901", "Fenver-B3-Test/abc", "Fenver-B3-Test.txt\n",
            "private.txt", "Fenver-B3-Teſt.txt", "Ｆenver-B3-Test.txt", "Fenver-B3-Test.文",
            "Fenver-B3-Test.txt\u200e", "Fenver-B3-Test1.txt").forEach { assertFalse(isB3FixtureName(it)) }
    }

    @Test fun exactGrantRequiredAndUnknownNamesNotPublished() {
        val fake = Resolver()
        val wrapper = B3FixtureMetadataResolver(fake)
        fake.granted = false
        assertNull(wrapper.queryMetadata(exact))
        assertEquals(0, fake.queryCount)
        fake.granted = true
        fake.name = "personal document.pdf"
        assertNull(wrapper.queryMetadata(exact))
        assertEquals(1, fake.queryCount)
        fake.name = "Fenver-B3-Test.txt"
        assertEquals("Fenver-B3-Test.txt", wrapper.queryMetadata(exact)?.displayName)
    }

    @Test fun invalidUriNeverConsultsDelegate() {
        val fake = Resolver()
        val wrapper = B3FixtureMetadataResolver(fake)
        for (bad in listOf("file:///sdcard/private.txt", "content://com.example/tree/mydir/document/one", "content://com.example")) {
            assertFalse(wrapper.hasExactReadGrant(bad))
            assertNull(wrapper.queryMetadata(bad))
        }
        assertEquals(0, fake.grantCount)
        assertEquals(0, fake.queryCount)
    }

    @Test fun revocationDuringQueryAndProviderFailureFailClosed() {
        val fake = Resolver()
        val wrapper = B3FixtureMetadataResolver(fake)
        fake.revokedDuringQuery = true
        assertNull(wrapper.queryMetadata(exact))
        fake.granted = true
        fake.revokedDuringQuery = false
        fake.failQuery = IllegalStateException("ignored synthetic provider failure")
        assertNull(wrapper.queryMetadata(exact))
        fake.failQuery = CancellationException()
        try {
            wrapper.queryMetadata(exact)
            fail("Cancellation must propagate")
        } catch (_: CancellationException) { }
    }
}
