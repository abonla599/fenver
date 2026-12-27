package xyz.fenever.assistant.nativeapp.ui

internal const val IME_OPEN_REQUEST_TIMEOUT_MS = 1_500L

/** One explicit intent opens the composer before the system IME animation.
 * A subsequent visible-inset signal takes over without changing the presentation. */
internal fun composerExpanded(
    imeVisible: Boolean,
    openingIme: Boolean,
    hasDraft: Boolean,
): Boolean = imeVisible || openingIme || hasDraft

/** Do not feed every shrinking keyboard viewport to the expensive home deck.
 * Layout owns this plain cache; it is not a Compose state or an animation clock. */
internal class HomeImeViewportHeight {
    private var width = -1
    private var idleHeight = 0

    fun resolve(currentWidth: Int, currentHeight: Int, typing: Boolean): Int {
        val safeHeight = currentHeight.coerceAtLeast(0)
        if (width != currentWidth || !typing || idleHeight == 0) {
            width = currentWidth
            idleHeight = safeHeight
        } else {
            // The first measurement may already include an open IME (e.g.
            // rotation). Remember later growth too, so reversing a closing
            // animation cannot shrink the stable deck back to that first frame.
            idleHeight = maxOf(idleHeight, safeHeight)
        }
        return idleHeight
    }
}

/** Translation of the single existing heading, not a second copy in an overlay.
 * Its original position is in a scrollable, stably measured deck. As recommendations
 * fade, interpolate toward the center of the currently visible viewport and compensate
 * for prior list scroll. No heading may extend under the composer by choice. */
internal fun homeHeadingTranslation(
    normalTranslationPx: Float,
    headingTopPx: Float,
    scrollPx: Float,
    headingHeightPx: Float,
    viewportHeightPx: Float,
    stableViewportHeightPx: Float,
    recommendationAlpha: Float,
    active: Boolean,
    compact: Boolean,
    retainedDraft: Boolean,
): Float {
    if (!active) return normalTranslationPx
    val fraction = 1f - recommendationAlpha.coerceIn(0f, 1f)
    val origin = headingTopPx - scrollPx
    val normalY = origin + normalTranslationPx
    val available = (viewportHeightPx - headingHeightPx).coerceAtLeast(0f)
    val stableCenter = (stableViewportHeightPx - headingHeightPx).coerceAtLeast(0f) * 0.5f
    // Track viewport loss immediately (including the initial expanded composer).
    // Multiplying viewport loss by opacity would make a compact heading move down
    // first, then up as the keyboard grows. Remove its idle deck offset separately.
    val loss = (stableViewportHeightPx - viewportHeightPx).coerceAtLeast(0f)
    val y = normalY + (stableCenter - normalY) * fraction - loss * 0.5f
    // A compact heading already sits above the idle center. During empty IME
    // movement it should never overshoot downward; a retained draft can center fully.
    val directedY = if (compact && !retainedDraft) minOf(normalY, y) else y
    return directedY.coerceIn(0f, available) - origin
}

/** Both directions use the same full keyboard distance. Once a window has supplied
 * real insets, its lagging layout-frame fallback must not re-open the visual
 * composer after the last closing pixel. The fallback remains in the logical gates. */
internal class ImeVisualProgress {
    private var hasReportedInset = false
    private var fullDistance = 0
    private var fullyVisible = false

    fun resolve(bottom: Int, source: Int, target: Int, fallbackDistance: Int,
                frameVisible: Boolean, reduceMotion: Boolean): Float {
        val actual = bottom.coerceAtLeast(0)
        val endpoint = maxOf(source, target, 0)
        if (actual > 0) hasReportedInset = true
        if (actual == 0 && endpoint == 0) {
            fullDistance = 0
            fullyVisible = false
            return if (!hasReportedInset && frameVisible) 1f else 0f
        }
        // Retain the full distance across reversals, whose animation source can
        // be a partially opened keyboard. Reset only at a settled endpoint.
        val settled = actual > 0 && source == actual && target == actual
        if (settled) fullDistance = actual
        else fullDistance = maxOf(fullDistance, endpoint)
        val visibleResize = fullyVisible && source > 0 && target > 0 && actual > 0
        val distance = fullDistance.takeIf { it > 0 } ?: fallbackDistance.coerceAtLeast(1)
        val progress = if (visibleResize) 1f else (actual.toFloat() / distance).coerceIn(0f, 1f)
        fullyVisible = progress >= 1f
        return if (reduceMotion && actual > 0) 1f else progress
    }
}

internal fun composerVisualProgress(hasDraft: Boolean, imeProgress: Float): Float =
    if (hasDraft) 1f else imeProgress.coerceIn(0f, 1f)

internal fun interpolateImePixel(from: Int, to: Int, fraction: Float): Int =
    kotlin.math.round(from + (to - from) * fraction.coerceIn(0f, 1f)).toInt()

/** Recommendations fade out before the viewport's greeting approaches them,
 * and only return near the fully compact composer. No second tween. */
internal fun homeImeRecommendationAlpha(progress: Float, headingOnly: Boolean,
                                        focusMode: Boolean, reduceMotion: Boolean, typing: Boolean): Float =
    when {
        focusMode -> 1f
        headingOnly || (typing && reduceMotion) -> 0f
        !typing -> 1f
        else -> (1f - 2.5f * progress.coerceIn(0f, 1f)).coerceIn(0f, 1f)
    }

/** Fade a bottom-anchored group before its upward translation could collide with
 * the compact deck. Preserve full opacity at rest even on short screens. */
internal fun homeQuickRowsSpaceAlpha(lostViewportPx: Float, idleGapPx: Float): Float =
    (1f - lostViewportPx.coerceAtLeast(0f) / idleGapPx.coerceAtLeast(1f)).coerceIn(0f, 1f)
