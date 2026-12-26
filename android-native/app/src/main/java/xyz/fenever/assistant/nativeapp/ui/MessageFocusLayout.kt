package xyz.fenever.assistant.nativeapp.ui

/** Screen-pixel rectangle of the actual visible message surfaces, not the
 * list cell or role label. Pure geometry keeps placement independently testable. */
internal data class FocusRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width get() = right - left
    val height get() = bottom - top
    fun union(other: FocusRect) = FocusRect(minOf(left, other.left), minOf(top, other.top),
        maxOf(right, other.right), maxOf(bottom, other.bottom))
    fun relativeTo(x: Int, y: Int) = FocusRect(left - x, top - y, right - x, bottom - y)
}

internal data class FocusSize(val width: Int, val height: Int)
internal data class FocusPoint(val x: Int, val y: Int)
internal data class FocusPlacement(val reaction: FocusPoint, val bubble: FocusPoint, val menu: FocusPoint)

/** Preserve the original bubble's left/right edge and y when there is room.
 * Otherwise move the entire stack only as far as the safe viewport requires.
 * Callers measure each child within the available vertical/horizontal budget. */
internal fun placeMessageFocus(
    viewport: FocusSize, anchor: FocusRect, reaction: FocusSize, bubble: FocusSize,
    menu: FocusSize, mine: Boolean, margin: Int, gap: Int,
): FocusPlacement {
    require(viewport.width > 0 && viewport.height > 0 && margin >= 0 && gap >= 0)
    require(listOf(reaction, bubble, menu).all { it.width > 0 && it.height > 0 })
    val totalHeight = reaction.height + gap + bubble.height + gap + menu.height
    require(totalHeight <= viewport.height - 2 * margin)
    fun clampX(desired: Int, width: Int) =
        desired.coerceIn(margin, (viewport.width - margin - width).coerceAtLeast(margin))
    val top = (anchor.top - reaction.height - gap)
        .coerceIn(margin, viewport.height - margin - totalHeight)
    val bubbleX = clampX(if (mine) anchor.right - bubble.width else anchor.left, bubble.width)
    fun alignedX(width: Int) = clampX(if (mine) bubbleX + bubble.width - width else bubbleX, width)
    val bubbleY = top + reaction.height + gap
    return FocusPlacement(FocusPoint(alignedX(reaction.width), top), FocusPoint(bubbleX, bubbleY),
        FocusPoint(alignedX(menu.width), bubbleY + bubble.height + gap))
}

/** No Compose state is written during ordinary message scrolling. Only the
 * explicitly opened menu captures one immutable snapshot. */
internal class MessageFocusAnchorTracker {
    var body: FocusRect? = null
    var attachments: FocusRect? = null
    fun snapshot(hasBody: Boolean, hasAttachments: Boolean): FocusRect? {
        val a = body.takeIf { hasBody }
        val b = attachments.takeIf { hasAttachments }
        return when {
            a != null && b != null -> a.union(b)
            else -> a ?: b
        }
    }
}
