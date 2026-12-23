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
    @Test fun onlyRecommendationsFadeAndFocusOrRetainedDraftWins() {
        assertEquals(0.5f, homeRecommendationOpacity(true, false, false, false, 80, 130, 160f), 0f)
        assertEquals(0f, homeRecommendationOpacity(true, false, false, false, 200, 250, 160f), 0f)
        assertEquals(1f, homeRecommendationOpacity(false, false, false, false, 0, 0, 160f), 0f)
        assertEquals(0f, homeRecommendationOpacity(false, true, false, false, 0, 0, 160f), 0f)
        assertEquals(0f, homeRecommendationOpacity(true, false, false, true, 0, 0, 160f), 0f)
        assertEquals(1f, homeRecommendationOpacity(true, true, true, true, 300, 350, 160f), 0f)
        // Resize-only fallback remains continuous.
        assertEquals(0.5f, homeRecommendationOpacity(true, false, false, false, 0, 160, 160f), 0f)
    }

    @Test fun oneHeadingTracksVisibleViewportInBothDirections() {
        val opening = listOf(700f to 1f, 640f to .75f, 570f to .5f, 510f to .25f, 400f to 0f)
        val ys = opening.map { (available, alpha) ->
            val y = 14f + homeHeadingTranslation(200f, 14f, 0f, 60f, available, 700f, alpha, true, true, false)
            assertTrue(y >= 0f && y + 60f <= available)
            y
        }
        assertEquals(214f, ys.first(), 0f)
        assertEquals(170f, ys.last(), 0f)
        assertTrue(ys.zipWithNext().all { (before, after) -> after <= before })
        opening.asReversed().map { (available, alpha) ->
            14f + homeHeadingTranslation(200f, 14f, 0f, 60f, available, 700f, alpha, true, true, false)
        }.forEachIndexed { index, y -> assertEquals(ys.asReversed()[index], y, 0f) }
        // Draft kept after keyboard closes centers instead of restoring the hidden cards.
        assertEquals(320f, 14f + homeHeadingTranslation(200f, 14f, 0f, 60f, 700f, 700f, 0f, true, true, true), 0f)
    }

    @Test fun headingCompensatesScrolledDeckAndFitsShortViewportAtLargeFont() {
        // Normal expanded list scrolling remains untouched until typing.
        assertEquals(0f, homeHeadingTranslation(0f, 14f, 300f, 80f, 700f, 700f, 1f, false, false, false), 0f)
        val scrolledOrigin = 14f - 300f
        assertEquals(100f, scrolledOrigin + homeHeadingTranslation(0f, 14f, 300f, 80f, 280f, 700f, 0f, true, false, false), 0f)
        // A very small landscape viewport clips at its top instead of putting text under IME.
        assertEquals(0f, 14f + homeHeadingTranslation(70f, 14f, 0f, 100f, 60f, 700f, 0f, true, true, false), 0f)
        assertEquals(0f, 14f + homeHeadingTranslation(70f, 14f, 0f, 100f, 0f, 700f, 0f, true, true, false), 0f)
    }
}
