package xyz.fenever.assistant.nativeapp.ui

import kotlin.coroutines.*
import org.junit.Assert.*
import org.junit.Test

/** Actual production handoff/intent/navigation types; deferred repository fake
 * makes the suspension window deterministic. Compose wiring is verified separately. */
class Stage4aSendPreflightTest {
    private class Fixture {
        var navState = SessionNavigationSnapshot("A", messages = listOf("prior"))
        val nav = SessionNavigation("owner", "server", { navState }, { navState = it })
        val identity = newTurnIdentity("owner", "server")
        val preflight = StreamTurnLifecycle(identity)
        var currentIdentity = true
        var legacyBusy = false
        var fetch: Continuation<Unit>? = null
        val sent = mutableListOf<OutgoingIntent<String>>()
        val failures = mutableListOf<Throwable>()
        var pending = mutableListOf("attachment-a")
        fun scope() = TurnScope(identity, navState.sessionId, navState.epoch)

        fun click(text: String): Boolean {
            if (legacyBusy || !nav.isMountedCurrent { currentIdentity }) return false
            val navTicket = nav.capture()
            val reservation = preflight.reserve(scope(), true, true) ?: return false
            val intent = OutgoingIntent.capture(text, pending, "reference")
            val work: suspend () -> Unit = {
                try {
                    suspendCoroutine<Unit> { fetch = it }
                    if (nav.current(navTicket) { currentIdentity } &&
                        preflight.handoffPreparation(reservation, scope())) {
                        legacyBusy = true
                        sent += intent
                    }
                } finally {
                    preflight.abandonPreparation(reservation)
                }
            }
            work.startCoroutine(object : Continuation<Unit> {
                override val context = EmptyCoroutineContext
                override fun resumeWith(result: Result<Unit>) {
                    result.exceptionOrNull()?.let { failures += it }
                }
            })
            return true
        }
    }

    @Test fun doubleClickBeforeSuspendedModelResultReservesOnlyOneImmutableIntent() {
        val f = Fixture()
        assertTrue(f.click("first"))
        val continuation = f.fetch!!
        assertFalse(f.click("duplicate"))
        assertSame(continuation, f.fetch)
        f.pending.clear()
        f.pending.add("attachment-next-draft")
        continuation.resume(Unit)
        assertEquals(1, f.sent.size)
        assertEquals("first", f.sent.single().text)
        assertEquals(listOf("attachment-a"), f.sent.single().attachments)
        assertEquals("reference", f.sent.single().replyRef)
        assertEquals(listOf("attachment-next-draft"), f.pending)
        assertFalse(f.preflight.busy)
        assertTrue(f.legacyBusy)
        assertFalse(f.click("cannot overlap legacy busy"))
        assertTrue(f.failures.isEmpty())
    }

    @Test fun staleModelResultCannotHandoffAfterSessionOrIdentityChange() {
        val f = Fixture()
        assertTrue(f.click("A draft"))
        val old = f.fetch!!
        f.nav.beginRead("B")
        old.resume(Unit)
        assertTrue(f.sent.isEmpty())
        assertFalse(f.preflight.busy)
        assertTrue(f.click("B draft"))
        f.currentIdentity = false
        f.fetch!!.resume(Unit)
        assertTrue(f.sent.isEmpty())
        assertFalse(f.preflight.busy)
        assertFalse(f.legacyBusy)
    }

    @Test fun staleAbandonCannotReleaseNewerPreparationAndHandoffIsOneShot() {
        val f = Fixture()
        val old = f.preflight.reserve(f.scope(), true, true)!!
        assertTrue(f.preflight.abandonPreparation(old))
        val newer = f.preflight.reserve(f.scope(), true, true)!!
        assertFalse(f.preflight.abandonPreparation(old))
        assertFalse(f.preflight.handoffPreparation(old, f.scope()))
        assertTrue(f.preflight.busy)
        assertTrue(f.preflight.handoffPreparation(newer, f.scope()))
        assertFalse(f.preflight.handoffPreparation(newer, f.scope()))
        assertFalse(f.preflight.busy)
    }

    @Test fun trueDraftCreationHandoffCannotRebindAStaleExistingSession() {
        val f = Fixture()
        f.navState = SessionNavigationSnapshot("", epoch = 1)
        val draft = f.preflight.reserve(f.scope(), true, true)!!
        assertFalse(f.preflight.handoffPreparation(draft, f.scope()))
        val created = f.preflight.bindCreatedSession(draft, f.scope(), "created")!!
        f.navState = f.navState.copy(sessionId = "created")
        assertFalse(f.preflight.handoffPreparation(draft, f.scope()))
        assertTrue(f.preflight.handoffPreparation(created, f.scope()))
        val existing = f.preflight.reserve(f.scope(), true, true)!!
        assertNull(f.preflight.bindCreatedSession(existing, f.scope(), "different"))
        assertTrue(f.preflight.abandonPreparation(existing))
    }

    @Test fun failedPreflightReleasesOnlyItsOwnTicketAndNeverStartsStream() {
        val f = Fixture()
        assertTrue(f.click("draft"))
        f.fetch!!.resumeWithException(IllegalStateException("fake offline"))
        assertTrue(f.sent.isEmpty())
        assertFalse(f.preflight.busy)
        assertFalse(f.legacyBusy)
        assertEquals(1, f.failures.size)
        assertTrue(f.click("manual retry"))
        f.fetch!!.resume(Unit)
        assertEquals("manual retry", f.sent.single().text)
    }
}
