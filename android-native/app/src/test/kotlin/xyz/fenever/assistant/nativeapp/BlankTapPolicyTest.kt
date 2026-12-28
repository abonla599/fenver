package xyz.fenever.assistant.nativeapp

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.BlankDismissTarget
import xyz.fenever.assistant.nativeapp.ui.BlankTapStep
import xyz.fenever.assistant.nativeapp.ui.blankDismissTarget
import xyz.fenever.assistant.nativeapp.ui.blankTapStep

class BlankTapPolicyTest {
    @Test fun topLayerWinsAndOneTapDoesNotDismissBoth() {
        assertNull(blankDismissTarget(false, false))
        assertEquals(BlankDismissTarget.Keyboard, blankDismissTarget(false, true))
        assertEquals(BlankDismissTarget.Attachments, blankDismissTarget(true, false))
        assertEquals(BlankDismissTarget.Attachments, blankDismissTarget(true, true))
    }

    private fun step(
        samePointer: Boolean = true,
        consumed: Boolean = false,
        movement: Float = 0f,
        elapsedMs: Long = 100L,
        pressed: Boolean = false,
    ) = blankTapStep(samePointer, consumed, movement, 8f, elapsedMs, 500L, pressed)

    @Test fun onlyUnclaimedShortLiftDismisses() {
        assertEquals(BlankTapStep.Wait, step(pressed = true))
        assertEquals(BlankTapStep.Dismiss, step(movement = 7f))
        assertEquals(BlankTapStep.Cancel, step(consumed = true))
        assertEquals(BlankTapStep.Cancel, step(samePointer = false))
        assertEquals(BlankTapStep.Cancel, step(movement = 8f))
        assertEquals(BlankTapStep.Cancel, step(movement = 8.1f))
        assertEquals(BlankTapStep.Cancel, step(movement = Float.NaN))
        assertEquals(BlankTapStep.Cancel, step(elapsedMs = 500L))
        assertEquals(BlankTapStep.Cancel, step(elapsedMs = -1L))
    }
}
