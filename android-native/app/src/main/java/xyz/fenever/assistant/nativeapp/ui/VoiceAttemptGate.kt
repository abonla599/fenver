package xyz.fenever.assistant.nativeapp.ui

/** Main-dispatcher state for a physical press and each separate recognizer binder. */
internal class VoiceAttemptGate {
    internal class Ticket
    private var current: Ticket? = null
    private var accepting = false
    private var retried = false

    fun begin(): Ticket? {
        if (current != null) return null
        retried = false
        accepting = true
        return Ticket().also { current = it }
    }
    fun isCurrent(ticket: Ticket): Boolean = current === ticket
    fun accepts(ticket: Ticket): Boolean = isCurrent(ticket) && accepting

    /** Once the recognizer finishes early, keep the press alive until release. */
    fun terminal(ticket: Ticket): Boolean {
        if (!accepts(ticket)) return false
        accepting = false
        return true
    }
    fun retry(ticket: Ticket): Ticket? {
        if (!accepts(ticket) || retried) return null
        retried = true
        return Ticket().also { current = it }
    }
    /** Invalidate before cancel/destroy to discard synchronous and delayed callbacks. */
    fun close(): Boolean {
        if (current == null) return false
        current = null
        accepting = false
        retried = false
        return true
    }
}
