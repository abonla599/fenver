package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VoiceEngineSelectionTest {
    @Test fun exactComponentAloneIsSelected() {
        assertTrue(voiceEngineCandidateSelected("voice.app", "voice.app.Current",
            "voice.app", "voice.app.Current"))
        assertFalse(voiceEngineCandidateSelected("voice.app", "voice.app.Current",
            "voice.app", "voice.app.Replacement"))
        assertFalse(voiceEngineCandidateSelected("voice.app", "voice.app.Current",
            "another.app", "voice.app.Current"))
    }

    @Test fun systemDefaultDoesNotSelectAnExplicitCandidate() {
        assertFalse(voiceEngineCandidateSelected(null, null, "voice.app", "voice.app.Current"))
        assertFalse(voiceEngineCandidateSelected("voice.app", null, "voice.app", "voice.app.Current"))
    }

    @Test fun staleClassIsNotShownAsSelectedAfterSamePackageReenumeration() {
        val selected = "voice.app.Current"
        val candidates = listOf("voice.app.Replacement", "voice.app.Other")
        assertEquals(listOf(false, false), candidates.map {
            voiceEngineCandidateSelected("voice.app", selected, "voice.app", it)
        })
        assertEquals(listOf(false, true), listOf("voice.app.Replacement", selected).map {
            voiceEngineCandidateSelected("voice.app", selected, "voice.app", it)
        })
    }

    @Test fun emptyCandidateCannotBeDisplayedAsSelected() {
        assertFalse(voiceEngineCandidateSelected("voice.app", "", "voice.app", ""))
        assertFalse(voiceEngineCandidateSelected("", "Service", "", "Service"))
    }
}
