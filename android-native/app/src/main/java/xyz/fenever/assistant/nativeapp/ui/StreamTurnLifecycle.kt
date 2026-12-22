package xyz.fenever.assistant.nativeapp.ui

/**
 * One chat shell's main-dispatcher turn authority. No Android, Compose, API, token,
 * message body or attachments live here. The eventual owner must retain each
 * immutable composer/queue payload alongside its ticket, and execute commands
 * only against that ticket's captured credential scope.
 *
 * This is the first independently testable stage-4 component; ChatUi wiring is
 * deliberately separate. Do not instantiate a second authority alongside the
 * existing busy/queue gates in production.
 */
internal data class TurnIdentity(val owner: String, val server: String, val hostGeneration: Long)
internal data class TurnScope(val identity: TurnIdentity, val sessionId: String, val epoch: Int)
internal data class TurnTicket internal constructor(val scope: TurnScope, val operation: Long)

internal enum class TurnPhase { PREPARING, OPENING_OR_STREAMING, RECONCILING }
internal enum class TurnOutcome { NOT_STARTED, COMPLETED, SERVER_CANCELLED, SERVER_ERROR, HISTORY_REQUIRED }

/** Immutable click-time content. Copy the attachment list; future composer edits
 * cannot change the payload. Attachment objects and reply refs are value types. */
internal data class OutgoingIntent<A> private constructor(
    val text: String, val attachments: List<A>, val replyRef: String?,
) {
    companion object {
        fun <A> capture(text: String, attachments: List<A>, replyRef: String?) =
            OutgoingIntent(text, attachments.toList(), replyRef)
    }
}

private val mountedTurnGeneration = java.util.concurrent.atomic.AtomicLong()
internal fun newTurnIdentity(owner: String, server: String) =
    TurnIdentity(owner, server, mountedTurnGeneration.incrementAndGet())

/** Only backend SSE signals (see Api.ChatEvent and core/stream_runs.py). */
internal sealed interface TurnSignal {
    data object CancelledMarker : TurnSignal
    data object CannotResumeMarker : TurnSignal
    data class Done(val status: String) : TurnSignal
    data object Error : TurnSignal
}

/** Stop is a user intent, not proof that the server actually stopped. */
internal data class TurnStopCommand(val ticket: TurnTicket, val runId: String?)
internal enum class StopReplyAction { IGNORE, AWAIT_SERVER_TERMINAL, DETACH_OWNED_CONNECTION }

internal data class TurnQueueClaim(val itemId: String, val origin: TurnScope)
internal enum class QueueClaimResult { RETAIN_UNSENT_PAUSED, CONSUMED_CONFIRMED, UNCONFIRMED_NO_REPLAY }
internal data class TurnQueueResolution(val claim: TurnQueueClaim, val result: QueueClaimResult)
internal enum class InterruptResult { SEND_EXPLICIT, RETURN_ORIGINAL_PAUSED }
internal data class TurnInterruptResolution(val claim: TurnQueueClaim, val result: InterruptResult)

/**
 * The caller must only supply verified=true if an authenticated canonical history
 * result has been matched to THIS turn. A successful GET containing an earlier
 * assistant message is not evidence that a disconnected run settled.
 */
internal data class TurnHistoryProof(
    val ticket: TurnTicket, val returnedSessionId: String, val verifiedThisTurn: Boolean,
)

/** A missing Done is not a legacy Done with empty status. Markers alone are not
 * proof of settlement. Contradictory terminal evidence fails closed. */
internal fun classifyStreamTerminal(doneStatus: String?, sawCancelled: Boolean,
                                    sawCannotResume: Boolean, serverError: Boolean): TurnOutcome = when {
    sawCannotResume || doneStatus == "cannot_resume" -> TurnOutcome.HISTORY_REQUIRED
    serverError -> if (doneStatus == null && !sawCancelled) TurnOutcome.SERVER_ERROR else TurnOutcome.HISTORY_REQUIRED
    doneStatus == null -> TurnOutcome.HISTORY_REQUIRED
    doneStatus == "cancelled" || (doneStatus.isEmpty() && sawCancelled) -> TurnOutcome.SERVER_CANCELLED
    (doneStatus == "completed" || doneStatus.isEmpty()) && !sawCancelled -> TurnOutcome.COMPLETED
    else -> TurnOutcome.HISTORY_REQUIRED
}

/** Error only proves the stream reported failure, not what was persisted. The
 * producer can save an assistant message before emitting an error instead of
 * Done. Never overwrite canonical history or authorize relay on that evidence. */
internal fun requiresCanonicalHistory(outcome: TurnOutcome): Boolean =
    outcome == TurnOutcome.HISTORY_REQUIRED || outcome == TurnOutcome.SERVER_ERROR

internal data class TurnCompletion(
    val outcome: TurnOutcome,
    val mayPublishToCurrentSession: Boolean,
    val historyLocked: Boolean,
    val automaticRelay: Boolean,
    val queue: TurnQueueResolution?,
    val interrupt: TurnInterruptResolution?,
)

internal class StreamTurnLifecycle(private val identity: TurnIdentity,
                                   private val phaseChanged: (TurnPhase?) -> Unit = {}) {
    private class Turn(
        var ticket: TurnTicket,
        val claim: TurnQueueClaim?,
    ) {
        var phase = TurnPhase.PREPARING
        var legacyStarted = false
        var runId: String? = null
        var requestedStop = false
        var stopAwaitingReply = false
        var sawCancelled = false
        var sawCannotResume = false
        var outcome: TurnOutcome? = null
        var interrupt: TurnQueueClaim? = null
    }

    private var mounted = true
    private var nextOperation = 0L
    private var active: Turn? = null
    // Locks are session-scoped across navigation epochs, but never across identities.
    private val blockedHistory = mutableSetOf<String>()

    val busy: Boolean get() = active != null
    val phase: TurnPhase? get() = active?.phase
    val activeTicket: TurnTicket? get() = active?.ticket

    private fun validIdentity(scope: TurnScope): Boolean =
        mounted && scope.identity == identity && identity.owner.isNotBlank() && identity.server.isNotBlank()

    private fun owned(ticket: TurnTicket): Turn? =
        active?.takeIf { mounted && it.ticket == ticket }

    fun canPublish(ticket: TurnTicket, current: TurnScope): Boolean =
        owned(ticket) != null && validIdentity(current) && ticket.scope == current

    fun historyLocked(scope: TurnScope): Boolean =
        !validIdentity(scope) || scope.sessionId in blockedHistory

    /**
     * Reserve synchronously BEFORE model-list/session-create/attachment work suspends.
     * Busy means preparing OR streaming OR reconciling. A second caller keeps its
     * own composer draft, or queues an immutable item; it cannot reserve again.
     * No dequeue/network side effect is performed by this class.
     */
    fun reserve(scope: TurnScope, historyReady: Boolean, foreground: Boolean,
                claim: TurnQueueClaim? = null): TurnTicket? {
        if (!validIdentity(scope) || active != null || !historyReady || !foreground ||
            historyLocked(scope) || (claim != null && (claim.origin != scope || claim.itemId.isBlank()))) return null
        val ticket = TurnTicket(scope, ++nextOperation)
        active = Turn(ticket, claim)
        phaseChanged(TurnPhase.PREPARING)
        return ticket
    }

    /** Empty draft may become one newly created session, but only if the old
     * draft coordinate is still current. Never silently reinterpret an existing
     * non-empty session as a new one. Caller applies navigation and replaces the
     * old ticket atomically, without suspension. */
    fun bindCreatedSession(ticket: TurnTicket, current: TurnScope, createdSessionId: String): TurnTicket? {
        val turn = owned(ticket) ?: return null
        if (turn.phase != TurnPhase.PREPARING || !canPublish(ticket, current) ||
            ticket.scope.sessionId.isNotEmpty() || createdSessionId.isBlank() ||
            createdSessionId in blockedHistory) return null
        val rebound = ticket.copy(scope = current.copy(sessionId = createdSessionId))
        turn.ticket = rebound
        return rebound
    }

    /**
     * Stage 4A bridge: preparation is now wired into ChatUi, but legacy stream/stop/
     * reconciliation ownership remains in that host. The caller must atomically
     * set its legacy stream busy gate and consume this one-shot preparation ticket
     * with no suspension between them. Do not use beginOpening/finish in parallel.
     */
    fun handoffPreparation(ticket: TurnTicket, current: TurnScope): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.PREPARING || !canPublish(ticket, current) ||
            ticket.scope.sessionId.isBlank() || historyLocked(current)) return false
        active = null
        phaseChanged(null)
        return true
    }

    /** A whole-history PUT under this preparation did not settle locally.
     * Keep only the original session locked across navigation epochs. */
    fun lockHistoryAfterMutation(ticket: TurnTicket): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.PREPARING || ticket.scope.sessionId.isBlank()) return false
        blockedHistory.add(ticket.scope.sessionId)
        return true
    }

    /** Only release a held preflight, never a newer or potentially paid turn. */
    fun abandonPreparation(ticket: TurnTicket): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.PREPARING) return false
        active = null
        phaseChanged(null)
        return true
    }

    /** Claim the single potentially paid POST. Call immediately before the first
     * open, after all preflight and full credential validation. Never call this
     * to retry; cursor-only replay is the transport's separate responsibility. */
    fun beginOpening(ticket: TurnTicket, current: TurnScope): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.PREPARING || !canPublish(ticket, current) ||
            ticket.scope.sessionId.isBlank() || historyLocked(current)) return false
        turn.phase = TurnPhase.OPENING_OR_STREAMING
        phaseChanged(turn.phase)
        return true
    }

    /** Legacy runtime remains the sole terminal policy. Keep its exact ticket
     * through reconciliation, and prove transport never opened before release. */
    fun markLegacyTransportStarted(ticket: TurnTicket, accept: () -> Boolean = { true }): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING || turn.legacyStarted || turn.outcome != null) return false
        if (!accept()) return false
        turn.legacyStarted = true
        return true
    }

    fun abortOpeningBeforeTransport(ticket: TurnTicket): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING || turn.legacyStarted || turn.outcome != null) return false
        active = null
        phaseChanged(null)
        return true
    }

    fun enterLegacyReconciliation(ticket: TurnTicket): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING || !turn.legacyStarted || turn.outcome != null) return false
        turn.phase = TurnPhase.RECONCILING
        phaseChanged(turn.phase)
        return true
    }

    fun releaseAfterLegacyReconciliation(ticket: TurnTicket): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.RECONCILING || !turn.legacyStarted || turn.outcome != null) return false
        active = null
        phaseChanged(null)
        return true
    }

    fun observeRun(ticket: TurnTicket, runId: String): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING || runId.isBlank()) return false
        if (turn.runId != null && turn.runId != runId) {
            reconcile(turn, TurnOutcome.HISTORY_REQUIRED)
            return false
        }
        turn.runId = runId
        return true
    }

    /**
     * Stop may address the single owned live run even after navigation to a
     * different session, matching the existing global Stop semantics. It must
     * never address another identity or an operation which already ended.
     *
     * If no run id exists, only the captured local connection can be detached;
     * this does NOT mean successful server cancellation.
     */
    fun requestStop(ticket: TurnTicket, current: TurnScope): TurnStopCommand? {
        val turn = owned(ticket) ?: return null
        if (!validIdentity(current) || turn.phase != TurnPhase.OPENING_OR_STREAMING ||
            turn.requestedStop) return null
        turn.requestedStop = true
        turn.stopAwaitingReply = turn.runId != null
        return TurnStopCommand(ticket, turn.runId)
    }

    /** A delayed failure only authorizes detaching THAT old owned job. Never
     * assign a global stop flag or cancel the latest job from this callback. */
    fun stopReply(command: TurnStopCommand, accepted: Boolean): StopReplyAction {
        val turn = owned(command.ticket) ?: return StopReplyAction.IGNORE
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING || !turn.stopAwaitingReply ||
            command.runId == null || command.runId != turn.runId) return StopReplyAction.IGNORE
        turn.stopAwaitingReply = false
        return if (accepted) StopReplyAction.AWAIT_SERVER_TERMINAL
        else StopReplyAction.DETACH_OWNED_CONNECTION
    }

    /** Explicit "send this now" intent, owned by the running turn and original
     * queue bucket. A second pending interrupt is refused; leave it in queue. */
    fun requestInterrupt(ticket: TurnTicket, current: TurnScope, itemId: String): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING || !canPublish(ticket, current) ||
            itemId.isBlank() || turn.interrupt != null || itemId == turn.claim?.itemId) return false
        turn.interrupt = TurnQueueClaim(itemId, current)
        return true
    }

    /** Marker frames are not terminal. Only Done/Error or transport closure can
     * end the stream. Absent status is supported for a legacy Done event only. */
    fun signal(ticket: TurnTicket, signal: TurnSignal): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase != TurnPhase.OPENING_OR_STREAMING) return false
        when (signal) {
            TurnSignal.CancelledMarker -> turn.sawCancelled = true
            TurnSignal.CannotResumeMarker -> turn.sawCannotResume = true
            TurnSignal.Error -> reconcile(turn,
                if (turn.sawCannotResume || turn.sawCancelled) TurnOutcome.HISTORY_REQUIRED else TurnOutcome.SERVER_ERROR)
            is TurnSignal.Done -> {
                val outcome = classifyStreamTerminal(signal.status, turn.sawCancelled, turn.sawCannotResume, false)
                reconcile(turn, outcome)
            }
        }
        return true
    }

    /**
     * EOF, lost connection, local Cancel, no-cursor ambiguity and exhausted
     * transport replay are all unknown once a paid open may have been attempted.
     * A preflight exit, by contrast, proves this component never authorized a POST.
     */
    fun connectionEnded(ticket: TurnTicket): Boolean {
        val turn = owned(ticket) ?: return false
        if (turn.phase == TurnPhase.RECONCILING) return false
        reconcile(turn, if (turn.phase == TurnPhase.PREPARING) TurnOutcome.NOT_STARTED else TurnOutcome.HISTORY_REQUIRED)
        return true
    }

    private fun reconcile(turn: Turn, outcome: TurnOutcome) {
        turn.phase = TurnPhase.RECONCILING
        turn.outcome = outcome
        phaseChanged(turn.phase)
        turn.stopAwaitingReply = false
        if (outcome != TurnOutcome.NOT_STARTED) blockedHistory.add(turn.ticket.scope.sessionId)
    }

    /**
     * Release only after canonical read / metadata reconciliation actually
     * settled, or the owner explicitly records it as unverified. Never use
     * whole-history replacement to resolve uncertainty. The read should be
     * ticket-scoped even when this turn's original session is no longer visible.
     */
    fun finish(ticket: TurnTicket, current: TurnScope, proof: TurnHistoryProof?,
               foreground: Boolean, queuePaused: Boolean, hasQueueItem: Boolean): TurnCompletion? {
        val turn = owned(ticket) ?: return null
        if (turn.phase != TurnPhase.RECONCILING) return null
        val outcome = turn.outcome ?: return null
        val currentSession = canPublish(ticket, current)
        val verified = outcome != TurnOutcome.NOT_STARTED && proof?.ticket == ticket &&
            proof.returnedSessionId == ticket.scope.sessionId && proof.verifiedThisTurn
        if (verified) blockedHistory.remove(ticket.scope.sessionId)

        val knownFinal = outcome == TurnOutcome.COMPLETED || outcome == TurnOutcome.SERVER_CANCELLED ||
            outcome == TurnOutcome.SERVER_ERROR
        // User Stop pauses ordinary relay even if the server raced to completed.
        // A confirmed explicit interrupt can bypass pause, but not unknown outcome,
        // unverified history, background, or a different session.
        val relay = currentSession && foreground && verified && outcome == TurnOutcome.COMPLETED &&
            !turn.requestedStop && !queuePaused && hasQueueItem && turn.interrupt == null
        val interrupt = turn.interrupt?.let {
            TurnInterruptResolution(it, if (currentSession && foreground && verified && knownFinal)
                InterruptResult.SEND_EXPLICIT else InterruptResult.RETURN_ORIGINAL_PAUSED)
        }
        val queue = turn.claim?.let {
            TurnQueueResolution(it, when {
                outcome == TurnOutcome.NOT_STARTED -> QueueClaimResult.RETAIN_UNSENT_PAUSED
                verified && (outcome == TurnOutcome.COMPLETED || outcome == TurnOutcome.SERVER_CANCELLED) ->
                    QueueClaimResult.CONSUMED_CONFIRMED
                // The owner may keep a separate unconfirmed receipt/draft, but must
                // never reinsert it as an automatically dispatchable queue item.
                else -> QueueClaimResult.UNCONFIRMED_NO_REPLAY
            })
        }
        active = null // No future old callback can release a newer reservation.
        phaseChanged(null)
        return TurnCompletion(outcome, currentSession, ticket.scope.sessionId in blockedHistory,
            relay, queue, interrupt)
    }

    /** Explicit, current authoritative recovery, not simply "GET returned 200".
     * Caller must prove the uncertain turn is settled; a stale read cannot unlock. */
    fun resolveHistory(scope: TurnScope, current: TurnScope, returnedSession: String,
                       verifiedSettled: Boolean): Boolean {
        if (!validIdentity(scope) || scope != current || returnedSession != scope.sessionId ||
            !verifiedSettled || active != null) return false
        return blockedHistory.remove(scope.sessionId)
    }

    /** The mounted shell owns all publication. Disposing loses local state only;
     * never turn navigation/disposal into a server stop or a paid retry. */
    fun dispose() {
        mounted = false
        active = null
        phaseChanged(null)
        blockedHistory.clear()
    }
}
