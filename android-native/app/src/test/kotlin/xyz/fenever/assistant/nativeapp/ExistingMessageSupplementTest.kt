package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.ExistingMessageSupplementSource
import xyz.fenever.assistant.nativeapp.ui.LocalSendPhase
import xyz.fenever.assistant.nativeapp.ui.LocalSendPresentation
import xyz.fenever.assistant.nativeapp.ui.UiMsg

class ExistingMessageSupplementTest {
    private val ref = "00000000-0000-4000-8000-000000000004"
    private val row = UiMsg("user", "include the figures", localId = 27L, messageRef = ref)

    @Test fun onlyCanonicalPlainUserMessageIsEligible() {
        assertNotNull(ExistingMessageSupplementSource.capture(row))
        assertNotNull(ExistingMessageSupplementSource.capture(row.copy(
            localSend = LocalSendPresentation(phase = LocalSendPhase.CANONICAL))))
        for (bad in listOf(row.copy(role = "assistant"), row.copy(transient = true),
            row.copy(content = " "), row.copy(content = "x".repeat(4001)),
            row.copy(messageRef = null), row.copy(messageRef = "invented"),
            row.copy(taskResultId = "server-event"),
            row.copy(localSend = LocalSendPresentation(phase = LocalSendPhase.SENDING)),
            row.copy(localSend = LocalSendPresentation(phase = LocalSendPhase.SERVER_ACCEPTED)),
            row.copy(localSend = LocalSendPresentation(phase = LocalSendPhase.UNCONFIRMED)))) {
            assertNull(ExistingMessageSupplementSource.capture(bad))
        }
    }

    @Test fun sourceMustStayUniqueAndUnchangedDuringPickerAndDelivery() {
        val source = ExistingMessageSupplementSource.capture(row)!!
        assertTrue(source.current(listOf(row, UiMsg("assistant", "reply"))))
        assertFalse(source.current(emptyList()))
        assertFalse(source.current(listOf(row.copy(content = "edited"))))
        assertFalse(source.current(listOf(row.copy(localId = 28))))
        assertFalse(source.current(listOf(row, row.copy(localId = 29))))
        assertFalse(source.current(listOf(row.copy(messageRef = null))))
    }
}
