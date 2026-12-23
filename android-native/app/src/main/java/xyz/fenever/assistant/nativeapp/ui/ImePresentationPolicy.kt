package xyz.fenever.assistant.nativeapp.ui

internal const val IME_OPEN_REQUEST_TIMEOUT_MS = 1_500L

/** One explicit intent opens the composer before the system IME animation.
 * A subsequent visible-inset signal takes over without changing the presentation. */
internal fun composerExpanded(
    imeVisible: Boolean,
    openingIme: Boolean,
    hasText: Boolean,
    busy: Boolean,
): Boolean = imeVisible || openingIme || hasText || busy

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
        }
        return if (typing) maxOf(idleHeight, safeHeight) else safeHeight
    }
}

/** Drive opacity from the actual animated bottom inset, not a second timer.
 * A resize-only ROM without inset reporting can still fade on viewport loss.
 * Ignore a small pre-IME composer expansion (one row) in that fallback. */
internal fun homeImeOpacity(
    typing: Boolean,
    imeBottomPx: Int,
    viewportLossPx: Int,
    fadeDistancePx: Float,
): Float {
    if (!typing) return 1f
    val distance = fadeDistancePx.coerceAtLeast(1f)
    val obstruction = if (imeBottomPx > 0) imeBottomPx.toFloat()
        // Allow roughly one expanded composer row before fading. On a resize-only
        // ROM this still interpolates continuously rather than toggling at a cutoff.
        else (viewportLossPx.toFloat() - distance * 0.5f).coerceAtLeast(0f)
    return (1f - obstruction / distance).coerceIn(0f, 1f)
}

/** Only recommendations dim. A selected recommendation uses its independent focus
 * overlay against the unchanged deck; hardware input / a retained draft hide starters. */
internal fun homeRecommendationOpacity(
    typing: Boolean,
    headingOnly: Boolean,
    focusMode: Boolean,
    reduceMotion: Boolean,
    imeBottomPx: Int,
    viewportLossPx: Int,
    fadeDistancePx: Float,
): Float = when {
    focusMode -> 1f
    headingOnly || (typing && reduceMotion) -> 0f
    else -> homeImeOpacity(typing, imeBottomPx, viewportLossPx, fadeDistancePx)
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
