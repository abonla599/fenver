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
    @Test fun settleUsesDistanceAndDeliberateFling() {
        assertFalse(homeDeckSettleExpanded(0.34f, 0f, 0f, 850f))
        assertTrue(homeDeckSettleExpanded(0.60f, 0f, 0f, 850f))
        assertTrue(homeDeckSettleExpanded(0.25f, -900f, 0f, 850f))
        assertFalse(homeDeckSettleExpanded(0.75f, 900f, 1f, 850f))
        assertFalse(homeDeckSettleExpanded(0.02f, -1000f, 0f, 850f))
        assertTrue(homeDeckSettleExpanded(0.98f, 1000f, 1f, 850f))
    }
    @Test fun quickPromptsAreStableDistinctAndRotate() {
        assertTrue(HOME_QUICK_PROMPT_GROUPS.flatten().distinct().size >= 24)
        val today = homeQuickPrompts(8, 2, 355, 3)
        assertEquals(4, today.distinct().size)
        assertEquals(today, homeQuickPrompts(8, 2, 355, 3))
        assertNotEquals(today, homeQuickPrompts(8, 2, 355, 4))
        assertNotEquals(today, homeQuickPrompts(19, 2, 355, 3))
        assertNotEquals(today, homeQuickPrompts(8, 7, 355, 3))
        today.forEachIndexed { group, prompt -> assertTrue(prompt in HOME_QUICK_PROMPT_GROUPS[group]) }
        repeat(12) { epoch ->
            assertFalse(homeQuickPrompts(8, 2, 355, epoch).first().contains("晚饭"))
            assertFalse(homeQuickPrompts(19, 2, 355, epoch).first().contains("早餐"))
            assertFalse(homeQuickPrompts(19, 2, 355, epoch).first().contains("午饭"))
            assertTrue(homeQuickPrompts(19, 2, 355, epoch).none { it.contains("周末") })
        }
        assertTrue((0..12).any { epoch ->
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
