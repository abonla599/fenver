package xyz.fenever.assistant.nativeapp.ui

import android.view.View
import android.view.WindowManager
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.SubcomposeLayout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import kotlin.math.roundToInt

/** Translate activity and dialog coordinates to the same physical screen space.
 * Insets and the keyboard need not share the same window origin. */
internal fun LayoutCoordinates.focusScreenRect(view: View): FocusRect? {
    if (!isAttached || size.width <= 0 || size.height <= 0) return null
    val screen = IntArray(2)
    val window = IntArray(2)
    view.getLocationOnScreen(screen)
    view.getLocationInWindow(window)
    val position = positionInWindow()
    if (!position.x.isFinite() || !position.y.isFinite()) return null
    val x = position.x.roundToInt() + screen[0] - window[0]
    val y = position.y.roundToInt() + screen[1] - window[1]
    return FocusRect(x, y, x + size.width, y + size.height)
}

private enum class FocusSlot { REACTION, BUBBLE, MENU }

/** A real modal window only supplies dim/back/accessibility isolation;
 * its contents are placed relative to the pressed message, never centered. */
@Composable
internal fun AnchoredMessageFocus(
    anchor: FocusRect, mine: Boolean, onClose: () -> Unit,
    reaction: @Composable () -> Unit,
    bubble: @Composable () -> Unit,
    menu: @Composable () -> Unit,
) {
    Dialog(onDismissRequest = onClose, properties = DialogProperties(
        usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        val dialogView = LocalView.current
        DisposableEffect(dialogView) {
            (dialogView.parent as? DialogWindowProvider)?.window?.let { window ->
                window.setWindowAnimations(0)
                window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
                window.setDimAmount(0.62f)
            }
            onDispose { }
        }
        val close by rememberUpdatedState(onClose)
        var viewport by remember { mutableStateOf<FocusRect?>(null) }
        val entry = remember { Animatable(0f) }
        LaunchedEffect(Unit) { entry.animateTo(1f, tween(150, easing = FastOutSlowInEasing)) }
        Box(Modifier.fillMaxSize().safeDrawingPadding()
            .onGloballyPositioned { viewport = it.focusScreenRect(dialogView) }) {
            // Only this sibling owns a blank tap. Content/scroll/controls
            // retain their own hit regions and cannot click through the modal.
            Box(Modifier.fillMaxSize().pointerInput(Unit) { detectTapGestures(onTap = { close() }) })
            viewport?.let { bounds ->
                val local = anchor.relativeTo(bounds.left, bounds.top)
                SubcomposeLayout(Modifier.fillMaxSize()) { constraints ->
                    val w = constraints.maxWidth
                    val h = constraints.maxHeight
                    if (w < 8 || h < 8) return@SubcomposeLayout layout(w, h) { }
                    val margin = minOf(10.dp.roundToPx(), w / 4, h / 8)
                    val gap = minOf(6.dp.roundToPx(), (h - 2 * margin) / 12)
                    val usableWidth = w - 2 * margin
                    val usableHeight = h - 2 * margin - 2 * gap
                    val reactionMax = (usableHeight / 3).coerceAtLeast(1)
                    val reactionRow = subcompose(FocusSlot.REACTION) {
                        Box(Modifier.graphicsLayer {
                            alpha = entry.value
                            scaleX = 0.96f + 0.04f * entry.value
                            scaleY = scaleX
                        }.pointerInput(Unit) { detectTapGestures(onTap = { }) }) { reaction() }
                    }.single().measure(Constraints(maxWidth = usableWidth, maxHeight = reactionMax))
                    val menuMax = ((usableHeight - reactionRow.height) * 2 / 3).coerceAtLeast(1)
                    val actionMenu = subcompose(FocusSlot.MENU) {
                        Box(Modifier.graphicsLayer { alpha = entry.value }
                            .pointerInput(Unit) { detectTapGestures(onTap = { }) }) { menu() }
                    }.single().measure(Constraints(maxWidth = minOf(208.dp.roundToPx(), usableWidth),
                        maxHeight = menuMax))
                    val bubbleBudget = (usableHeight - reactionRow.height - actionMenu.height).coerceAtLeast(1)
                    val focusWidth = local.width.coerceIn(1, usableWidth)
                    val selected = subcompose(FocusSlot.BUBBLE) {
                        Box(Modifier.pointerInput(Unit) { detectTapGestures(onTap = { }) }) { bubble() }
                    }.single().measure(Constraints(minWidth = focusWidth, maxWidth = focusWidth,
                        maxHeight = bubbleBudget))
                    val sizes = listOf(reactionRow, selected, actionMenu).map { FocusSize(it.width,it.height) }
                    val placed = placeMessageFocus(FocusSize(w,h), local, sizes[0], sizes[1], sizes[2], mine, margin, gap)
                    layout(w,h) {
                        // Bounded one-shot motion; the final position is pixel-exact.
                        // Read animation state during placement, not in measurement.
                        val maxShift = 120.dp.roundToPx()
                        val shift = ((local.top - placed.bubble.y).coerceIn(-maxShift,maxShift) *
                            (1f - entry.value)).roundToInt()
                        reactionRow.place(placed.reaction.x, placed.reaction.y + shift)
                        selected.place(placed.bubble.x, placed.bubble.y + shift)
                        actionMenu.place(placed.menu.x, placed.menu.y + shift)
                    }
                }
            }
        }
    }
}
