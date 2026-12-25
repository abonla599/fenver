package xyz.fenever.assistant.nativeapp.ui

/** The foreground conversation still has exactly one streaming/reconciliation
 * slot. Real background tasks neither occupy this lane nor control its Stop.
 * A queued manual intent is not a simultaneous model invocation. */
internal enum class ComposerSendLane { DIRECT, ENQUEUE, ENQUEUE_PAUSED, BLOCKED }

internal fun composerSendLane(
    draftReady: Boolean,
    current: Boolean,
    historyReady: Boolean,
    preparing: Boolean,
    awaitingReplySync: Boolean,
    busy: Boolean,
    streamVisible: Boolean,
    quoted: Boolean,
    namedSession: Boolean,
    sameActiveScope: Boolean,
): ComposerSendLane = when {
    !draftReady || !current || !historyReady || preparing || awaitingReplySync -> ComposerSendLane.BLOCKED
    !busy && !streamVisible -> ComposerSendLane.DIRECT
    !busy || quoted || !namedSession -> ComposerSendLane.BLOCKED
    sameActiveScope -> ComposerSendLane.ENQUEUE
    else -> ComposerSendLane.ENQUEUE_PAUSED
}

/** Only the exact visible foreground turn may expose a Stop action. In
 * particular, a different conversation's run or reconciliation does not own it. */
internal fun composerOwnsStop(
    ticket: TurnTicket?,
    phase: TurnPhase?,
    selected: TurnScope,
): Boolean = phase == TurnPhase.OPENING_OR_STREAMING && ticket?.scope == selected
