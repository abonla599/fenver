package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.lastMatchingBeforeTail
import java.util.LinkedList
import kotlin.random.Random

class PreferenceReadPerformanceTest {
    @Test fun hexExactlyMatchesAllByteValuesAndExistingFormattedKeys() {
        val all = ByteArray(256) { it.toByte() }
        fun previous(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        assertEquals(previous(all), lowerHex(all))
        assertEquals("", lowerHex(ByteArray(0)))
        val rng = Random(4419)
        repeat(256) {
            val scope = "${rng.nextInt()}|https://服务.example/${rng.nextInt()}"
            val digest = java.security.MessageDigest.getInstance("SHA-256").digest(scope.toByteArray())
            assertEquals(previous(digest), lowerHex(digest))
        }
    }

    @Test fun preferenceCacheReusesOnlyExactRawAndNeverConfusesChangedValues() {
        var decodeCalls = 0
        val cache = RawPreferenceValueCache { raw ->
            decodeCalls++
            if ('=' in raw) mapOf(raw.substringBefore('=') to raw.substringAfter('=').toInt()) else emptyMap()
        }
        val first = cache.read("a=8")
        repeat(10000) { assertSame(first, cache.read("a=8")) }
        assertEquals(1, decodeCalls)
        val editedCopy = first.toMutableMap()
        editedCopy["a"] = 99
        assertEquals(8, cache.read("a=8")["a"])
        assertEquals(9, cache.read("a=9")["a"])
        assertEquals(emptyMap<String, Int>(), cache.read("malformed"))
        assertEquals(8, cache.read("a=8")["a"])
        assertEquals(4, decodeCalls)
    }

    @Test fun reverseHistorySearchExactlyMatchesOldBehaviorAndStopsAtNearestUser() {
        val rng = Random(4420)
        repeat(1000) {
            val list = List(rng.nextInt(0, 100)) { rng.nextInt(0, 10) }
            val expected = list.dropLast(1).lastOrNull { it == 3 }
            assertEquals(expected, lastMatchingBeforeTail(list) { it == 3 })
            assertEquals(expected, lastMatchingBeforeTail(LinkedList(list)) { it == 3 })
        }
        val longHistory = List(50_000) { it } + listOf(-1, -2)
        var inspected = 0
        assertEquals(-1, lastMatchingBeforeTail(longHistory) { inspected++; it == -1 })
        assertEquals(1, inspected)
    }
}
