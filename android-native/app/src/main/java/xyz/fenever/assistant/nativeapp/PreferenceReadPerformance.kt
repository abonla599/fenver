package xyz.fenever.assistant.nativeapp

import java.util.Collections
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/** Compatible lowercase two-digit hex, without constructing one Formatter per byte. */
internal fun lowerHex(bytes: ByteArray): String {
    val digits = "0123456789abcdef"
    return buildString(bytes.size * 2) {
        for (byte in bytes) {
            val value = byte.toInt() and 0xff
            append(digits[value ushr 4])
            append(digits[value and 0x0f])
        }
    }
}

/** One-entry memo for immutable, non-secret preference values. The caller
 * always fetches the actual raw preference first. No write or authority is
 * cached, and changed/malformed raw values still pass through the decoder. */
internal class RawPreferenceValueCache<T : Any>(
    private val canCache: (String, T) -> Boolean = { _, _ -> true },
    private val decode: (String) -> T,
) {
    private var raw: String? = null
    private var value: T? = null

    @Synchronized
    fun read(current: String): T {
        if (current == raw) value?.let { return it }
        val decoded = decode(current)
        if (canCache(current, decoded)) {
            raw = current
            value = decoded
        } else {
            clear()
        }
        return decoded
    }

    @Synchronized
    fun clear() {
        raw = null
        value = null
    }
}

/** The identity JSON is read frequently from Compose (preferred model and
 * account labels), but only an exact normal serialization may be memoized.
 * Legacy token-bearing, malformed, filtered or unknown-field records still
 * decode as before and are never retained as raw bytes by the memo. Never
 * cache the selected owner, credentials, or a generation. */
internal fun identityPreferenceCache(json: Json): RawPreferenceValueCache<List<Identity>> =
    RawPreferenceValueCache(
        canCache = { current, decoded ->
            decoded.all { it.token.isEmpty() } &&
                runCatching { current == json.encodeToString(decoded) }.getOrDefault(false)
        },
        decode = { raw ->
            val decoded = runCatching { json.decodeFromString<List<Identity>>(raw) }
                .getOrNull()?.filter { it.userId.isNotEmpty() } ?: emptyList()
            Collections.unmodifiableList(decoded)
        },
    )
