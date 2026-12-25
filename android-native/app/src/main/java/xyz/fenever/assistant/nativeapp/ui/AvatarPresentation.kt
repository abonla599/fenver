package xyz.fenever.assistant.nativeapp.ui

/**
 * One mounted account's display state. A chosen graphic is a preview, not
 * server confirmation. Its exact save operation owns settlement; a stale read
 * or another operation cannot replace/rollback a pending preview.
 */
internal class AvatarPresentation<T>(initial: T) {
    private var confirmed: T = initial
    private var pending: Pair<AvatarRequestTicket, T>? = null

    val display: T get() {
        val current = pending
        return if (current != null) current.second else confirmed
    }

    fun publishRead(value: T): Boolean {
        if (pending != null) return false
        confirmed = value
        return true
    }

    fun begin(operation: AvatarRequestTicket, preview: T): Boolean {
        if (pending != null) return false
        pending = operation to preview
        return true
    }

    fun confirm(operation: AvatarRequestTicket, value: T): Boolean {
        if (pending?.first !== operation) return false
        confirmed = value
        pending = null
        return true
    }

    fun rollback(operation: AvatarRequestTicket): Boolean {
        if (pending?.first !== operation) return false
        pending = null
        return true
    }

    fun clear(empty: T) {
        pending = null
        confirmed = empty
    }
}
