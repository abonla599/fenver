package xyz.fenever.assistant.nativeapp.ui

/** A representation for UI only; no bearer token or request scope in State. */
internal data class ReplyPresentation<T, O>(val target: T, val origin: O, val lease: Any)
internal class ReplySelection<T, S, O>(val target: T, val scope: S, val origin: O, val lease: Any)

/** One exact mounted selection. Re-selecting the identical message creates
 * a new lease; an old cancel or accepted callback cannot clear it. */
internal class ComposerReplyState<T, S, O>(
    private val publish: (ReplyPresentation<T, O>?) -> Unit,
) {
    private var mounted = true
    private var selected: ReplySelection<T, S, O>? = null
    fun select(target: T, scope: S, origin: O) {
        if (!mounted) return
        val value = ReplySelection(target, scope, origin, Any())
        selected = value
        publish(ReplyPresentation(target, origin, value.lease))
    }
    fun current(origin: O): ReplySelection<T, S, O>? = selected?.takeIf { mounted && it.origin == origin }
    fun matches(rendered: ReplyPresentation<T, O>?, origin: O): Boolean {
        if (!mounted) return false
        val current = current(origin)
        return if (rendered == null) current == null else
            rendered.origin == origin && rendered.lease === current?.lease
    }
    fun clear(selection: ReplySelection<T, S, O>) {
        if (mounted && selected === selection) clearValue()
    }
    fun clearRendered(rendered: ReplyPresentation<T, O>, origin: O) {
        if (matches(rendered, origin)) current(origin)?.let(::clear)
    }
    fun clearCurrent(origin: O) { current(origin)?.let(::clear) }
    fun clearOutside(origin: O) {
        if (selected?.origin != origin && selected != null) clearValue()
    }
    private fun clearValue() { selected = null; publish(null) }
    fun dispose() { mounted = false; clearValue() }
}
