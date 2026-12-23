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
