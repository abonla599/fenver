package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class VoiceOriginHandoffTest {
    @Test fun callbackAcceptanceCannotRecaptureNewGenerationOrNavigationAtSendEntry() {
        var state = SessionNavigationSnapshot<String>("A", epoch = 2)
        val nav = SessionNavigation("owner", "server", { state }, { state = it })
        val identity = RenewalIdentity("owner", "server", 1)
        var now = identity
        val original = VoiceOrigin(nav.capture(), identity)
        fun current() = original.current(now) { nav.current(it) { true } }
        assertTrue(current()) // original callback accepted
        now = identity.copy(generation = 3) // A -> B -> A, same owner and server
        assertFalse(current())
        now = identity
        nav.beginRead("B")
        assertFalse(current())
        nav.beginRead("A")
        assertFalse(current()) // same id, changed epoch
        val new = VoiceOrigin(nav.capture(), now)
        assertTrue(new.current(now) { nav.current(it) { true } })
        nav.dispose()
        assertFalse(new.current(now) { nav.current(it) { true } })
    }

    @Test fun busyVoiceResultRetainsTranscriptWithoutOverwritingAnotherDraft() {
        assertEquals("speech", retainVoiceTranscript("", "speech"))
        assertEquals("typed draft\nspeech", retainVoiceTranscript("typed draft", "speech"))
        assertEquals("speech", retainVoiceTranscript("speech", " speech "))
        assertEquals("typed draft", retainVoiceTranscript("typed draft", " "))
    }

    @Test fun oneShotActivityOriginStillRejectsNewAccountOrServerBeforeSend() {
        val identity = RenewalIdentity("owner", "server", 1)
        val origin = VoiceOrigin(SessionReadTicket("A", 1, "owner", "server", Any()), identity)
        val slot = ExternalInputSlot<VoiceOrigin>()
        assertTrue(slot.begin(origin))
        val captured = slot.consume()!!
        assertSame(origin, captured)
        assertNull(slot.consume())
        assertFalse(captured.current(identity.copy(owner = "other")) { true })
        assertFalse(captured.current(identity.copy(server = "other")) { true })
        assertFalse(captured.current(identity) { false })
        assertTrue(captured.current(identity) { true })
    }
}
