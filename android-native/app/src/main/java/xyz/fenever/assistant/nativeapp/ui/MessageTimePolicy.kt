package xyz.fenever.assistant.nativeapp.ui

import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.GregorianCalendar
import java.util.Locale
import java.util.TimeZone
import kotlin.math.abs

private val serverTime = Regex("(\\d{4})-(\\d{2})-(\\d{2})T(\\d{2}):(\\d{2}):(\\d{2})(?:\\.(\\d{1,6}))?(Z|[+-]\\d{2}:\\d{2})")

/** Parse only an explicit server UTC/offset instant. No clock fallback, no
 * naive local date, no session-created estimate. Android minSdk 24 safe. */
internal fun parseCanonicalMessageTime(value: String?): Long? {
    if (value == null || value.length !in 20..40) return null
    val groups = serverTime.matchEntire(value)?.groupValues ?: return null
    return runCatching {
        val year = groups[1].toInt()
        if (year !in 1970..9999) return null
        val offset = groups[8]
        val offsetMinutes = if (offset == "Z") 0 else {
            val h = offset.substring(1, 3).toInt()
            val m = offset.substring(4, 6).toInt()
            if (h > 14 || m > 59 || (h == 14 && m != 0)) return null
            (h * 60 + m) * if (offset[0] == '-') -1 else 1
        }
        val calendar = GregorianCalendar(TimeZone.getTimeZone("UTC"), Locale.ROOT).apply {
            clear()
            isLenient = false
            set(year, groups[2].toInt() - 1, groups[3].toInt(), groups[4].toInt(),
                groups[5].toInt(), groups[6].toInt())
            set(Calendar.MILLISECOND, groups[7].padEnd(3, '0').take(3).toInt())
        }
        calendar.timeInMillis - offsetMinutes * 60_000L
    }.getOrNull()
}

internal data class MessageTimeLabel(val date: String, val clock: String, val accessible: String)

internal fun messageTimeLabel(millis: Long?, zone: TimeZone, locale: Locale): MessageTimeLabel? {
    if (millis == null) return null
    fun format(pattern: String): String = SimpleDateFormat(pattern, locale).apply { timeZone = zone }
        .format(Date(millis))
    return MessageTimeLabel(format("MM-dd"), format("HH:mm"), format("yyyy-MM-dd HH:mm:ss z"))
}

internal enum class TimeRevealDragState { TRACKING, REVEALED, CANCELLED }

/** Passive, direction-locked gesture. A descendant's consumed movement wins,
 * as does vertical drag, rightward drag or an additional finger. */
internal class MessageTimeRevealDrag(private val touchSlop: Float,
                                     private val longPressTimeoutMs: Long) {
    var state = TimeRevealDragState.TRACKING
        private set

    fun update(totalX: Float, totalY: Float, movementConsumed: Boolean,
               fingers: Int, elapsedMs: Long): TimeRevealDragState {
        if (state == TimeRevealDragState.CANCELLED) return state
        if (movementConsumed || fingers != 1 || !totalX.isFinite() || !totalY.isFinite()) {
            state = TimeRevealDragState.CANCELLED
        } else if (state == TimeRevealDragState.TRACKING &&
            (elapsedMs < 0L || elapsedMs >= longPressTimeoutMs)) {
            // A stationary hold has already won the native long-press window.
            // A later swipe must not open a second interaction on that gesture.
            state = TimeRevealDragState.CANCELLED
        } else if (state == TimeRevealDragState.TRACKING) {
            val horizontal = abs(totalX)
            val vertical = abs(totalY)
            if (vertical >= touchSlop && vertical >= horizontal) state = TimeRevealDragState.CANCELLED
            else if (horizontal >= touchSlop && horizontal > vertical * 1.5f) {
                state = if (totalX < 0f) TimeRevealDragState.REVEALED else TimeRevealDragState.CANCELLED
            }
        }
        return state
    }

    fun cancel() { state = TimeRevealDragState.CANCELLED }
}
