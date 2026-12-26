package xyz.fenever.assistant.nativeapp

import java.util.concurrent.atomic.AtomicReference

/** The paid-turn reservation is intentionally earlier than the wire boundary.
 * This per-intent guard records the latter without reopening any transmitted or
 * ambiguous request. Sealing is atomic with entry into the network interceptor. */
internal class StreamRequestAttempt {
    private enum class State { UNOPENED, MAY_HAVE_SENT, SEALED_UNSENT }
    private val state = AtomicReference(State.UNOPENED)

    /** Last network interceptor, before the HTTP request can be written. */
    fun enterNetwork(): Boolean =
        state.compareAndSet(State.UNOPENED, State.MAY_HAVE_SENT) || state.get() == State.MAY_HAVE_SENT

    /** A sealed, positively unopened intent can no longer reach the network. */
    fun sealUnsent(): Boolean = state.compareAndSet(State.UNOPENED, State.SEALED_UNSENT)
}
