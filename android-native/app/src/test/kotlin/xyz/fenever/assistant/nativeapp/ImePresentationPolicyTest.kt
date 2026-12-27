package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ImePresentationPolicyTest {
    @Test fun openingIntentHandsOffToVisibleImeWithoutACollapse() {
        assertFalse(composerExpanded(false, false, false))
        assertTrue(composerExpanded(false, true, false))
        assertTrue(composerExpanded(true, true, false))
        assertTrue(composerExpanded(true, false, false))
        assertFalse(composerExpanded(false, false, false))
    }

    @Test fun expiredRequestCollapsesAndLateVisibilityStillWins() {
        assertTrue(IME_OPEN_REQUEST_TIMEOUT_MS in 1_000L..2_000L)
        assertTrue(composerExpanded(false, true, false))
        assertFalse(composerExpanded(false, false, false))
        assertTrue(composerExpanded(true, false, false))
    }

    @Test fun closingImeKeepsDraftExpandedButAnEmptyComposerCompacts() {
        assertTrue(composerExpanded(false, false, true))
        assertFalse(composerExpanded(false, false, false))
        assertFalse(composerExpanded(false, false, false))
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

    @Test fun viewportGrowthWhileTypingIsRetainedAcrossAReversal() {
        val cache = HomeImeViewportHeight()
        // If the deck is created with IME already visible (e.g. rotation),
        // its first measurement is a compact viewport, not the idle height.
        assertEquals(360, cache.resolve(760, 360, true))
        assertEquals(400, cache.resolve(760, 400, true))
        // A closing animation interrupted by reopening must not force the
        // costly deck back to its first compact measurement.
        assertEquals(400, cache.resolve(760, 340, true))
        assertEquals(400, cache.resolve(760, 380, true))
        assertEquals(440, cache.resolve(760, 440, true))
        assertEquals(440, cache.resolve(760, 400, true))
        // Width changes and truly idle geometry still reset the cache.
        assertEquals(320, cache.resolve(420, 320, true))
        assertEquals(300, cache.resolve(420, 300, false))
        assertEquals(300, cache.resolve(420, 200, true))
    }

    @Test fun oneProgressDrivesBothDirectionsAndIgnoresStaleFrameVisibility() {
        val progress = ImeVisualProgress()
        val insets = listOf(0, 40, 80, 160, 260, 320)
        val open = insets.map { progress.resolve(it, 0, 320, 160, true, false) }
        assertEquals(listOf(0f, .125f, .25f, .5f, .8125f, 1f), open)
        val close = insets.reversed().map { progress.resolve(it, 320, 0, 160, true, false) }
        assertEquals(open.reversed(), close)
        assertEquals(0f, progress.resolve(0, 0, 0, 160, true, false), 0f)
        assertEquals(1f, progress.resolve(320, 0, 320, 160, true, false), 0f)
        assertEquals(1f, progress.resolve(240, 320, 200, 160, true, false), 0f)
    }

    @Test fun interruptedReversalsRetainFullDistanceWithoutSnapping() {
        val progress = ImeVisualProgress()
        assertEquals(.375f, progress.resolve(120, 0, 320, 160, true, false), 0f)
        assertEquals(.375f, progress.resolve(120, 120, 0, 160, true, false), 0f)
        assertEquals(.3125f, progress.resolve(100, 120, 0, 160, true, false), 0f)
        assertEquals(.3125f, progress.resolve(100, 100, 320, 160, true, false), 0f)
        assertEquals(.5f, progress.resolve(160, 100, 320, 160, true, false), 0f)
        assertEquals(1f, progress.resolve(320, 100, 320, 160, true, false), 0f)
    }

    @Test fun resizeOnlyFallbackAndReducedMotion() {
        val progress = ImeVisualProgress()
        assertEquals(0f, progress.resolve(0, 0, 0, 160, false, false), 0f)
        assertEquals(1f, progress.resolve(0, 0, 0, 160, true, false), 0f)
        assertEquals(0f, progress.resolve(0, 0, 0, 160, false, false), 0f)
        assertEquals(1f, progress.resolve(40, 0, 320, 160, true, true), 0f)
        assertEquals(0f, progress.resolve(0, 320, 0, 160, true, true), 0f)
    }

    @Test fun pendingFocusDoesNotGrowComposerButDraftStaysExpanded() {
        assertEquals(0f, composerVisualProgress(false, 0f), 0f)
        assertEquals(0.5f, composerVisualProgress(false, 0.5f), 0f)
        assertEquals(1f, composerVisualProgress(true, 0f), 0f)
        assertEquals(0f, composerVisualProgress(false, 0f), 0f)
        val heights = (0..10).map { interpolateImePixel(48, 92, it / 10f) }
        assertEquals(48, heights.first())
        assertEquals(92, heights.last())
        assertTrue(heights.zipWithNext().all { (a, b) -> b > a })
    }

    @Test fun onlyRecommendationsFadeAndFocusOrRetainedDraftWins() {
        assertEquals(0.5f, homeImeRecommendationAlpha(.2f, false, false, false, true), 0f)
        assertEquals(0f, homeImeRecommendationAlpha(.5f, false, false, false, true), 0f)
        assertEquals(1f, homeImeRecommendationAlpha(0f, false, false, false, false), 0f)
        assertEquals(1f, homeImeRecommendationAlpha(1f, false, false, false, false), 0f)
        assertEquals(0f, homeImeRecommendationAlpha(0f, true, false, false, false), 0f)
        assertEquals(0f, homeImeRecommendationAlpha(0f, false, false, true, true), 0f)
        assertEquals(1f, homeImeRecommendationAlpha(1f, true, true, true, true), 0f)
        assertEquals(1f, homeQuickRowsSpaceAlpha(0f, 0f), 0f)
        assertEquals(.5f, homeQuickRowsSpaceAlpha(50f, 100f), 0f)
        assertEquals(0f, homeQuickRowsSpaceAlpha(100f, 100f), 0f)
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

    @Test fun animatedImeComposerAndHeadingAreReversibleTogether() {
        val progress = ImeVisualProgress()
        val samples = listOf(0, 20, 55, 100, 180, 260, 320)
        fun positions(insets: List<Int>, source: Int, target: Int): List<Pair<Int, Float>> =
            insets.map { inset ->
                val p = progress.resolve(inset, source, target, 160, true, false)
                val composerHeight = interpolateImePixel(48, 92, composerVisualProgress(false, p))
                val currentHeight = (700 - inset - (composerHeight - 48)).toFloat()
                val headingY = 14f + homeHeadingTranslation(200f, 14f, 0f, 60f,
                    currentHeight, 700f, 1f - p, true, true, false)
                val quickLoss = 700f - currentHeight
                if (quickLoss >= 80f) assertEquals(0f, homeQuickRowsSpaceAlpha(quickLoss, 80f), 0f)
                composerHeight to headingY
            }
        val opening = positions(samples, 0, 320)
        val closing = positions(samples.reversed(), 320, 0)
        assertEquals(opening.reversed(), closing)
        assertTrue(opening.zipWithNext().all { (before, after) ->
            after.first >= before.first && after.second <= before.second
        })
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
