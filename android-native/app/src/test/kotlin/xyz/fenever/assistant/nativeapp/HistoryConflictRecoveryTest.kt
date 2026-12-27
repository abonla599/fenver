package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.*

class HistoryConflictRecoveryTest {
    private val identity = RenewalIdentity("synthetic-owner", "https://fixture.invalid", 2)
    private fun resource(name: String) = checkNotNull(javaClass.getResource("/legacy/$name")).readText()
    private fun detail(body: String = resource("poll.json")) =
        Json { ignoreUnknownKeys = true }.decodeMessageMetadata(body).apply { historyRevision = resource("poll.rev") }
    private val sid = detail().session_id
    private val scope = TaskResultScope(identity.owner, sid)
    private val original = projectCanonicalHistory(detail(resource("open.json")).messages, scope)
    private val changed = detail(resource("poll.json").replace("legacy answer", "remote edit"))
    private val conflict = reconcileIdleHistory(original, original, changed, scope,
        detail(resource("open.json")).legacyWire) as MetadataReconciliation.Conflict
    private var state = SessionNavigationSnapshot(sid, 9, conflict.rows)
    private val navigation = SessionNavigation(identity.owner, identity.server, { state }, { state = it })
    private val ticket = navigation.capture()
    private val history = HistoryRevision<UiMsg>()
    private var locked = true
    private var current = true
    private var calls = 0

    private fun click(who: RenewalIdentity = identity, fetch: () -> SessionDetail = { changed }) = runBlocking {
        recoverHistoryConflict(navigation, ticket, who, history, { current && locked }, {
            calls++
            assertEquals(sid, it)
            assertSame(conflict.rows, state.messages)
            assertTrue(locked)
            fetch()
        }) { _, retry ->
            assertTrue(history.ready(identity, sid, 9, state.messages))
            assertNull(retry)
            locked = false
        }
    }

    @Test fun explicitClickAfterConflictPublishesOnlyVerifiedSessionOnce() {
        assertEquals(0, calls)
        assertEquals(SessionReadOutcome.Applied, click())
        assertFalse(locked)
        assertEquals(ticket, navigation.capture())
        assertEquals(changed.messages.map { it.content }, state.messages.map { it.content })
        assertNull(state.messages.first().createdAtMillis)
        assertNotNull(state.messages.last().taskResultId)
        assertEquals(SessionReadOutcome.Stale, click())
        assertEquals(1, calls)
    }

    @Test fun failedReadRetainsVisibleHistoryAndAllowsExplicitRetry() {
        assertTrue(click { error("offline") } is SessionReadOutcome.Failed)
        assertTrue(click { detail().apply { historyRevision = null } } is SessionReadOutcome.Failed)
        assertTrue(click { detail(resource("poll.json").replace("finished", "")) } is SessionReadOutcome.Failed)
        assertEquals(SessionReadOutcome.MismatchedSession, click {
            detail(resource("open.json").replace(sid, "wrong"))
        })
        assertTrue(locked)
        assertSame(conflict.rows, state.messages)
        assertFalse(history.ready(identity, sid, 9, state.messages))
        assertEquals(SessionReadOutcome.Applied, click())
    }

    @Test fun supersededReadNavigationAndHostGuardsDenyPublication() {
        assertEquals(SessionReadOutcome.Stale, click(identity.copy(owner = "other")))
        assertEquals(SessionReadOutcome.Stale, click(identity.copy(server = "https://other.invalid")))
        assertEquals(0, calls)
        assertEquals(SessionReadOutcome.Stale, click { history.beginRead(); changed })
        assertEquals(SessionReadOutcome.Stale, click { current = false; changed })
        assertSame(conflict.rows, state.messages)
        current = true
        assertEquals(SessionReadOutcome.Stale, click { navigation.beginRead(sid); changed })
        assertEquals(10, state.epoch)
        assertTrue(state.loading)
        assertTrue(locked)
    }
}
