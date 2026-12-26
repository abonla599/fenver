package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Long press has the same down ownership as detectTapGestures (a tap on
 * content is not a blank-area tap), but also cancels on unconsumed movement.
 * Let child and ancestor scrolling arbitrate in Main, observe movement in
 * Final, and never consume drag motion before a genuine stationary hold. */
internal fun Modifier.messageLongPress(scopeKey: Any, onLongPress: () -> Unit): Modifier =
    pointerInput(scopeKey) {
        val slop = viewConfiguration.touchSlop
        val holdMs = viewConfiguration.longPressTimeoutMillis
        coroutineScope {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = true, pass = PointerEventPass.Main)
                // Prevent blank-tap dismissal, as the previous tap detector did.
                // Scrollables may still acquire movement after the down event.
                down.consume()
                val press = MessagePressPolicy(slop)
                val timer = launch {
                    delay(holdMs)
                    if (press.timeout()) onLongPress()
                }
                try {
                    while (true) {
                        val event = awaitPointerEvent(PointerEventPass.Final)
                        val change = event.changes.firstOrNull { it.id == down.id } ?: break
                        val delta = change.position - down.position
                        val moved = change.position != change.previousPosition
                        val phase = press.update(delta.x, delta.y,
                            movementConsumed = moved && change.isConsumed,
                            fingers = event.changes.count { it.pressed }, pressed = change.pressed,
                            outOfBounds = change.position.x < -slop || change.position.y < -slop ||
                                change.position.x > size.width + slop || change.position.y > size.height + slop)
                        if (phase == MessagePressState.CANCELLED) break
                        if (phase == MessagePressState.MENU_OPENED) change.consume()
                        if (!change.pressed) break
                    }
                } finally {
                    press.cancel()
                    timer.cancel()
                }
            }
        }
    }
