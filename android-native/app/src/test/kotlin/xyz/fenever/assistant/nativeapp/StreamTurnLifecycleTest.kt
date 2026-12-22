package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

/** Fake inputs only: no production model, HTTP, API, account, token, or clock. */
class StreamTurnLifecycleTest {
    private val identity = TurnIdentity("owner-a", "server-a", 1)
    private val a = TurnScope(identity, "session-a", 10)
    private val b = TurnScope(identity, "session-b", 11)

    private fun opened(controller: StreamTurnLifecycle, scope: TurnScope = a,
                       claim: TurnQueueClaim? = null): TurnTicket {
        val ticket = controller.reserve(scope, historyReady = true, foreground = true, claim = claim)!!
        assertTrue(controller.beginOpening(ticket, scope))
        return ticket
    }

    private fun proof(ticket: TurnTicket) = TurnHistoryProof(ticket, ticket.scope.sessionId, true)
    private fun finish(controller: StreamTurnLifecycle, ticket: TurnTicket, current: TurnScope = a,
                       verified: Boolean = true, foreground: Boolean = true,
                       paused: Boolean = false, queue: Boolean = true) =
        controller.finish(ticket, current, if (verified) proof(ticket) else null,
            foreground, paused, queue)!!

    @Test fun reserveBeforePreflightAndKeepBusyThroughCanonicalReconciliation() {
        val controller = StreamTurnLifecycle(identity)
        val first = controller.reserve(a, true, true)!!
        assertEquals(TurnPhase.PREPARING, controller.phase)
        assertNull(controller.reserve(a, true, true))
        assertNull(controller.reserve(b, true, true))
        assertTrue(controller.beginOpening(first, a))
        assertFalse(controller.beginOpening(first, a)) // Never second initial paid open.
        assertNull(controller.finish(first, a, proof(first), true, false, true))
        assertTrue(controller.signal(first, TurnSignal.Done("completed")))
        assertEquals(TurnPhase.RECONCILING, controller.phase)
        assertTrue(controller.busy)
        assertNull(controller.reserve(a, true, true))
        assertNull(controller.reserve(b, true, true))
        val plan = finish(controller, first)
        assertEquals(TurnOutcome.COMPLETED, plan.outcome)
        assertTrue(plan.automaticRelay)
        assertTrue(plan.mayPublishToCurrentSession)
        assertFalse(plan.historyLocked)
        assertFalse(controller.busy)
        val second = opened(controller)
        assertNotEquals(first.operation, second.operation)
        assertNull(controller.finish(first, a, proof(first), true, false, true))
        assertTrue(controller.busy) // Old finally cannot free new slot.
    }

    @Test fun unknownDisconnectNeverAuthorizesRetryRelayOrStopSuccess() {
        val controller = StreamTurnLifecycle(identity)
        val claim = TurnQueueClaim("queued", a)
        val ticket = opened(controller, claim = claim)
        assertTrue(controller.connectionEnded(ticket)) // Even no run id means unknown after open.
        val oldAssistantNotProof = TurnHistoryProof(ticket, a.sessionId, false)
        val plan = controller.finish(ticket, a, oldAssistantNotProof, true, false, true)!!
        assertEquals(TurnOutcome.HISTORY_REQUIRED, plan.outcome)
        assertEquals(QueueClaimResult.UNCONFIRMED_NO_REPLAY, plan.queue!!.result)
        assertTrue(plan.historyLocked)
        assertFalse(plan.automaticRelay)
        assertNull(controller.reserve(a, true, true))
        val reopened = a.copy(epoch = 12)
        assertTrue(controller.historyLocked(reopened))
        assertFalse(controller.resolveHistory(reopened, reopened, a.sessionId, false))
        assertFalse(controller.resolveHistory(reopened, b, a.sessionId, true))
        assertFalse(controller.resolveHistory(reopened, reopened, b.sessionId, true))
        assertTrue(controller.resolveHistory(reopened, reopened, a.sessionId, true))
        assertNotNull(controller.reserve(reopened, true, true)) // Explicit new action only.
    }

    @Test fun preflightFailureProvesUnsentAndRetainsOriginalQueueClaim() {
        val controller = StreamTurnLifecycle(identity)
        val claim = TurnQueueClaim("queue-head", a)
        val ticket = controller.reserve(a, true, true, claim)!!
        assertFalse(controller.beginOpening(ticket, b))
        assertTrue(controller.connectionEnded(ticket))
        val plan = finish(controller, ticket, current = b, verified = false)
        assertEquals(TurnOutcome.NOT_STARTED, plan.outcome)
        assertEquals(TurnQueueResolution(claim, QueueClaimResult.RETAIN_UNSENT_PAUSED), plan.queue)
        assertFalse(plan.historyLocked)
        assertFalse(plan.automaticRelay)
        assertFalse(plan.mayPublishToCurrentSession)
    }

    @Test fun emptyDraftCanBindOnlyOnceAndOnlyBeforeOpenAgainstSameScope() {
        val controller = StreamTurnLifecycle(identity)
        val draft = a.copy(sessionId = "")
        val ticket = controller.reserve(draft, true, true)!!
        assertFalse(controller.beginOpening(ticket, draft))
        assertNull(controller.bindCreatedSession(ticket, b, "created"))
        val rebound = controller.bindCreatedSession(ticket, draft, "created")!!
        assertEquals(ticket.operation, rebound.operation)
        assertEquals("created", rebound.scope.sessionId)
        assertFalse(controller.beginOpening(ticket, draft))
        assertNull(controller.bindCreatedSession(rebound, rebound.scope, "second"))
        assertTrue(controller.beginOpening(rebound, rebound.scope))
        assertFalse(controller.beginOpening(rebound, rebound.scope))
    }

    @Test fun stopAcknowledgementIsNotTerminalAndCancelledMarkerWaitsForDone() {
        val controller = StreamTurnLifecycle(identity)
        val ticket = opened(controller)
        assertTrue(controller.observeRun(ticket, "run-a"))
        val command = controller.requestStop(ticket, b)!! // orphan run can be stopped under same identity
        assertEquals("run-a", command.runId)
        assertNull(controller.requestStop(ticket, b)) // duplicate button tap
        assertEquals(StopReplyAction.AWAIT_SERVER_TERMINAL, controller.stopReply(command, true))
        assertEquals(StopReplyAction.IGNORE, controller.stopReply(command, false))
        assertTrue(controller.signal(ticket, TurnSignal.CancelledMarker))
        assertEquals(TurnPhase.OPENING_OR_STREAMING, controller.phase)
        assertTrue(controller.signal(ticket, TurnSignal.Done("cancelled")))
        val plan = finish(controller, ticket)
        assertEquals(TurnOutcome.SERVER_CANCELLED, plan.outcome)
        assertFalse(plan.automaticRelay)
        assertFalse(plan.historyLocked)
    }

    @Test fun lateStopFailureCannotCancelNewerRunAndLocalDetachIsUnknown() {
        val controller = StreamTurnLifecycle(identity)
        val older = opened(controller)
        controller.observeRun(older, "old-run")
        val oldCommand = controller.requestStop(older, a)!!
        controller.signal(older, TurnSignal.Done("completed")) // raced Stop
        val oldPlan = finish(controller, older)
        assertEquals(TurnOutcome.COMPLETED, oldPlan.outcome)
        assertFalse(oldPlan.automaticRelay) // user asked Stop regardless of race
        val newer = opened(controller)
        controller.observeRun(newer, "new-run")
        assertEquals(StopReplyAction.IGNORE, controller.stopReply(oldCommand, false))
        assertFalse(controller.signal(older, TurnSignal.Error))
        assertTrue(controller.busy)
        val newCommand = controller.requestStop(newer, a)!!
        assertEquals(StopReplyAction.DETACH_OWNED_CONNECTION, controller.stopReply(newCommand, false))
        controller.connectionEnded(newer)
        val plan = finish(controller, newer, verified = false)
        assertEquals(TurnOutcome.HISTORY_REQUIRED, plan.outcome)
        assertTrue(plan.historyLocked)
        assertFalse(plan.automaticRelay)
    }

    @Test fun noRunStopAndCannotResumeNeverInventTerminalSuccess() {
        val controller = StreamTurnLifecycle(identity)
        val first = opened(controller)
        assertNull(controller.requestStop(first, a)!!.runId)
        controller.connectionEnded(first)
        assertEquals(TurnOutcome.HISTORY_REQUIRED, finish(controller, first, verified = true).outcome)
        val next = opened(controller)
        controller.signal(next, TurnSignal.CannotResumeMarker)
        assertEquals(TurnPhase.OPENING_OR_STREAMING, controller.phase)
        controller.signal(next, TurnSignal.Done("cannot_resume"))
        assertEquals(TurnOutcome.HISTORY_REQUIRED, finish(controller, next, verified = false).outcome)
    }

    @Test fun legacyDoneIsExplicitTerminalButUnexpectedStatusAndPrematureEofAreNot() {
        val controller = StreamTurnLifecycle(identity)
        val old = opened(controller)
        controller.signal(old, TurnSignal.Done(""))
        assertEquals(TurnOutcome.COMPLETED, finish(controller, old).outcome)
        val stopped = opened(controller)
        controller.signal(stopped, TurnSignal.CancelledMarker)
        controller.signal(stopped, TurnSignal.Done(""))
        assertEquals(TurnOutcome.SERVER_CANCELLED, finish(controller, stopped).outcome)
        val ambiguous = opened(controller)
        controller.signal(ambiguous, TurnSignal.CancelledMarker)
        controller.connectionEnded(ambiguous)
        assertEquals(TurnOutcome.HISTORY_REQUIRED, finish(controller, ambiguous, verified = true).outcome)
        val invalid = opened(controller)
        controller.signal(invalid, TurnSignal.Done("unexpected"))
        assertEquals(TurnOutcome.HISTORY_REQUIRED, finish(controller, invalid, verified = false).outcome)
    }

    @Test fun relayRequiresSameScopeForegroundVerifiedUnpausedAndQueueItem() {
        data class Gates(val current: TurnScope, val verified: Boolean, val foreground: Boolean,
                         val paused: Boolean, val hasItem: Boolean)
        val cases = listOf(
            Gates(b, true, true, false, true),
            Gates(a.copy(epoch = 20), true, true, false, true),
            Gates(a, false, true, false, true),
            Gates(a, true, false, false, true),
            Gates(a, true, true, true, true),
            Gates(a, true, true, false, false),
        )
        for (g in cases) {
            val controller = StreamTurnLifecycle(identity)
            val ticket = opened(controller)
            controller.signal(ticket, TurnSignal.Done("completed"))
            assertFalse(finish(controller, ticket, g.current, g.verified, g.foreground, g.paused, g.hasItem).automaticRelay)
        }
    }

    @Test fun explicitInterruptIsNotLostOrAutomaticallySentAfterUnknownStop() {
        val controller = StreamTurnLifecycle(identity)
        val ticket = opened(controller)
        assertTrue(controller.requestInterrupt(ticket, a, "next"))
        assertFalse(controller.requestInterrupt(ticket, a, "other"))
        controller.requestStop(ticket, a)
        controller.connectionEnded(ticket)
        val unknown = finish(controller, ticket, verified = false)
        assertEquals(TurnInterruptResolution(TurnQueueClaim("next", a), InterruptResult.RETURN_ORIGINAL_PAUSED),
            unknown.interrupt)
        assertFalse(unknown.automaticRelay)
        assertTrue(controller.resolveHistory(a, a, a.sessionId, true))
        val second = opened(controller)
        assertTrue(controller.requestInterrupt(second, a, "next"))
        controller.requestStop(second, a)
        controller.signal(second, TurnSignal.Done("cancelled"))
        val stopped = finish(controller, second, paused = true)
        assertEquals(InterruptResult.SEND_EXPLICIT, stopped.interrupt!!.result)
        assertFalse(stopped.automaticRelay)
    }

    @Test fun explicitNewInterruptAfterStopDoesNotIssueAnotherCancelOrReplayActiveClaim() {
        val controller = StreamTurnLifecycle(identity)
        val ticket = opened(controller, claim = TurnQueueClaim("already-dispatched", a))
        controller.observeRun(ticket, "run-a")
        assertNotNull(controller.requestStop(ticket, a))
        assertFalse(controller.requestInterrupt(ticket, a, "already-dispatched"))
        assertTrue(controller.requestInterrupt(ticket, a, "another-item"))
        assertNull(controller.requestStop(ticket, a))
        controller.signal(ticket, TurnSignal.Done("cancelled"))
        val plan = finish(controller, ticket)
        assertEquals(QueueClaimResult.CONSUMED_CONFIRMED, plan.queue!!.result)
        assertEquals("another-item", plan.interrupt!!.claim.itemId)
        assertEquals(InterruptResult.SEND_EXPLICIT, plan.interrupt!!.result)
    }

    @Test fun authenticatedHistoryProofMustMatchOperationAndSession() {
        val controller = StreamTurnLifecycle(identity)
        val ticket = opened(controller)
        controller.signal(ticket, TurnSignal.Error)
        val wrong = proof(ticket).copy(returnedSessionId = b.sessionId)
        val plan = controller.finish(ticket, a, wrong, true, false, true)!!
        assertEquals(TurnOutcome.SERVER_ERROR, plan.outcome)
        assertTrue(plan.historyLocked)
        assertFalse(plan.automaticRelay)
        assertTrue(controller.resolveHistory(a, a, a.sessionId, true))
        val newer = opened(controller)
        controller.signal(newer, TurnSignal.Done("completed"))
        val stale = controller.finish(newer, a, proof(ticket), true, false, true)!!
        assertTrue(stale.historyLocked)
        assertFalse(stale.automaticRelay)
    }

    @Test fun identityServerHostAndEpochChangesRejectOldCallbacks() {
        val controller = StreamTurnLifecycle(identity)
        val ticket = opened(controller)
        assertFalse(controller.canPublish(ticket, b))
        assertFalse(controller.canPublish(ticket, a.copy(epoch = 11)))
        for (other in listOf(identity.copy(owner = "other"), identity.copy(server = "other"),
                              identity.copy(hostGeneration = 2))) {
            val scope = a.copy(identity = other)
            assertFalse(controller.canPublish(ticket, scope))
            assertNull(controller.requestStop(ticket, scope))
        }
        controller.dispose()
        assertFalse(controller.signal(ticket, TurnSignal.Done("completed")))
        assertFalse(controller.observeRun(ticket, "late"))
        assertNull(controller.reserve(a, true, true))
        val fresh = StreamTurnLifecycle(identity.copy(hostGeneration = 2))
        val newScope = a.copy(identity = identity.copy(hostGeneration = 2))
        val newTicket = opened(fresh, newScope)
        assertFalse(fresh.signal(ticket, TurnSignal.Error))
        assertTrue(fresh.canPublish(newTicket, newScope))
    }
}

class StreamTerminalEvidenceTest {
    @org.junit.Test fun onlyExplicitDoneOrErrorIsTerminal() {
        fun classify(status: String?, cancelled: Boolean = false, cannot: Boolean = false, error: Boolean = false) =
            classifyStreamTerminal(status, cancelled, cannot, error)
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify(null))
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify(null, cancelled = true))
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify(null, cannot = true))
        org.junit.Assert.assertEquals(TurnOutcome.COMPLETED, classify(""))
        org.junit.Assert.assertEquals(TurnOutcome.COMPLETED, classify("completed"))
        org.junit.Assert.assertEquals(TurnOutcome.SERVER_CANCELLED, classify("cancelled"))
        org.junit.Assert.assertEquals(TurnOutcome.SERVER_CANCELLED, classify("", cancelled = true))
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify("completed", cancelled = true))
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify("completed", cannot = true))
        org.junit.Assert.assertEquals(TurnOutcome.SERVER_ERROR, classify(null, error = true))
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify("completed", error = true))
        org.junit.Assert.assertEquals(TurnOutcome.HISTORY_REQUIRED, classify("surprise"))
    }

    @org.junit.Test fun errorWithoutDoneCannotAuthorizeHistoryOverwriteOrRelay() {
        val outcome = classifyStreamTerminal(null, false, false, true)
        org.junit.Assert.assertEquals(TurnOutcome.SERVER_ERROR, outcome)
        // The producer may already have a canonical assistant row, e.g. failure
        // after add_message but before emit(done); error never authorizes a PUT.
        val canonical = mutableListOf("previous assistant", "persisted new assistant")
        if (!requiresCanonicalHistory(outcome)) {
            canonical.clear()
            canonical.add("local transient error")
        }
        org.junit.Assert.assertEquals(listOf("previous assistant", "persisted new assistant"), canonical)
        org.junit.Assert.assertFalse(requiresCanonicalHistory(TurnOutcome.COMPLETED))
        org.junit.Assert.assertFalse(requiresCanonicalHistory(TurnOutcome.SERVER_CANCELLED))
        org.junit.Assert.assertTrue(requiresCanonicalHistory(TurnOutcome.HISTORY_REQUIRED))
    }
}
