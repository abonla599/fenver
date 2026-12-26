package xyz.fenever.assistant.nativeapp.ui

/** One exact mounted conversation's scroll intent. Main-dispatcher owned.
 * Content growth, a long visible tail, stream completion and idle layout
 * changes do not grant consent to take a reading user back to the bottom. */
internal class ChatScrollFollowPolicy {
    private var programmatic = 0
    private var manualMotion = false
    private var towardTail = false
    var following: Boolean = true
        private set
    var revision: Long = 0
        private set

    /** Normal chronological LazyColumn: positive finger movement goes back
     * through history, negative movement goes toward the newest content. */
    fun userDrag(deltaY: Float) {
        if (!deltaY.isFinite() || deltaY == 0f) return
        revision++
        manualMotion = true
        following = false
        towardTail = deltaY < 0f
    }

    /** Fallback for accessibility, mouse/keyboard, or a native scroll not
     * observed by the nested drag observer. Never treats our own scroll
     * commands as user gestures. */
    fun observeScrollStarted() {
        if (programmatic != 0 || manualMotion) return
        revision++
        manualMotion = true
        following = false
        towardTail = true // direction unknown; only actual tail at idle can resume
    }

    fun observeScrollStopped(atTail: Boolean) {
        if (!manualMotion || programmatic != 0) return
        following = towardTail && atTail
        manualMotion = false
        towardTail = false
    }

    /** Clicking return-to-bottom or visibly accepting an explicit new send. */
    fun requestFollow() {
        revision++
        following = true
        manualMotion = false
        towardTail = false
    }

    /** A slow send's eventual local receipt must not undo a later user drag.
     * Relay/automatic sends have no such authority and never call this. */
    fun requestFollowIfUnchanged(expected: Long): Boolean {
        if (revision != expected) return false
        requestFollow()
        return true
    }

    fun allowsAutomatic(scrollInProgress: Boolean): Boolean =
        following && !manualMotion && !scrollInProgress && programmatic == 0

    /** Programmatic ownership is synchronous, including finally/cancellation.
     * An explicit jump may replace a fling; drag input still retires following. */
    fun beginProgrammatic(scrollInProgress: Boolean, explicitJump: Boolean = false): Boolean {
        if (!following || manualMotion || programmatic != 0 || (scrollInProgress && !explicitJump)) return false
        programmatic++
        return true
    }

    fun endProgrammatic() {
        check(programmatic > 0)
        programmatic--
    }
}
