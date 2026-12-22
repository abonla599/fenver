package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.ExternalInputSlot

class VoiceOriginSlotTest {
    data class Origin(val generation: Int, val epoch: Int, val sid: String)
    @Test fun permissionOrSystemResultNeverRebindsToLaterSession() {
        val slot = ExternalInputSlot<Origin>()
        val origin = Origin(1, 3, "A")
        val next = Origin(1, 4, "B")
        assertTrue(slot.begin(origin))
        assertFalse(slot.begin(next))
        assertNull(slot.consume()?.takeIf { it == next })
        assertNull(slot.consume())
    }
    @Test fun accountReentryCannotResurrectOriginalPress() {
        val slot = ExternalInputSlot<Origin>()
        val original = Origin(1, 3, "A")
        assertTrue(slot.begin(original))
        assertNull(slot.consume()?.takeIf { it == original.copy(generation = 3) })
    }
    @Test fun cancelledOrDisposedPressCannotLaterSend() {
        val slot = ExternalInputSlot<Origin>()
        val origin = Origin(1, 3, "A")
        assertTrue(slot.begin(origin))
        assertSame(origin, slot.consume())
        assertNull(slot.consume())
        assertTrue(slot.begin(origin))
        slot.dispose()
        assertNull(slot.consume())
        assertFalse(slot.begin(origin))
    }
}
