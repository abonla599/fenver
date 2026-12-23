package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp

/**
 * IME padding is owned by the chat viewport. This wrapper simply keeps the
 * empty-home geometry stable as that viewport shrinks; the current available
 * height clips its child, and the animated inset is read only on the layer.
 *
 * It keeps HomeDeckHost's state and recommendations mounted through an IME
 * open/close cycle. Invisible recommendations cannot receive touches or
 * accessibility actions (their independent interaction gate is disabled).
 */
@Composable
internal fun HomeImeViewport(
    typing: Boolean,
    interactive: Boolean,
    focusMode: Boolean = false,
    imeBottomPx: () -> Int,
    content: @Composable () -> Unit,
) {
    val heightCache = remember { HomeImeViewportHeight() }
    Layout(
        content = content,
        modifier = Modifier.fillMaxSize().clipToBounds().then(
            if (interactive) Modifier else Modifier.clearAndSetSemantics {},
        ),
    ) { measurables, constraints ->
        val width = constraints.maxWidth
        val viewportHeight = constraints.maxHeight
        val stableHeight = heightCache.resolve(width, viewportHeight, typing || focusMode)
        val child = measurables.single().measure(Constraints.fixed(width, stableHeight))
        val fadeDistance = 160.dp.toPx()
        layout(width, viewportHeight) {
            child.placeRelativeWithLayer(0, 0) {
                // No full-screen offscreen alpha buffer during IME motion.
                compositingStrategy = CompositingStrategy.ModulateAlpha
                alpha = if (focusMode) 1f else homeImeOpacity(typing, imeBottomPx(),
                    (stableHeight - viewportHeight).coerceAtLeast(0), fadeDistance)
            }
        }
    }
}
