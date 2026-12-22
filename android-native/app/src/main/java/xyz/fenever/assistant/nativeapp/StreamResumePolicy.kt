package xyz.fenever.assistant.nativeapp

/** A paid initial POST cannot be repeated just because its response was lost.
 * Only a structurally valid server cursor for this run permits another POST. */
internal data class StreamFrameIdentity(val runId: String, val cursor: String?)

internal object StreamResumePolicy {
    // Current backend uses UUIDs; accept older opaque safe identifiers as well.
    private val runIdentifier = Regex("[A-Za-z0-9_-]{1,128}")

    /** An absent identity/cursor can be legacy or a connection-level terminal
     * frame. An explicitly present invalid/conflicting identity is never safe. */
    fun frameIdentity(boundRun: String, eventId: String?, reportedPresent: Boolean,
                      reportedRun: String?): StreamFrameIdentity? {
        val reported = if (reportedPresent) {
            if (reportedRun == null || !runIdentifier.matches(reportedRun)) return null
            reportedRun
        } else null
        val fromCursor = if (eventId != null) {
            val candidate = eventId.substringBeforeLast(':', "")
            if (!runIdentifier.matches(candidate) || cursorFor(candidate, eventId) == null)
                return null
            candidate
        } else null
        if (reported != null && fromCursor != null && reported != fromCursor) return null
        val candidate = reported ?: fromCursor
        if (boundRun.isNotEmpty() && candidate != null && boundRun != candidate) return null
        return StreamFrameIdentity(boundRun.ifEmpty { candidate.orEmpty() }, eventId)
    }

    fun cursorFor(runId: String, eventId: String?): String? {
        if (runId.isEmpty() || eventId.isNullOrEmpty()) return null
        val colon = eventId.lastIndexOf(':')
        if (colon <= 0 || eventId.substring(0, colon) != runId) return null
        val sequence = eventId.substring(colon + 1)
        if (sequence.isEmpty() || sequence.any { it !in '0'..'9' } ||
            sequence.toLongOrNull()?.let { it >= 0 } != true) return null
        return eventId
    }

    fun isNewerCursor(runId: String, previous: String?, candidate: String): Boolean {
        val next = cursorFor(runId, candidate) ?: return false
        val last = cursorFor(runId, previous) ?: return true
        return next.substringAfterLast(':').toLong() > last.substringAfterLast(':').toLong()
    }

    fun canResume(runId: String, eventId: String?, resumable: Boolean,
                  attempts: Int, maxAttempts: Int): Boolean =
        resumable && attempts < maxAttempts && cursorFor(runId, eventId) != null
}
