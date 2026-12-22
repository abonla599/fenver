package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class HistoryMutationReservationTest {
    private val identity = newTurnIdentity("owner", "https://one.invalid")
    private val a = TurnScope(identity, "a", 1)
    private val b = a.copy(sessionId = "b", epoch = 2)
    private val reopened = a.copy(epoch = 3)
    private val state = StreamTurnLifecycle(identity)
    private fun reserve(scope: TurnScope = a) = state.reserve(scope, historyReady = true, foreground = true)

    @Test fun editDeleteRegenAndSendCannotReserveDuringWholeHistoryWrite() {
        val edit = reserve()!!
        assertEquals(TurnPhase.PREPARING, state.phase)
        repeat(3) { assertNull(reserve()) }
        assertNull(reserve(b))
        assertTrue(state.abandonPreparation(edit))
        assertNotNull(reserve(b))
    }
    @Test fun confirmedEditHandsSameReservationToOnePaidOpening() {
        val edit = reserve()!!
        assertTrue(state.canPublish(edit,a))
        assertTrue(state.beginOpening(edit,a))
        assertTrue(state.markLegacyTransportStarted(edit))
        assertFalse(state.markLegacyTransportStarted(edit))
        assertFalse(state.abandonPreparation(edit))
        assertNull(reserve())
        assertTrue(state.enterLegacyReconciliation(edit))
        assertTrue(state.releaseAfterLegacyReconciliation(edit))
        assertNotNull(reserve())
    }
    @Test fun unknownPutLocksOnlyOriginalAcrossReopen() {
        val delete = reserve()!!
        assertTrue(state.lockHistoryAfterMutation(delete))
        assertTrue(state.historyLocked(reopened))
        assertFalse(state.historyLocked(b))
        assertFalse(state.resolveHistory(reopened,reopened,"a",true))
        assertTrue(state.abandonPreparation(delete))
        assertNull(reserve(reopened))
        assertFalse(state.resolveHistory(reopened,reopened,"b",true))
        assertFalse(state.resolveHistory(reopened,reopened,"a",false))
        assertTrue(state.resolveHistory(reopened,reopened,"a",true))
        assertNotNull(reserve(reopened))
    }
    @Test fun oldTicketCannotLockOrReleaseNewOperation() {
        val old = reserve()!!
        assertTrue(state.abandonPreparation(old))
        val next = reserve(b)!!
        assertFalse(state.lockHistoryAfterMutation(old))
        assertFalse(state.abandonPreparation(old))
        assertFalse(state.historyLocked(a))
        assertFalse(state.historyLocked(b))
        assertTrue(state.canPublish(next,b))
    }
    @Test fun staleEpochCannotPublishEvenSameSession() {
        val old = reserve()!!
        assertFalse(state.canPublish(old,b))
        assertFalse(state.canPublish(old,reopened))
        assertTrue(state.lockHistoryAfterMutation(old))
        assertTrue(state.abandonPreparation(old))
        assertTrue(state.historyLocked(reopened))
        assertNotNull(reserve(b))
    }
    @Test fun knownUnopenedEditDoesNotConsumePaidOrHistoryLock() {
        val edit = reserve()!!
        assertTrue(state.beginOpening(edit,a))
        assertTrue(state.abortOpeningBeforeTransport(edit))
        assertFalse(state.historyLocked(a))
        assertFalse(state.markLegacyTransportStarted(edit))
        assertNotNull(reserve())
    }
}
