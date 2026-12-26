package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.util.Locale
import java.util.TimeZone

/** Observe Final pass only. Do not consume down, movement or up; a nested
 * horizontal attachment/code scroller and the vertical LazyColumn still own
 * their normal gestures. Only an otherwise idle left drag reveals history. */
internal fun Modifier.messageTimeReveal(enabled: Boolean, scopeKey: Any,
                                        onReveal: (Boolean) -> Unit): Modifier =
    if (!enabled) this else pointerInput(scopeKey) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Final)
            val gesture = MessageTimeRevealDrag(viewConfiguration.touchSlop,
                viewConfiguration.longPressTimeoutMillis)
            var revealed = false
            try {
                while (true) {
                    val event = awaitPointerEvent(PointerEventPass.Final)
                    val change = event.changes.firstOrNull { it.id == down.id } ?: break
                    if (!change.pressed) break
                    val displacement = change.position - down.position
                    val moved = change.position != change.previousPosition
                    val phase = gesture.update(displacement.x, displacement.y,
                        movementConsumed = moved && change.isConsumed,
                        fingers = event.changes.count { it.pressed },
                        elapsedMs = maxOf(change.uptimeMillis, android.os.SystemClock.uptimeMillis()) - down.uptimeMillis)
                    if (phase == TimeRevealDragState.CANCELLED) break
                    if (!revealed && phase == TimeRevealDragState.REVEALED) {
                        revealed = true
                        onReveal(true)
                    }
                }
            } finally {
                gesture.cancel()
                if (revealed) onReveal(false)
            }
        }
    }

/** A small reserved gutter; unknown old timestamps are blank, not fabricated. */
@Composable
internal fun MessageTimeGutter(millis: Long?) {
    val zone = TimeZone.getDefault()
    val locale = Locale.getDefault()
    val label = remember(millis, zone.id, locale) { messageTimeLabel(millis, zone, locale) }
    Box(Modifier.width(76.dp).padding(start = 8.dp, top = 8.dp),
        contentAlignment = Alignment.TopEnd) {
        if (label != null) {
            Text("${label.date}\n${label.clock}", fontSize = 11.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.End,
                maxLines = 2, overflow = TextOverflow.Ellipsis,
                modifier = Modifier.semantics { contentDescription = label.accessible })
        }
    }
}
