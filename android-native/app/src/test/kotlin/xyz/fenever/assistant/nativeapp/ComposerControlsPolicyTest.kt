package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ComposerControlsPolicyTest {
    @Test fun narrowComposerKeepsTapTargetsAndLeavesSpaceForItsText() {
        val narrow = composerControlsMetrics(296)
        val normal = composerControlsMetrics(380)
        assertTrue(narrow.iconDp < normal.iconDp)
        assertTrue(narrow.horizontalPaddingDp < normal.horizontalPaddingDp)
        assertTrue(narrow.gapDp < normal.gapDp)
        // Compact composer: two 48dp controls + side/spacing budget; body stays usable.
        for (width in listOf(240, 272, 296, 335, 336, 390, 600)) {
            val m = composerControlsMetrics(width)
            val textWidth = width - 2 * 48 - 2 * m.horizontalPaddingDp - 2 * m.gapDp
            assertTrue(textWidth >= 100)
            assertTrue(m.iconDp in 22..24)
            assertTrue(m.visualDiameterDp in 38..40)
            assertTrue(m.visualDiameterDp < 48)
        }
    }

    @Test fun wideComposerDoesNotMakeControlsGrowIndefinitely() {
        assertEquals(composerControlsMetrics(390), composerControlsMetrics(600))
        assertEquals(composerControlsMetrics(600), composerControlsMetrics(1080))
    }
}
