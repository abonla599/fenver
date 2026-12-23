package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ImePresentationPolicyTest {
    @Test fun openingIntentHandsOffToVisibleImeWithoutACollapse() {
        assertFalse(composerExpanded(false, false, false, false))
        assertTrue(composerExpanded(false, true, false, false))
        assertTrue(composerExpanded(true, true, false, false))
        assertTrue(composerExpanded(true, false, false, false))
        assertFalse(composerExpanded(false, false, false, false))
    }

    @Test fun expiredRequestCollapsesAndLateVisibilityStillWins() {
        assertTrue(IME_OPEN_REQUEST_TIMEOUT_MS in 1_000L..2_000L)
        assertTrue(composerExpanded(false, true, false, false))
        assertFalse(composerExpanded(false, false, false, false))
        assertTrue(composerExpanded(true, false, false, false))
    }

    @Test fun closingImeKeepsDraftAndSendingControlsExpanded() {
        assertTrue(composerExpanded(false, false, true, false))
        assertTrue(composerExpanded(false, false, false, true))
        assertFalse(composerExpanded(false, false, false, false))
    }

    @Test fun homeGeometryRemainsStableAcrossKeyboardFrames() {
        val cache = HomeImeViewportHeight()
        assertEquals(700, cache.resolve(420, 700, false))
        // First the pending composer expands, then IME tracks the shrinking screen.
        for (viewport in listOf(640, 620, 520, 400, 350, 400, 520, 620, 640)) {
            assertEquals(700, cache.resolve(420, viewport, true))
        }
        assertEquals(700, cache.resolve(420, 700, false))
    }

    @Test fun geometryResetsForRotationAndIdleViewportChanges() {
        val cache = HomeImeViewportHeight()
        assertEquals(700, cache.resolve(420, 700, false))
        assertEquals(360, cache.resolve(760, 360, true))
        assertEquals(400, cache.resolve(760, 400, true))
        assertEquals(480, cache.resolve(760, 480, false))
        assertEquals(480, cache.resolve(760, 340, true))
    }

    @Test fun opacityFollowsActualInsetInBothDirectionsWithoutASecondTimer() {
        val openInsets = listOf(0, 40, 80, 120, 160, 260)
        val expected = listOf(1f, 0.75f, 0.5f, 0.25f, 0f, 0f)
        openInsets.zip(expected).forEach { (inset, alpha) ->
            assertEquals(alpha, homeImeOpacity(true, inset, inset + 50, 160f), 0.0001f)
        }
        openInsets.zip(expected).asReversed().forEach { (inset, alpha) ->
            assertEquals(alpha, homeImeOpacity(true, inset, inset + 50, 160f), 0.0001f)
        }
        assertEquals(1f, homeImeOpacity(false, 300, 300, 160f), 0f)
    }

    @Test fun resizeOnlyFallbackDoesNotTreatComposerExpansionAsIme() {
        assertEquals(1f, homeImeOpacity(true, 0, 60, 160f), 0f)
        assertEquals(1f, homeImeOpacity(true, 0, 80, 160f), 0f)
        assertEquals(0.75f, homeImeOpacity(true, 0, 120, 160f), 0f)
        assertEquals(0.5f, homeImeOpacity(true, 0, 160, 160f), 0f)
        assertEquals(0f, homeImeOpacity(true, 0, 300, 160f), 0f)
        assertEquals(0.5f, homeImeOpacity(true, 0, 160, 160f), 0f)
        assertEquals(1f, homeImeOpacity(true, 0, 80, 160f), 0f)
    }
}
