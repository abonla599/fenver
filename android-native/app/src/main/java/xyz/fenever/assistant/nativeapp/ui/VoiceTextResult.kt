package xyz.fenever.assistant.nativeapp.ui

/** Empty/missing callbacks do not erase previously recognized nonblank words. */
internal object VoiceTextResult {
    fun latest(previous: String, incoming: String?): String =
        incoming?.takeIf { it.isNotBlank() } ?: previous
}
