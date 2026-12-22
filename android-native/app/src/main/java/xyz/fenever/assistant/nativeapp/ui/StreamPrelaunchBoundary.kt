package xyz.fenever.assistant.nativeapp.ui

/** Tracks only whether this exact local callback and transport-mark occurred.
 * The lifecycle still owns the reservation and release. Main dispatcher only. */
internal class StreamPrelaunchBoundary {
    var callbackEntered = false
        private set
    var started = false
        private set
    private var aborted = false
    fun invokeAccepted(callback: (() -> Unit)?) {
        if (callback != null) {
            callbackEntered = true
            callback()
        }
    }
    fun markStarted(mark: () -> Boolean): Boolean {
        if (started || aborted || !mark()) return false
        started = true
        return true
    }
    fun abortUnstarted(abort: () -> Boolean, cleanup: (Boolean) -> Unit): Boolean {
        if (started || aborted || !abort()) return false
        aborted = true
        cleanup(callbackEntered)
        return true
    }
}
