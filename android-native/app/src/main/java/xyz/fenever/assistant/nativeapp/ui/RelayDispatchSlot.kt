package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import xyz.fenever.assistant.nativeapp.StreamRequestAttempt

/** Admission remains fail-closed. Only the visible, current conversation's
 * positively reconciled turn may relay its own unpaused queue. */
internal fun canRelay(normal: Boolean, sameSession: Boolean, foreground: Boolean,
                      paused: Boolean, busy: Boolean, hasItem: Boolean): Boolean =
    normal && sameSession && foreground && !paused && !busy && hasItem

/** Take the next exact queue claim before another main-dispatcher send event
 * can reserve the newly idle turn. Non-suspending action is intentional;
 * the already-owned preparation can perform network work after reservation. */
internal fun CoroutineScope.launchRelayHandoff(action: () -> Unit) =
    launch(start = CoroutineStart.UNDISPATCHED) {
        coroutineContext.ensureActive()
        action()
    }

/** Exact main-dispatcher claim. An accepted item must never be restored on an
 * unknown terminal; only positively unopened preflight may return it once. */
internal class RelayDispatch<T, O>(val item: T, val origin: O) {
    val requestAttempt = StreamRequestAttempt()
}
internal class RelayInterrupt<T, O>(val dispatch: RelayDispatch<T, O>, val turn: TurnTicket) {
    internal var taken = false
    internal var promoted = false
}

internal class RelayDispatchSlot<T, O> {
    var active: RelayDispatch<T, O>? = null
        private set
    var interrupt: RelayInterrupt<T, O>? = null
        private set
    private var accepted = false

    fun claim(item: T, origin: O): RelayDispatch<T, O>? {
        if (active != null) return null
        return RelayDispatch(item, origin).also { active = it; accepted = false }
    }
    fun current(dispatch: RelayDispatch<T, O>) = active === dispatch && !accepted
    fun accept(dispatch: RelayDispatch<T, O>): Boolean {
        if (!current(dispatch)) return false
        accepted = true
        return true
    }
    fun restoreUnaccepted(dispatch: RelayDispatch<T, O>): Boolean {
        if (!current(dispatch)) return false
        active = null
        return true
    }
    /** The earlier legacy paid marker is not proof that the HTTP request began.
     * Only the exact accepted claim's own one-shot wire guard may prove unsent. */
    fun restoreAcceptedBeforeNetwork(dispatch: RelayDispatch<T, O>): Boolean {
        if (active !== dispatch || !accepted || !dispatch.requestAttempt.sealUnsent()) return false
        active = null
        accepted = false
        return true
    }
    fun finish(dispatch: RelayDispatch<T, O>): Boolean {
        if (active !== dispatch || !accepted) return false
        active = null
        accepted = false
        return true
    }
    fun reserveInterrupt(item: T, origin: O, turn: TurnTicket): RelayInterrupt<T, O>? {
        if (interrupt != null) return null
        return RelayInterrupt(RelayDispatch(item, origin), turn).also { interrupt = it }
    }
    fun takeInterrupt(turn: TurnTicket): RelayInterrupt<T, O>? {
        val current = interrupt?.takeIf { it.turn == turn } ?: return null
        interrupt = null
        current.taken = true
        return current
    }
    fun promote(command: RelayInterrupt<T, O>): RelayDispatch<T, O>? {
        if (active != null || interrupt != null || !command.taken || command.promoted) return null
        command.promoted = true
        return command.dispatch.also { active = it; accepted = false }
    }
    fun clear() { active = null; interrupt = null; accepted = false }
}
