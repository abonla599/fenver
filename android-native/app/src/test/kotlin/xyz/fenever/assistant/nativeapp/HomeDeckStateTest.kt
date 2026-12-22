package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class HomeDeckStateTest {
    @Test fun continuousDragClampsAndReverses() {
        assertEquals(0.25f, homeDeckDragProgress(0f, -45f, 180f), 0.001f)
        assertEquals(0.50f, homeDeckDragProgress(0.25f, -45f, 180f), 0.001f)
        assertEquals(0.25f, homeDeckDragProgress(0.50f, 45f, 180f), 0.001f)
        assertEquals(1f, homeDeckDragProgress(0.25f, -500f, 180f), 0.001f)
        assertEquals(0f, homeDeckDragProgress(0.8f, 500f, 180f), 0.001f)
    }
    @Test fun expandedViewportHandoffWaitsForTopAndUsesOnlyFreshDelta() {
        assertNull(homeDeckClaimDelta(true, true, false, 36f, 20f, 8f))
        assertNull(homeDeckClaimDelta(true, true, true, 280f, 20f, 8f))
        assertNull(homeDeckClaimDelta(true, false, true, 280f, -5f, 8f))
        val delta = homeDeckClaimDelta(true, false, true, 290f, 10f, 8f)!!
        assertEquals(10f, delta, 0.001f)
        val progress = homeDeckDragProgress(1f, delta, 180f)
        assertEquals(1f - 10f/180f, progress, 0.001f)
        assertTrue(homeDeckSettleExpanded(progress, 0f, 1f, 850f))
        assertFalse(homeDeckSettleExpanded(homeDeckDragProgress(progress, 90f, 180f), 0f, 1f, 850f))
        assertEquals(1f, homeDeckDragProgress(progress, -10f, 180f), 0.001f)
    }

    @Test fun initialSwipeClaimsOnlyDeckDirectionAfterSlop() {
        assertNull(homeDeckClaimDelta(true, false, false, 7f, 7f, 8f))
        assertNull(homeDeckClaimDelta(true, false, false, -30f, -30f, 8f))
        assertEquals(22f, homeDeckClaimDelta(true, false, false, 30f, 30f, 8f)!!, 0.001f)
        assertNull(homeDeckClaimDelta(false, false, false, 30f, 30f, 8f))
        assertEquals(-22f, homeDeckClaimDelta(false, false, false, -30f, -30f, 8f)!!, 0.001f)
    }

    @Test fun settleUsesDistanceAndDeliberateFling() {
        assertFalse(homeDeckSettleExpanded(0.34f, 0f, 0f, 850f))
        assertTrue(homeDeckSettleExpanded(0.60f, 0f, 0f, 850f))
        assertTrue(homeDeckSettleExpanded(0.25f, -900f, 0f, 850f))
        assertFalse(homeDeckSettleExpanded(0.75f, 900f, 1f, 850f))
        assertFalse(homeDeckSettleExpanded(0.02f, -1000f, 0f, 850f))
        assertTrue(homeDeckSettleExpanded(0.98f, 1000f, 1f, 850f))
    }
    @Test fun curatedStartersAreStableDistinctAndRotate() {
        assertTrue(HOME_QUICK_PROMPT_GROUPS.flatten().distinct().size >= 24)
        val today = homeQuickPrompts(8, 2, 355, 3)
        assertEquals(3, today.distinct().size)
        assertEquals(3, today.map(::homeStarterKind).distinct().size)
        assertEquals(today, homeQuickPrompts(8, 2, 355, 3))
        assertNotEquals(today, homeQuickPrompts(8, 2, 355, 4))
        assertNotEquals(today, homeQuickPrompts(19, 2, 355, 3))
        assertNotEquals(today, homeQuickPrompts(8, 7, 355, 3))
        repeat(16) { epoch ->
            val workday = homeQuickPrompts(19, 2, 355, epoch)
            assertTrue(workday.none { it.contains("周末") })
            assertTrue(workday.all { text -> HOME_QUICK_PROMPT_GROUPS.any { text in it } })
        }
        assertTrue((0..31).any { epoch ->
            homeQuickPrompts(19, 7, 355, epoch).any { it.contains("周末") }
        })
    }

    @Test fun layerInterpolationUsesFixedEndpoints() {
        assertEquals(180f, homeDeckLayerTranslation(180f, 0f, 0f), 0.001f)
        assertEquals(90f, homeDeckLayerTranslation(180f, 0f, 0.5f), 0.001f)
        assertEquals(-40f, homeDeckLayerTranslation(180f, 260f, 0.5f), 0.001f)
        assertEquals(0f, homeDeckLayerTranslation(180f, 260f, 1f), 0.001f)
        assertEquals(0.4f, homeDeckLayerScale(0.4f, 0f), 0.001f)
        assertEquals(0.7f, homeDeckLayerScale(0.4f, 0.5f), 0.001f)
        assertEquals(1f, homeDeckLayerScale(0.4f, 1f), 0.001f)
    }
}
