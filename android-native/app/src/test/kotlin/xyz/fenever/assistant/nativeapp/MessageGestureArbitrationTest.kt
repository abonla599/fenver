package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class MessageGestureArbitrationTest {
    @Test fun slowLeftDragThatCrossesSlopBeforeHoldNeverOpensMenu() {
        val press = MessagePressPolicy(10f)
        val reveal = MessageTimeRevealDrag(10f, 500L)
        for ((x, ms) in listOf(-2f to 120L, -7f to 300L, -10f to 480L)) {
            press.update(x, 0f, false, 1, pressed = true, outOfBounds = false)
            reveal.update(x, 0f, false, 1, ms)
        }
        assertEquals(MessagePressState.CANCELLED, press.state)
        assertEquals(TimeRevealDragState.REVEALED, reveal.state)
        assertFalse(press.timeout())
        // Keeping the finger down after a legitimate reveal is still one gesture.
        assertEquals(TimeRevealDragState.REVEALED, reveal.update(-12f, 0f, false, 1, 1000L))
        reveal.cancel()
        assertEquals(TimeRevealDragState.CANCELLED, reveal.update(-28f, 0f, false, 1, 1010L))
    }

    @Test fun stationaryHoldWinsAndLaterMovementCannotRevealSecondInteraction() {
        val press = MessagePressPolicy(10f)
        val reveal = MessageTimeRevealDrag(10f, 500L)
        assertEquals(MessagePressState.TRACKING, press.update(2f, 3f, false, 1, true, false))
        assertEquals(TimeRevealDragState.TRACKING, reveal.update(2f, 3f, false, 1, 499L))
        assertTrue(press.timeout())
        assertFalse(press.timeout())
        assertEquals(TimeRevealDragState.CANCELLED, reveal.update(-20f, 0f, false, 1, 500L))
        assertEquals(TimeRevealDragState.CANCELLED, reveal.update(-30f, 0f, false, 1, 700L))
    }

    @Test fun childScrollVerticalRightDiagonalMultiFingerAndReleaseAllKeepMenuClosed() {
        data class Case(val x: Float, val y: Float, val consumed: Boolean, val fingers: Int,
                        val pressed: Boolean = true, val outOfBounds: Boolean = false)
        for (case in listOf(Case(-20f, 1f, true, 1), Case(1f, 20f, false, 1),
            Case(20f, 1f, false, 1), Case(-8f, 8f, false, 1), Case(1f, 1f, false, 2),
            Case(0f, 0f, false, 0, false), Case(1f, 1f, false, 1, true, true))) {
            val press = MessagePressPolicy(10f)
            assertEquals(MessagePressState.CANCELLED, press.update(case.x, case.y,
                case.consumed, case.fingers, case.pressed, case.outOfBounds))
            assertFalse(press.timeout())
        }
        for ((x, y, consumed) in listOf(Triple(-20f, 1f, true), Triple(1f, 20f, false), Triple(20f, 1f, false))) {
            assertEquals(TimeRevealDragState.CANCELLED, MessageTimeRevealDrag(10f, 500L)
                .update(x, y, consumed, 1, 100L))
        }
        assertEquals(TimeRevealDragState.CANCELLED, MessageTimeRevealDrag(10f, 500L)
            .update(-12f, 0f, false, 2, 100L))
    }
}
