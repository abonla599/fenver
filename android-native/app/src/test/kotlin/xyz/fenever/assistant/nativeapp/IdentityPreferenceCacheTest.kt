package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class IdentityPreferenceCacheTest {
    private val json = Json { ignoreUnknownKeys = true }

    @Test fun exactCanonicalValuesAreReusedButChangedRawAndResetStayAuthoritative() {
        val cache = identityPreferenceCache(json)
        val one = json.encodeToString(listOf(Identity("owner-a", "A", providerId = "p1")))
        val two = json.encodeToString(listOf(Identity("owner-a", "A", providerId = "p2")))
        val first = cache.read(one)
        repeat(1000) { assertSame(first, cache.read(one)) }
        val second = cache.read(two)
        assertEquals("p2", second.single().providerId)
        assertNotSame(first, second)
        // A changed raw value is always taken from the caller, not a prior
        // owner or selected model. A reset forces even identical bytes to decode.
        assertEquals("p1", cache.read(one).single().providerId)
        val beforeReset = cache.read(one)
        cache.clear()
        assertNotSame(beforeReset, cache.read(one))
    }

    @Test fun legacyTokensAndUnknownOrMalformedRawAreNotRetained() {
        val cache = identityPreferenceCache(json)
        val clean = json.encodeToString(listOf(Identity("owner-a")))
        val old = json.encodeToString(listOf(Identity("owner-a", token = "synthetic-legacy-fixture")))
        val cleanBefore = cache.read(clean)
        val legacy = cache.read(old)
        assertEquals("synthetic-legacy-fixture", legacy.single().token)
        // Migration still receives the original legacy token, but neither record
        // nor raw string can be remembered by this cache.
        assertNotSame(legacy, cache.read(old))
        assertNotSame(cleanBefore, cache.read(clean))
        val unknown = """[{"userId":"owner-a","extra":"synthetic-unknown"}]"""
        val unknownFirst = cache.read(unknown)
        assertEquals("owner-a", unknownFirst.single().userId)
        assertNotSame(unknownFirst, cache.read(unknown))
        val filtered = json.encodeToString(listOf(Identity("owner-a"), Identity("")))
        assertEquals(listOf("owner-a"), cache.read(filtered).map { it.userId })
        assertNotSame(cache.read(filtered), cache.read(filtered))
        assertTrue(cache.read("invalid JSON").isEmpty())
        assertNotSame(cache.read("invalid JSON"), cache.read("invalid JSON"))
        assertEquals(listOf("owner-a"), cache.read(clean).map { it.userId })
    }

    @Test fun cachedListCannotBeMutatedByCaller() {
        val cache = identityPreferenceCache(json)
        val raw = json.encodeToString(listOf(Identity("owner-a"), Identity("owner-b")))
        val read = cache.read(raw)
        try {
            (read as MutableList<Identity>).clear()
            fail("read cache must not expose mutable backing collection")
        } catch (_: UnsupportedOperationException) {
            // Java unmodifiable wrapper also protects a Kotlin cast.
        }
        assertEquals(listOf("owner-a", "owner-b"), cache.read(raw).map { it.userId })
    }
}
