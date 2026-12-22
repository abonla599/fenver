package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CancellationException
import kotlin.coroutines.*
import org.junit.Assert.*
import org.junit.Test

/** Deferred fake repository: complete requests in arbitrary order, without a
 * device, network, real credentials, sleeps, or paid operations. */
class SessionNavigationTest {
    private class Fixture {
        var state = SessionNavigationSnapshot("initial", messages = listOf("old"))
        val navigation = SessionNavigation("owner", "server", { state }, { state = it })
        var identity = true
        val pending = mutableMapOf<SessionReadTicket, Continuation<SessionReadResult<String>>>()
        val outcomes = mutableMapOf<SessionReadTicket, Result<SessionReadOutcome>>()
        val repository = SessionReadRepository<String> { ticket ->
            suspendCoroutine { pending[ticket] = it }
        }

        fun begin(id: String): SessionReadTicket {
            val ticket = navigation.beginRead(id)
            val work: suspend () -> SessionReadOutcome = {
                navigation.load(ticket, repository) { identity }
            }
            work.startCoroutine(object : Continuation<SessionReadOutcome> {
                override val context: CoroutineContext = EmptyCoroutineContext
                override fun resumeWith(result: Result<SessionReadOutcome>) {
                    outcomes[ticket] = result
                }
            })
            return ticket
        }

        fun answer(ticket: SessionReadTicket, id: String, text: String) =
            pending.remove(ticket)!!.resume(SessionReadResult(id, listOf(text)))

        fun fail(ticket: SessionReadTicket, e: Exception) =
            pending.remove(ticket)!!.resumeWithException(e)
    }

    @Test fun selectingClearsOldRowsAndBlocksWritesUntilMatchingRead() {
        val f = Fixture()
        val a = f.begin("A")
        assertEquals("A", f.state.sessionId)
        assertTrue(f.state.messages.isEmpty())
        assertTrue(f.state.loading)
        assertEquals("A" to a.epoch, f.state.historyAwaitingLoad)
        f.answer(a, "A", "canonical")
        assertEquals(listOf("canonical"), f.state.messages)
        assertFalse(f.state.loading)
        assertNull(f.state.historyAwaitingLoad)
        assertEquals(SessionReadOutcome.Applied, f.outcomes[a]!!.getOrThrow())
    }

    @Test fun delayedSuccessAndFailureNeverPublishOverNewerSelection() {
        val f = Fixture()
        val first = f.begin("A")
        val middle = f.begin("B")
        val last = f.begin("A")
        f.answer(last, "A", "new A")
        val newest = f.state
        f.answer(first, "A", "old A")
        f.fail(middle, IllegalStateException("old B"))
        assertEquals(newest, f.state)
        assertEquals(SessionReadOutcome.Stale, f.outcomes[first]!!.getOrThrow())
        assertEquals(SessionReadOutcome.Stale, f.outcomes[middle]!!.getOrThrow())
    }

    @Test fun transportFailureOrWrongSessionNeverUnlocksHistory() {
        val f = Fixture()
        val a = f.begin("A")
        f.answer(a, "B", "wrong session")
        assertTrue(f.state.messages.isEmpty())
        assertFalse(f.state.loading)
        assertEquals("A" to a.epoch, f.state.historyAwaitingLoad)
        assertEquals(SessionReadOutcome.MismatchedSession, f.outcomes[a]!!.getOrThrow())
        val retry = f.begin("A")
        val failure = IllegalStateException("offline")
        f.fail(retry, failure)
        assertEquals(SessionReadOutcome.Failed(failure), f.outcomes[retry]!!.getOrThrow())
        assertFalse(f.state.loading)
        assertEquals("A" to retry.epoch, f.state.historyAwaitingLoad)
        val third = f.begin("A")
        f.answer(third, "A", "valid")
        assertNull(f.state.historyAwaitingLoad)
    }

    @Test fun identityChangeOrDisposalPreventsAnyLatePublication() {
        val f = Fixture()
        val a = f.begin("A")
        val waiting = f.state
        f.identity = false
        f.fail(a, IllegalStateException("old login"))
        assertEquals(SessionReadOutcome.Stale, f.outcomes[a]!!.getOrThrow())
        assertEquals(waiting, f.state)
        f.identity = true
        val b = f.begin("A")
        val old = f.state
        f.navigation.dispose()
        f.answer(b, "A", "late same identity")
        assertEquals(SessionReadOutcome.Stale, f.outcomes[b]!!.getOrThrow())
        assertEquals(old, f.state)
    }

    @Test fun cancellationPropagatesAndNeverUnlocksHistory() {
        val f = Fixture()
        val a = f.begin("A")
        val before = f.state
        val cancellation = CancellationException("cancelled")
        f.fail(a, cancellation)
        assertSame(cancellation, f.outcomes[a]!!.exceptionOrNull())
        assertEquals(before, f.state)
    }

    @Test fun staleTicketIsRejectedBeforeRepositoryDispatch() {
        val f = Fixture()
        val stale = f.navigation.beginRead("A")
        f.navigation.beginRead("B")
        val current = f.state
        var outcome: SessionReadOutcome? = null
        val work: suspend () -> SessionReadOutcome = {
            f.navigation.load(stale, SessionReadRepository { error("must not dispatch") }) { true }
        }
        work.startCoroutine(object : Continuation<SessionReadOutcome> {
            override val context: CoroutineContext = EmptyCoroutineContext
            override fun resumeWith(result: Result<SessionReadOutcome>) {
                outcome = result.getOrThrow()
            }
        })
        assertEquals(SessionReadOutcome.Stale, outcome)
        assertEquals(current, f.state)
    }

    @Test fun legacyMutationAliasesShareTheSnapshotAndInvalidatePendingRead() {
        val f = Fixture()
        var sid by f.navigation.sessionId
        var epoch by f.navigation.epoch
        var msgs by f.navigation.messages
        var loading by f.navigation.loading
        val a = f.begin("A")
        sid = ""; epoch = epoch + 1; msgs = listOf("draft"); loading = false
        assertEquals("", f.state.sessionId)
        assertEquals(listOf("draft"), f.state.messages)
        val fresh = f.state
        f.answer(a, "A", "late")
        assertEquals(SessionReadOutcome.Stale, f.outcomes[a]!!.getOrThrow())
        assertEquals(fresh, f.state)
    }
    @Test fun destroyedHostAndEqualIdentityReentryNeverPermitOldOperation() {
        var owner = "A"
        var server = "origin"
        fun host(expectedOwner: String): SessionNavigation<String> {
            var state = SessionNavigationSnapshot<String>("")
            return SessionNavigation(expectedOwner, server, { state }, { state = it })
        }
        fun identityA() = owner == "A" && server == "origin"
        val first = host("A")
        val old = first.capture()
        assertTrue(first.isMountedCurrent(::identityA))
        assertTrue(first.current(old, ::identityA))
        // A blank new session may be indistinguishable in state after onCleared;
        // scope remains permanently invalid in the destroyed navigation owner.
        owner = "B"
        assertFalse(first.isMountedCurrent(::identityA))
        first.dispose()
        val second = host("B")
        assertFalse(second.current(old) { true })
        second.dispose()
        owner = "A"
        val third = host("A")
        assertFalse(first.isMountedCurrent(::identityA))
        assertFalse(first.current(old, ::identityA))
        assertFalse(third.current(old, ::identityA))
        val fresh = third.capture()
        assertTrue(third.current(fresh, ::identityA))
        server = "different"
        assertFalse(third.current(fresh, ::identityA))
    }

    @Test fun nonReadOperationTicketCannotFollowSelectionABA() {
        val f = Fixture()
        val first = f.navigation.beginRead("A")
        val original = f.navigation.capture()
        assertEquals(first, original)
        f.navigation.beginRead("B")
        f.navigation.beginRead("A")
        assertFalse(f.navigation.current(original) { true })
        assertTrue(f.navigation.current(f.navigation.capture()) { true })
    }
}
