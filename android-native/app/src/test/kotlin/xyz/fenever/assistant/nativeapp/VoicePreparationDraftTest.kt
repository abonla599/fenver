package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.resume
import kotlin.coroutines.startCoroutine
import kotlin.coroutines.suspendCoroutine

class VoicePreparationDraftTest {
    private class Host(sid: String = "A", initialText: String = "") {
        val identity = RenewalIdentity("owner", "server", 1)
        var currentIdentity = identity
        var state = SessionNavigationSnapshot<String>(sid, epoch = 3)
        val navigation = SessionNavigation(identity.owner, identity.server, { state }, { state = it })
        val authority = StreamTurnLifecycle(TurnIdentity(identity.owner, identity.server, 12))
        fun scope() = TurnScope(TurnIdentity(identity.owner, identity.server, 12), state.sessionId, state.epoch)
        val origin = VoiceOrigin(navigation.capture(), identity)
        val reservation = authority.reserve(scope(), true, true)!!
        val recovery = VoicePreparationDraft(origin, reservation, "speech")
        var input = initialText
        var attachments = listOf("old")
        val composer = ComposerDraftState({ input }, { input = it }, { attachments }, { attachments = it },
            { "" }, { it }, { it })
        val captured = composer.capture()
        fun current(ticket: SessionReadTicket) = navigation.current(ticket) { currentIdentity == identity }
        fun restore(started: Boolean = false): String? = recovery.restoreBeforeTransport(
            started, currentIdentity, ::current, composer.owns(captured), input)
        fun applyRecovery(started: Boolean = false) {
            restore(started)?.takeIf { it != input }?.let(composer::setDraft)
        }
        fun publishCreated(id: String): Pair<TurnTicket, SessionReadTicket> {
            val bound = authority.bindCreatedSession(reservation, scope(), id)!!
            state = state.copy(sessionId = id)
            val created = navigation.capture()
            assertTrue(recovery.bindCreatedSession(bound, created, currentIdentity, ::current))
            return bound to created
        }
    }

    @Test fun existingEditableDraftAtClickIsPreservedOnFailure() {
        val h = Host(initialText = "typed at click")
        // The old v0.42 fallback restored only an empty, unchanged draft.
        assertFalse(h.composer.current(h.captured) && h.input.isEmpty())
        assertTrue(h.authority.abandonPreparation(h.reservation))
        h.applyRecovery()
        assertEquals("typed at click\nspeech", h.input)
        assertEquals(listOf("old"), h.attachments)
        assertFalse(h.authority.busy)
        h.applyRecovery()
        assertEquals("typed at click\nspeech", h.input)
    }

    @Test fun failedSuspendedModelPreparationAppendsAfterConcurrentTyping() {
        val h = Host()
        var suspended: Continuation<Unit>? = null
        var finished = false
        val preflight: suspend () -> Unit = {
            suspendCoroutine<Unit> { suspended = it }
            // Pretend the provider response couldn't authorize a paid send.
            assertTrue(h.authority.abandonPreparation(h.reservation))
            h.applyRecovery()
        }
        preflight.startCoroutine(object : Continuation<Unit> {
            override val context = EmptyCoroutineContext
            override fun resumeWith(result: Result<Unit>) { result.getOrThrow(); finished = true }
        })
        assertFalse(finished)
        h.composer.setDraft("typed while loading")
        h.attachments = listOf("new attachment")
        assertFalse(h.composer.current(h.captured))
        assertTrue(h.composer.owns(h.captured))
        suspended!!.resume(Unit)
        assertTrue(finished)
        assertEquals("typed while loading\nspeech", h.input)
        assertEquals(listOf("new attachment"), h.attachments)
        assertFalse(h.authority.busy)
    }

    @Test fun blankBindingMustBeActuallyPublishedAndTheExactOperation() {
        val h = Host("")
        val bound = h.authority.bindCreatedSession(h.reservation, h.scope(), "created")!!
        val proposed = h.origin.navigation.copy(sessionId = "created")
        // Reservation bound, but catalogue/navigation publication not yet proven.
        assertFalse(h.recovery.bindCreatedSession(bound, proposed, h.currentIdentity, h::current))
        h.state = h.state.copy(sessionId = "created")
        val actual = h.navigation.capture()
        assertFalse(h.recovery.bindCreatedSession(bound.copy(operation = bound.operation + 1), actual,
            h.currentIdentity, h::current))
        assertFalse(h.recovery.bindCreatedSession(bound, actual.copy(host = Any()),
            h.currentIdentity) { true })
        assertFalse(h.recovery.bindCreatedSession(bound, actual.copy(epoch = actual.epoch + 1),
            h.currentIdentity) { true })
        assertFalse(h.recovery.bindCreatedSession(bound, actual.copy(sessionId = ""),
            h.currentIdentity) { true })
        assertTrue(h.recovery.bindCreatedSession(bound, actual, h.currentIdentity, h::current))
        assertFalse(h.recovery.bindCreatedSession(bound, actual, h.currentIdentity, h::current))
        assertTrue(h.authority.abandonPreparation(bound))
        h.composer.setDraft("after publish")
        h.applyRecovery()
        assertEquals("after publish\nspeech", h.input)
    }

    @Test fun bindingWithoutPublicationOnlyRecoversAtOriginalBlankDraft() {
        val h = Host("")
        val bound = h.authority.bindCreatedSession(h.reservation, h.scope(), "created")!!
        assertFalse(h.recovery.bindCreatedSession(bound, h.origin.navigation.copy(sessionId = "created"),
            h.currentIdentity, h::current))
        assertTrue(h.authority.abandonPreparation(bound))
        h.applyRecovery()
        assertEquals("speech", h.input)
        assertEquals("", h.state.sessionId)
    }

    @Test fun originalExistingSessionCannotBindAnotherSession() {
        val h = Host()
        val fabricated = h.reservation.copy(scope = h.scope().copy(sessionId = "other"))
        val other = h.origin.navigation.copy(sessionId = "other")
        assertFalse(h.recovery.bindCreatedSession(fabricated, other, h.currentIdentity) { true })
    }

    @Test fun staleGenerationOwnerServerSessionEpochAndDisposalNeverRestore() {
        for (change in listOf("generation", "owner", "server", "session", "ABA", "nav disposed", "composer disposed")) {
            val h = Host(initialText = "keep")
            when (change) {
                "generation" -> h.currentIdentity = h.identity.copy(generation = 3)
                "owner" -> h.currentIdentity = h.identity.copy(owner = "other")
                "server" -> h.currentIdentity = h.identity.copy(server = "other")
                "session" -> h.navigation.beginRead("B")
                "ABA" -> { h.navigation.beginRead("B"); h.navigation.beginRead("A") }
                "nav disposed" -> h.navigation.dispose()
                "composer disposed" -> h.composer.dispose()
            }
            assertNull(change, h.restore())
            h.currentIdentity = h.identity
            assertNull("already rejected: $change", h.restore())
        }
        val old = Host()
        val fresh = Host()
        assertFalse(fresh.composer.owns(old.captured))
        assertNull(old.recovery.restoreBeforeTransport(false, fresh.identity, old::current,
            fresh.composer.owns(old.captured), fresh.input))
    }

    @Test fun publishedCreationThenNavigationABARejectsLateRecovery() {
        val h = Host("")
        val (bound, _) = h.publishCreated("created")
        h.navigation.beginRead("other")
        h.navigation.beginRead("created")
        assertTrue(h.authority.abandonPreparation(bound))
        assertNull(h.restore())
    }

    @Test fun possibleTransportNeverRestoresOrAuthorizesRetry() {
        val h = Host(initialText = "new typed draft")
        assertTrue(h.authority.beginOpening(h.reservation, h.scope()))
        val marker = StreamPrelaunchBoundary()
        marker.invokeAccepted {}
        assertTrue(marker.markStarted { h.authority.markLegacyTransportStarted(h.reservation) })
        h.applyRecovery(started = marker.started)
        assertEquals("new typed draft", h.input)
        assertNull(h.restore(started = false))
        assertFalse(marker.abortUnstarted({ h.authority.abortOpeningBeforeTransport(h.reservation) }) {
            fail("may have started, must never rollback")
        })
    }

    @Test fun unstartedAcceptedCallbackRollsBackThenRecoversOnlyOnce() {
        val h = Host(initialText = "speech")
        val prelaunch = StreamPrelaunchBoundary()
        assertTrue(h.authority.beginOpening(h.reservation, h.scope()))
        prelaunch.invokeAccepted { h.composer.accepted(h.captured, "speech", listOf("old")) }
        assertEquals("", h.input)
        h.attachments = listOf("new")
        assertTrue(prelaunch.abortUnstarted({ h.authority.abortOpeningBeforeTransport(h.reservation) }) { entered ->
            assertTrue(entered)
            h.attachments += "old" // ChatUi attachment rollback; text belongs only to outer finally
        })
        h.applyRecovery(started = prelaunch.started)
        assertEquals("speech", h.input)
        assertEquals(listOf("new", "old"), h.attachments)
        assertNull(h.restore())
    }

    @Test fun alreadyIdenticalDraftDoesNotDuplicateTranscript() {
        val h = Host(initialText = " speech ")
        h.applyRecovery()
        assertEquals(" speech ", h.input)
        assertNull(h.restore())
    }
}
