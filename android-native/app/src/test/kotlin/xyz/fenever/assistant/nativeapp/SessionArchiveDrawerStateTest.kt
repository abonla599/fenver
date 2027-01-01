package xyz.fenever.assistant.nativeapp

import xyz.fenever.assistant.nativeapp.ui.*
import org.junit.Assert.*
import org.junit.Test

class SessionArchiveDrawerStateTest {
    private fun ready(tick: Int = 1): SessionArchiveDrawerState {
        val ticket = ArchiveReadTicket(tick)
        return SessionArchiveDrawerState().enter(tick).beginRead(ticket).finishRead(ticket, setOf("archived"))
    }

    @Test fun unknownOrLegacyCatalogueNeverHidesRows() {
        val t = ArchiveReadTicket(1)
        val state = SessionArchiveDrawerState().enter(1).beginRead(t).finishRead(t, null)
        assertNull(state.known(1))
        for (mode in listOf(true, false)) assertTrue(state.visible(1, "archived", false, mode))
        assertSame(state, state.beginMutation(1, ArchiveMutation("live", true)))
    }

    @Test fun confirmedCatalogueSeparatesViewsButSearchCrossesBoth() {
        val state = ready()
        assertTrue(state.visible(1, "live", false, false))
        assertFalse(state.visible(1, "archived", false, false))
        assertTrue(state.visible(1, "archived", false, true))
        assertFalse(state.visible(1, "live", false, true))
        for (mode in listOf(true, false)) {
            assertTrue(state.visible(1, "live", true, mode))
            assertTrue(state.visible(1, "archived", true, mode))
        }
    }

    @Test fun staleReadCannotHideCurrentDrawer() {
        val old = ArchiveReadTicket(1)
        val fresh = ArchiveReadTicket(2)
        val state = SessionArchiveDrawerState().enter(1).beginRead(old).enter(2).beginRead(fresh)
        assertSame(state, state.finishRead(old, setOf("live")))
        assertNull(state.known(2))
        assertEquals(setOf("archived"), state.finishRead(fresh, setOf("archived")).known(2))
    }

    @Test fun successfulOrUncertainMutationRequiresNewCatalogueAndNeverReplays() {
        val mutation = ArchiveMutation("live", true)
        val state = ready().beginMutation(1, mutation)
        assertSame(mutation, state.mutation)
        assertNull(state.known(1))
        assertSame(state, state.beginMutation(1, ArchiveMutation("other", true)))
        val reopened = state.enter(2)
        assertSame(mutation, reopened.mutation)
        assertTrue(reopened.visible(2, "live", false, false))
        val result = reopened.finishMutation(mutation)
        assertNull(result.known(2))
        assertNull(result.mutation)
        val ticket = ArchiveReadTicket(2)
        val verified = result.beginRead(ticket).finishRead(ticket, setOf("live", "archived"))
        assertFalse(verified.visible(2, "live", false, false))
    }

    @Test fun closingRetiresReadEvenBeforeNextOpeningTick() {
        val ticket = ArchiveReadTicket(1)
        val reading = SessionArchiveDrawerState().enter(1).beginRead(ticket)
        val closed = reading.leave()
        assertSame(closed, closed.finishRead(ticket, setOf("archived")))
        assertTrue(closed.visible(1, "archived", false, false))
        val intent = ArchiveMutation("live", true)
        val pending = ready().beginMutation(1, intent).leave()
        assertSame(intent, pending.mutation)
        assertNull(pending.finishMutation(intent).known(1))
    }

    @Test fun restoreRequiresConfirmedArchivedIdAndRejectsWrongOrStaleIntent() {
        val state = ready()
        assertSame(state, state.beginMutation(1, ArchiveMutation("live", false)))
        assertSame(state, state.beginMutation(2, ArchiveMutation("archived", false)))
        val restore = ArchiveMutation("archived", false)
        val inFlight = state.beginMutation(1, restore)
        assertSame(restore, inFlight.mutation)
        assertSame(inFlight, inFlight.finishMutation(ArchiveMutation("archived", false)))
        assertNull(inFlight.finishMutation(restore).known(1))
    }
}
