package xyz.fenever.assistant.nativeapp.ui

/** A local proposal contains only a strict prefix and a curated suffix. It is
 * never a model result, remembered private text, or an instruction to send. */
internal data class ComposerCompletion(val prefix: String, val suffix: String) {
    fun appendIfCurrent(text: String, start: Int, end: Int, composing: Boolean): String? =
        if (text == prefix && eligibleCompletionInput(text, start, end, composing)) text + suffix else null
}

private val commonCompletionPrompts = listOf(
    "帮我整理一下重点", "帮我制定一个清晰的计划", "帮我把这段文字改得更自然",
    "帮我列一份检查清单", "请用简单的话解释一下", "请给我一个具体的例子",
    "还有哪些需要注意的地方？", "能不能换一种更简单的方式？",
)

private fun eligibleCompletionInput(text: String, start: Int, end: Int, composing: Boolean): Boolean =
    !composing && start == text.length && end == text.length && text.length in 2..60 &&
        text.isNotBlank() && text.none { it.isISOControl() }

/** Only the host's already-confirmed *local curated templates* and the built-in
 * home/common catalogs are eligible. No previous transcribed text is copied. */
internal fun localComposerCompletion(text: String, start: Int, end: Int, composing: Boolean,
                                     turnPrompts: List<String>, homePrompts: List<String>): ComposerCompletion? {
    if (!eligibleCompletionInput(text, start, end, composing)) return null
    val match = sequenceOf(turnPrompts, homePrompts, commonCompletionPrompts)
        .flatten().firstOrNull { it.length in (text.length + 1)..60 && it.startsWith(text) &&
            it.none { ch -> ch.isISOControl() } } ?: return null
    return ComposerCompletion(text, match.substring(text.length))
}
