package xyz.fenever.assistant.nativeapp.ui

/** One outstanding platform result slot per mounted launch registration.
 * Never rebind a late callback to a newer request. Main dispatcher only. */
internal class ExternalInputSlot<T : Any> {
    private var mounted = true
    private var pending: T? = null
    val occupied: Boolean get() = pending != null
    fun begin(ticket: T): Boolean {
        if (!mounted || pending != null) return false
        pending = ticket
        return true
    }
    fun consume(): T? = pending.also { pending = null }.takeIf { mounted }
    fun cancel(ticket: T) { if (pending === ticket) pending = null }
    fun dispose() { mounted = false; pending = null }
}
