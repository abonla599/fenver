package xyz.fenever.assistant.nativeapp.ui

/** Used only with one run's append-only content buffer on the main dispatcher.
 * Do not materialize a String on idle ticks. Terminal paths still take the
 * complete buffer directly. Equal-length replacement is deliberately unsupported. */
internal class AppendOnlySnapshot {
    private var lastLength = 0
    fun next(buffer: CharSequence): String? {
        if (buffer.length == lastLength) return null
        lastLength = buffer.length
        return buffer.toString()
    }
}
