package xyz.fenever.assistant.nativeapp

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
internal class RawPreferenceValueCache<T : Any>(private val decode: (String) -> T) {
    private var raw: String? = null
    private var value: T? = null

    @Synchronized
    fun read(current: String): T {
        if (current == raw) value?.let { return it }
        val decoded = decode(current)
        raw = current
        value = decoded
        return decoded
    }
}
