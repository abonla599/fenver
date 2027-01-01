package xyz.fenever.assistant.nativeapp.ui

import java.util.Locale

/** The same explicit, local-only voice contract as the Web client.
 * No content is saved or passed to a remote model. Actual synthesis lives
 * in the device's selected speech engine and remains separately testable. */
internal data class ReadAloudVoice(
    val key: String,
    val language: String,
    val networkRequired: Boolean,
    val installed: Boolean,
)

internal object LocalReadAloudPolicy {
    const val MAX_TEXT = 32_000
    const val CHUNK = 180

    fun language(text: String): String =
        if (text.codePoints().anyMatch { Character.UnicodeScript.of(it) == Character.UnicodeScript.HAN })
            "zh" else "en"

    fun chooseVoice(voices: Collection<ReadAloudVoice>, language: String): ReadAloudVoice? {
        val suitable = voices.filter { it.key.isNotBlank() && it.installed && !it.networkRequired &&
            it.language.lowercase(Locale.ROOT).substringBefore('-').substringBefore('_') == language }
        return suitable.sortedWith(compareBy<ReadAloudVoice> {
            if (language == "zh" && it.language.lowercase(Locale.ROOT).replace('_', '-') == "zh-cn") 0 else 1
        }.thenBy { it.key }).firstOrNull()
    }

    fun split(text: String): List<String> {
        if (text.isBlank() || text.length > MAX_TEXT) return emptyList()
        val chars = text.codePoints().toArray()
        val breaks = "。！？；，、.!?;".codePoints().toArray()
        val chunks = mutableListOf<String>()
        var start = 0
        while (start < chars.size) {
            var end = minOf(chars.size, start + CHUNK)
            if (end < chars.size) {
                for (i in end - 1 downTo start + CHUNK / 2) {
                    val cp = chars[i]
                    if (Character.isWhitespace(cp) || cp in breaks) {
                        end = i + 1
                        break
                    }
                }
            }
            val part = String(chars, start, end - start)
            if (part.isNotBlank()) chunks += part
            start = end
        }
        return chunks
    }
}
