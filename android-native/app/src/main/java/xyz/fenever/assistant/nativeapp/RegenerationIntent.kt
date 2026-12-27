package xyz.fenever.assistant.nativeapp

import java.util.UUID

/** New versioned wire intent, not ordinary send and not a legacy history PUT.
 * UUIDs are canonical server row IDs. Keeping the body immutable guarantees
 * that a resume/cancel never reconstructs context from editable UI text. */
internal class RegenerationIntent(
    val sessionId: String,
    val userMessageRef: String,
    baseRevision: String,
    operationId: String = UUID.randomUUID().toString(),
) {
    companion object {
        fun canonicalUuid(value: String): Boolean = runCatching {
            UUID.fromString(value).let { it.toString() == value && it.version() == 4 && it.variant() == 2 }
        }.getOrDefault(false)
    }

    init {
        require(canonicalUuid(sessionId) && canonicalUuid(userMessageRef) && canonicalUuid(operationId))
        require(baseRevision.matches(Regex("[0-9a-f]{64}")))
    }

    // Precisely three ASCII fields. No local transcript, provider, credentials,
    // message content or client-chosen context digest can enter this payload.
    internal val body = "{\"operation_id\":\"$operationId\",\"user_message_ref\":\"$userMessageRef\",\"base_revision\":\"$baseRevision\"}"
    internal val path = "/v1/sessions/$sessionId/regeneration/plain-text-v1/stream"

    internal class Request internal constructor(val path: String, val body: String, val lastEventId: String?)

    private var started = false
    private var sealed = false
    private var active: Request? = null
    private var cancelled = false
    private var runId: String? = null
    private var cancelAckRun: String? = null
    private var assistantMessageId: String? = null
    private var sequence: Long = 0

    /** A missing initial HTTP response is not evidence that the POST was unsent.
     * No second cursorless request is available, even after close or IOException. */
    @Synchronized fun start(): Request {
        check(!started && !sealed)
        started = true
        return Request(path, body, null).also { active = it }
    }

    /** The only explicit resume is based on an already accepted server frame.
     * This class has no automatic backoff/retry loop, nor arbitrary cursor input. */
    @Synchronized fun resume(): Request {
        check(started && !sealed && active == null && runId != null && sequence > 0)
        return Request(path, body, "$runId:$sequence").also { active = it }
    }

    @Synchronized fun release(request: Request) {
        if (active === request) active = null
    }

    @Synchronized fun seal() { sealed = true }

    /** The dedicated protocol cannot distinguish feature disabled, stale and
     * unrecoverable buffer failures by launching a fallback. Seal on every
     * non-success HTTP response, including conflict/expiry/not-found. */
    @Synchronized fun acceptHttpStatus(status: Int): Boolean {
        if (status !in 200..299) {
            sealed = true
            return false
        }
        return true
    }

    /** Independently scoped stop, once only. Delivery uncertain means refresh,
     * not a second cancel or an invocation of the ordinary stream endpoint. */
    @Synchronized fun cancel(): Request {
        check(started && !sealed && !cancelled)
        cancelled = true
        return Request("$path/cancel", body, null)
    }

    @Synchronized fun acceptCancelAck(status: String?, ackRunId: String?): Boolean {
        if (!cancelled || (status != "cancelled" && status != "warning") ||
            ackRunId == null || !canonicalUuid(ackRunId) ||
            (runId != null && runId != ackRunId) || (cancelAckRun != null && cancelAckRun != ackRunId))
            return false
        cancelAckRun = ackRunId
        return true
    }

    /** Called only on a complete SSE frame from this bounded HTTP reader.
     * First receipt must identify the precise existing user row. Thereafter
     * run ID and cursor remain monotonic even when content frames coalesce. */
    @Synchronized fun accept(request: Request, eventId: String?, type: String,
                             reportedRun: String?, seq: Long?, reportedUser: String?,
                             reportedMessage: String? = null, reportedStatus: String? = null): Boolean {
        fun invalid(): Nothing {
            sealed = true
            throw IllegalStateException("重生成的运行身份未确认，请刷新会话。")
        }
        if (active !== request || sealed) invalid()
        if (type !in setOf("start", "thinking", "content", "cancelled", "done", "error")) invalid()
        if (reportedRun == null || !canonicalUuid(reportedRun) || seq == null || seq <= 0L ||
            eventId != "$reportedRun:$seq") invalid()
        if (runId == null) {
            if (type != "start" || seq != 1L || reportedUser != userMessageRef ||
                (cancelAckRun != null && reportedRun != cancelAckRun) ||
                reportedMessage == null || !canonicalUuid(reportedMessage)) invalid()
            runId = reportedRun
            assistantMessageId = reportedMessage
        } else {
            if (reportedRun != runId || (reportedUser != null && reportedUser != userMessageRef) ||
                (reportedMessage != null && reportedMessage != assistantMessageId)) invalid()
            if (seq <= sequence) return false
            if (type == "start") invalid()
        }
        if (type in setOf("cancelled", "done") && reportedMessage != assistantMessageId) invalid()
        if (type == "done" && reportedStatus !in setOf("completed", "cancelled")) invalid()
        sequence = seq
        if (type == "done" || type == "error") sealed = true
        return true
    }
}
