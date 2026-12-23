package xyz.fenever.assistant.nativeapp.ui

/** An interrupt is a request to stop THIS visible run and send a queued item.
 * Global Stop may intentionally address an offscreen run, but choosing an item
 * in another session must never cancel that run. Check both authorities before
 * claiming/removing the queued item; neither a terminal guard nor restoring the
 * item later can undo an already issued cancellation. */
internal fun canReserveRelayInterrupt(turn: TurnTicket, current: TurnScope,
                                      runSessionId: String, runEpoch: Int,
                                      runIdentityCurrent: Boolean): Boolean =
    runIdentityCurrent && turn.scope == current &&
        runSessionId == current.sessionId && runEpoch == current.epoch

/** Synchronous, main-dispatcher decision for a released stream turn. The actual
 * send still passes through the host's normal scoped sendNow preflight; this
 * coordinator cannot acquire credentials, perform I/O, or start a second turn. */
internal sealed interface RelayTerminalAction {
    data object Automatic : RelayTerminalAction
    data object NoAction : RelayTerminalAction
    data object HistoryBlocked : RelayTerminalAction
    data object RetainedAfterSwitch : RelayTerminalAction
    data class Send(val claim: RelayDispatch<QueuedMsg, QueueOrigin>) : RelayTerminalAction
}

/** Promote only the matching reserved interrupt once, and only when the host
 * verifies terminal history and original account/session authority. If the
 * owner is still current but publication is unsafe, retain it in the ORIGINAL
 * paused queue. When the owner changed, do not publish even a retained item or
 * notice to the replacement host.
 */
internal fun resolveRelayTerminal(
    sid: String, epoch: Int, verifiedTerminal: Boolean, operation: TurnTicket,
    relayDispatch: RelayDispatchSlot<QueuedMsg, QueueOrigin>,
    relayQueue: RelayQueueBuckets<QueuedMsg>,
    identityAndHostCurrent: (QueueOrigin) -> Boolean,
    navigationCurrent: (QueueOrigin) -> Boolean,
    selectionMatches: (QueueOrigin) -> Boolean,
    historyWritesBlocked: () -> Boolean,
): RelayTerminalAction {
    val command = relayDispatch.takeInterrupt(operation) ?: return RelayTerminalAction.Automatic
    val claim = command.dispatch
    val origin = claim.origin
    if (identityAndHostCurrent(origin) &&
        origin.ticket.sessionId == sid && origin.ticket.epoch == epoch &&
        navigationCurrent(origin) && !historyWritesBlocked() && verifiedTerminal) {
        relayQueue.pause(origin.key)
        val promoted = relayDispatch.promote(command)
        if (promoted != null) return RelayTerminalAction.Send(promoted)
        relayQueue.retain(origin.key, claim.item)
        return RelayTerminalAction.NoAction
    }
    if (identityAndHostCurrent(origin)) {
        relayQueue.retain(origin.key, claim.item)
        return if (selectionMatches(origin) && historyWritesBlocked())
            RelayTerminalAction.HistoryBlocked else RelayTerminalAction.RetainedAfterSwitch
    }
    return RelayTerminalAction.NoAction
}
