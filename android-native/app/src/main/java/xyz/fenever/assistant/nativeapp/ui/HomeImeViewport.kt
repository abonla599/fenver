package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.unit.Constraints

internal data class HomeImeGeometry(val viewportHeight: Int = 0, val stableHeight: Int = 0)

/** Value reads belong exclusively to the deck's graphics layers. The parent keeps
 * measuring the same child constraints as the keyboard moves; only the heading
 * translation and recommendation opacity observe the actual clipping height. */
internal class HomeImeLayers(
    private val geometry: State<HomeImeGeometry>,
    private val typing: Boolean,
    private val headingOnly: Boolean,
    val focusMode: Boolean,
    private val reduceMotion: Boolean,
    private val imeProgress: () -> Float,
) {
    val keepsStartersMounted: Boolean get() = typing || headingOnly

    fun recommendationOpacity(): Float {
        return homeImeRecommendationAlpha(imeProgress(), headingOnly, focusMode, reduceMotion, typing)
    }

    // Keep all quick rows together above the composer; clipping must not reveal
    // suggestions one at a time while the keyboard still occupies space.
    fun quickRowsTranslation(): Float {
        val current = geometry.value
        return -(current.stableHeight - current.viewportHeight).coerceAtLeast(0).toFloat()
    }

    fun quickRowsOpacity(idleGapPx: Float): Float =
        minOf(recommendationOpacity(),
            homeQuickRowsSpaceAlpha(-quickRowsTranslation(), idleGapPx))

    fun headingTranslation(normalPx: Float, topPx: Float, scrollPx: Float,
                           heightPx: Float, compact: Boolean): Float {
        val current = geometry.value
        return homeHeadingTranslation(normalPx, topPx, scrollPx, heightPx, current.viewportHeight.toFloat(),
            current.stableHeight.toFloat(), if (headingOnly) 0f else 1f - imeProgress(),
            active = !focusMode && (typing || headingOnly), compact = compact, retainedDraft = headingOnly)
    }

}

/** IME padding is already owned by the chat viewport. Clip the stable deck to the
 * available height; keep the single existing heading visible, reposition it above
 * the composer, and hide only recommendation content/interaction. */
@Composable
internal fun HomeImeViewport(
    typing: Boolean,
    headingOnly: Boolean,
    focusMode: Boolean = false,
    reduceMotion: Boolean = false,
    imeProgress: () -> Float,
    content: @Composable (HomeImeLayers) -> Unit,
) {
    val heightCache = remember { HomeImeViewportHeight() }
    val geometry = remember { mutableStateOf(HomeImeGeometry()) }
    val latestProgress = rememberUpdatedState(imeProgress)
    val layers = remember(typing, headingOnly, focusMode, reduceMotion) {
        HomeImeLayers(geometry, typing, headingOnly, focusMode, reduceMotion) {
            latestProgress.value()
        }
    }
    Layout(
        content = { content(layers) },
        modifier = Modifier.fillMaxSize().clipToBounds(),
    ) { measurables, constraints ->
        val width = constraints.maxWidth
        val viewportHeight = constraints.maxHeight
        val stableHeight = heightCache.resolve(width, viewportHeight, typing || headingOnly || focusMode)
        val child = measurables.single().measure(Constraints.fixed(width, stableHeight))
        layout(width, viewportHeight) {
            // This changes only layer observers. No composition reads these pixels.
            geometry.value = HomeImeGeometry(viewportHeight, stableHeight)
            child.placeRelative(0, 0)
        }
    }
}
