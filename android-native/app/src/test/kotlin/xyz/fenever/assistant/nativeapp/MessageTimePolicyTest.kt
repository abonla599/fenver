package xyz.fenever.assistant.nativeapp.ui

import java.util.Locale
import java.util.TimeZone
import org.junit.Assert.*
import org.junit.Test

class MessageTimePolicyTest {
    @Test fun explicitOffsetsAndCalendarDatesAreStrictAndLocalDisplayIsActualInstant() {
        val utc = parseCanonicalMessageTime("2026-12-25T15:03:04.123456+00:00")!!
        assertEquals(utc, parseCanonicalMessageTime("2026-12-25T23:03:04.123456+08:00"))
        assertEquals(utc, parseCanonicalMessageTime("2026-12-25T15:03:04.123Z"))
        val local = messageTimeLabel(utc, TimeZone.getTimeZone("Asia/Shanghai"), Locale.US)!!
        assertEquals("12-25", local.date)
        assertEquals("23:03", local.clock)
        assertTrue(local.accessible.startsWith("2026-12-25 23:03:04"))
        assertEquals("15:03", messageTimeLabel(utc, TimeZone.getTimeZone("UTC"), Locale.US)!!.clock)
        for (bad in listOf(null, "", "2026-12-25T15:03:04", "2026-02-30T00:00:00Z",
            "2026-12-25T24:00:00Z", "2026-12-25T15:03:60Z", "2026-12-25T15:03:04+14:01",
            "2026-12-25T15:03:04+01:99", "2026-12-25")) assertNull(parseCanonicalMessageTime(bad))
        assertNull(messageTimeLabel(null, TimeZone.getTimeZone("UTC"), Locale.US))
    }

    @Test fun revealOnlyUnclaimedLeftHorizontalDragAndCancelWhenChildTakesOver() {
        val drag = MessageTimeRevealDrag(10f, 500L)
        assertEquals(TimeRevealDragState.TRACKING, drag.update(-5f, 1f, false, 1, 100L))
        assertEquals(TimeRevealDragState.REVEALED, drag.update(-12f, 5f, false, 1, 100L))
        assertEquals(TimeRevealDragState.CANCELLED, drag.update(-20f, 5f, true, 1, 100L))
        assertEquals(TimeRevealDragState.CANCELLED, drag.update(-30f, 0f, false, 1, 100L))
        assertEquals(TimeRevealDragState.CANCELLED, MessageTimeRevealDrag(10f, 500L).update(-1f, 15f, false, 1, 100L))
        assertEquals(TimeRevealDragState.CANCELLED, MessageTimeRevealDrag(10f, 500L).update(-20f, 0f, true, 1, 100L))
        assertEquals(TimeRevealDragState.CANCELLED, MessageTimeRevealDrag(10f, 500L).update(20f, 0f, false, 1, 100L))
        assertEquals(TimeRevealDragState.CANCELLED, MessageTimeRevealDrag(10f, 500L).update(-20f, 0f, false, 2, 100L))
    }
}
