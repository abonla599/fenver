package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class SessionCatalogStateTest {
    private val identity = RenewalIdentity("owner", "https://one.invalid", 1)
    private var rows = listOf("a", "b")
    private val catalog = SessionCatalogState<String>(identity, true) { rows = it }
    private var selection = SessionNavigationSnapshot<String>("a", messages = listOf("old"))
    private val nav = SessionNavigation(identity.owner, identity.server, { selection }, { selection = it })
    private val stale = listOf(identity.copy(owner = "other"), identity.copy(server = "https://other.invalid"),
        identity.copy(generation = 2))

    @Test fun warmOnlyWhenOwnerAndOriginProven() {
        assertFalse(canWarmSessionSnapshot("owner", "", identity))
        assertFalse(canWarmSessionSnapshot("owner", "other", identity))
        assertFalse(canWarmSessionSnapshot("other", identity.server, identity))
        assertTrue(canWarmSessionSnapshot("owner", identity.server, identity.copy(generation = 2)))
    }
    @Test fun latestReadOnlyAndDispose() {
        val old = catalog.begin(identity)!!
        val fresh = catalog.begin(identity)!!
        assertFalse(catalog.publish(old, listOf("old"), identity))
        stale.forEach { assertFalse(catalog.publish(fresh, listOf("stale"), it)) }
        assertTrue(catalog.publish(fresh, listOf("fresh"), identity))
        assertEquals(listOf("fresh"), rows)
        assertFalse(catalog.publish(fresh, listOf("late"), identity))
        catalog.dispose()
        assertTrue(rows.isEmpty())
        assertFalse(catalog.provenFor(identity))
        assertNull(catalog.begin(identity))
    }
    @Test fun onlyOneConfirmedDeleteAndNoRemovalBeforeSuccess() {
        val ticket = catalog.prepareDelete("a", identity)!!
        assertTrue(catalog.claimDelete(ticket, identity))
        assertFalse(catalog.claimDelete(ticket, identity))
        assertNull(catalog.prepareDelete("b", identity))
        assertEquals(listOf("a","b"), rows)
        assertTrue(catalog.completeDelete(ticket, rows, identity) { it })
        assertEquals(listOf("b"), rows)
        assertFalse(catalog.completeDelete(ticket, rows, identity) { it })
    }
    @Test fun canceledOrReplacedDeleteCannotDispatch() {
        val canceled = catalog.prepareDelete("a", identity)!!
        catalog.cancelDelete(canceled)
        assertFalse(catalog.claimDelete(canceled, identity))
        val first = catalog.prepareDelete("a", identity)!!
        val second = catalog.prepareDelete("b", identity)!!
        assertFalse(catalog.claimDelete(first, identity))
        assertTrue(catalog.claimDelete(second, identity))
    }
    @Test fun staleDeleteCannotClaimPublishOrResetOtherSession() {
        val ticket = catalog.prepareDelete("a", identity)!!
        stale.forEach { assertFalse(catalog.claimDelete(ticket, it)) }
        assertTrue(catalog.claimDelete(ticket, identity))
        stale.forEach { assertFalse(catalog.completeDelete(ticket, rows, it) { id -> id }) }
        assertEquals(listOf("a","b"), rows)
        val intent = SessionDeleteIntent(ticket, nav.capture())
        assertTrue(intent.shouldResetSelection(nav, identity))
        nav.beginRead("b")
        assertFalse(intent.shouldResetSelection(nav, identity))
        nav.beginRead("a")
        assertFalse(intent.shouldResetSelection(nav, identity))
        catalog.dispose()
        assertFalse(catalog.completeDelete(ticket, rows, identity) { it })
    }
    @Test fun oldListCannotResurrectDeletedRow() {
        val read = catalog.begin(identity)!!
        val ticket = catalog.prepareDelete("a", identity)!!
        assertTrue(catalog.claimDelete(ticket, identity))
        assertTrue(catalog.completeDelete(ticket, rows, identity) { it })
        assertFalse(catalog.publish(read, listOf("a","b"), identity))
        assertEquals(listOf("b"), rows)
    }
    @Test fun unknownDeleteKeepsRowsAndCannotReplayTicket() {
        val ticket = catalog.prepareDelete("a", identity)!!
        assertTrue(catalog.claimDelete(ticket, identity))
        catalog.finishDelete(ticket)
        assertEquals(listOf("a","b"), rows)
        assertFalse(catalog.claimDelete(ticket, identity))
        assertNotNull(catalog.prepareDelete("a", identity))
    }
    @Test fun nonselectedDeleteCannotResetSelection() {
        val intent = SessionDeleteIntent(catalog.prepareDelete("b", identity)!!, nav.capture())
        assertFalse(intent.shouldResetSelection(nav, identity))
    }
    @Test fun oneCreationOnlyAndOldReleaseCannotClearNew() {
        val first = catalog.beginCreation(identity)!!
        assertTrue(catalog.creationBusy())
        assertNull(catalog.beginCreation(identity))
        catalog.finishCreation(first)
        assertFalse(catalog.creationBusy())
        val next = catalog.beginCreation(identity)!!
        catalog.finishCreation(first)
        assertTrue(catalog.creating(next, identity))
    }
    @Test fun knownCreatedRowSurvivesListFailureWithoutInventingFullProof() {
        var partial = emptyList<String>()
        val state = SessionCatalogState<String>(identity, false) { partial = it }
        val ticket = state.beginCreation(identity)!!
        assertTrue(state.recordCreated(ticket, partial, "new", identity) { it })
        val failed = state.begin(identity)!!
        state.finishCreation(ticket)
        assertEquals(listOf("new"), partial)
        assertFalse(state.provenFor(identity))
        assertTrue(state.current(failed, identity))
        val fresh = state.begin(identity)!!
        assertTrue(state.publish(fresh, listOf("new","old"), identity))
        assertTrue(state.provenFor(identity))
    }
    @Test fun confirmedCreatePreservesWarmRowsAndRejectsOlderList() {
        val read = catalog.begin(identity)!!
        val ticket = catalog.beginCreation(identity)!!
        assertTrue(catalog.recordCreated(ticket, rows, "new", identity) { it })
        assertFalse(catalog.publish(read, listOf("a","b"), identity))
        assertEquals(listOf("new","a","b"), rows)
        assertTrue(catalog.provenFor(identity))
    }
    @Test fun abandonedCreationCannotPublish() {
        val ticket = catalog.beginCreation(identity)!!
        catalog.finishCreation(ticket)
        assertFalse(catalog.recordCreated(ticket, rows, "unknown", identity) { it })
        assertEquals(listOf("a","b"), rows)
    }
    @Test fun staleCreationAndDisposedMountCannotPublish() {
        stale.forEach { assertNull(catalog.beginCreation(it)) }
        val ticket = catalog.beginCreation(identity)!!
        stale.forEach { assertFalse(catalog.recordCreated(ticket, rows, "new", it) { id -> id }) }
        assertEquals(listOf("a","b"), rows)
        catalog.dispose()
        assertFalse(catalog.recordCreated(ticket, rows, "new", identity) { it })
        assertNull(catalog.beginCreation(identity))
    }
    @Test fun blankCreatedIdDeniedAndRealIdDeduped() {
        val ticket = catalog.beginCreation(identity)!!
        assertFalse(catalog.recordCreated(ticket, rows, "", identity) { it })
        assertTrue(catalog.recordCreated(ticket, rows, "b", identity) { it })
        assertEquals(listOf("b","a"), rows)
    }
}
