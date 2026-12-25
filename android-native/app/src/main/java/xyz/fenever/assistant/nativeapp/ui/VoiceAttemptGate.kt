package xyz.fenever.assistant.nativeapp.ui

/** Main-dispatcher state for a physical press and each separate recognizer binder. */
internal class VoiceAttemptGate {
    internal class Ticket
    private var current: Ticket? = null
    private var accepting = false
    private var retried = false
    private var finalDeadline: Long? = null

    fun begin(): Ticket? {
        if (current != null) return null
        retried = false
        finalDeadline = null
        accepting = true
        return Ticket().also { current = it }
    }
    fun isCurrent(ticket: Ticket): Boolean = current === ticket
    fun accepts(ticket: Ticket): Boolean = isCurrent(ticket) && accepting

    /** A released, text-free press may drain only its existing binder for a bounded time.
     * The UI can close immediately; no later press or retry can acquire this ticket. */
    fun beginFinalWait(nowMs: Long, waitMs: Long): Ticket? {
        val ticket = current ?: return null
        if (!accepts(ticket) || finalDeadline != null || waitMs <= 0) return null
        finalDeadline = nowMs + waitMs
        return ticket
    }
    fun isFinalWait(ticket: Ticket): Boolean = isCurrent(ticket) && finalDeadline != null
    fun finalWaitExpired(ticket: Ticket, nowMs: Long): Boolean =
        isFinalWait(ticket) && nowMs >= checkNotNull(finalDeadline)

    /** Once the recognizer finishes early, keep the press alive until release. */
    fun terminal(ticket: Ticket): Boolean {
        if (!accepts(ticket)) return false
        accepting = false
        return true
    }
    fun retry(ticket: Ticket): Ticket? {
        if (!accepts(ticket) || retried || isFinalWait(ticket)) return null
        retried = true
        return Ticket().also { current = it }
    }
    /** Invalidate before cancel/destroy to discard synchronous and delayed callbacks. */
    fun close(): Boolean {
        if (current == null) return false
        current = null
        accepting = false
        retried = false
        finalDeadline = null
        return true
    }
}
