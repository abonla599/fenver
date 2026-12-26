package xyz.fenever.assistant.nativeapp.ui

internal enum class MessagePressState { TRACKING, MENU_OPENED, CANCELLED }

/** One finger, stationary within the native touch slop, until the hold timer.
 * Even a horizontal movement that nobody consumes retires the menu gesture.
 * The timestamp gesture is direction-locked separately; crossing its horizontal
 * threshold necessarily crosses this radial threshold. */
internal class MessagePressPolicy(private val touchSlop: Float) {
    var state = MessagePressState.TRACKING
        private set

    fun update(totalX: Float, totalY: Float, movementConsumed: Boolean,
               fingers: Int, pressed: Boolean, outOfBounds: Boolean): MessagePressState {
        if (state != MessagePressState.TRACKING) return state
        if (!pressed || fingers != 1 || movementConsumed || outOfBounds ||
            !totalX.isFinite() || !totalY.isFinite() ||
            totalX * totalX + totalY * totalY >= touchSlop * touchSlop) cancel()
        return state
    }

    fun timeout(): Boolean {
        if (state != MessagePressState.TRACKING) return false
        state = MessagePressState.MENU_OPENED
        return true
    }

    fun cancel() { state = MessagePressState.CANCELLED }
}
