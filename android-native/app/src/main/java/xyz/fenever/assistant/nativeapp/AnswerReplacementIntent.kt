package xyz.fenever.assistant.nativeapp

import java.util.UUID

internal const val ANSWER_REPLACEMENT_VERSION = "plain-text-sse-v2"
internal const val USER_EDIT_VERSION = "plain-text-edit-sse-v1"
internal const val CURRENT_CHAT_VERSION = "current-chat-text-sse-v1"
internal const val CURRENT_CHAT_EDIT_VERSION = "current-chat-edit-text-sse-v1"
internal const val CURRENT_CHAT_POLICY = "current-transcript-no-tools-no-memory"
internal fun isCurrentChatVersion(version: String) =
    version == CURRENT_CHAT_VERSION || version == CURRENT_CHAT_EDIT_VERSION
internal fun replacementVersion(edit: Boolean, fresh: Boolean): String =
    if (fresh) (if (edit) CURRENT_CHAT_EDIT_VERSION else CURRENT_CHAT_VERSION)
    else (if (edit) USER_EDIT_VERSION else ANSWER_REPLACEMENT_VERSION)

internal fun isSafeEditedText(content: String): Boolean {
    if (content.isBlank() || content != content.trim() || "[附件]" in content ||
        content.codePointCount(0, content.length) > 32_000) return false
    var i = 0
    while (i < content.length) {
        val ch = content[i++]
        if (Character.isHighSurrogate(ch)) {
            if (i >= content.length || !Character.isLowSurrogate(content[i++])) return false
        } else if (Character.isLowSurrogate(ch)) return false
    }
    return true
}

private fun quotedEditedText(content: String): String = buildString {
    append('"')
    for (ch in content) when (ch) {
        '"' , 92.toChar() -> { append(92.toChar()); append(ch) }
        else -> if (ch.code < 32) append("\\u" + ch.code.toString(16).padStart(4, '0')) else append(ch)
    }
    append('"')
}

internal data class AnswerReplacementTarget(val sessionId: String, val userMessageRef: String,
                                            val assistantMessageRef: String, val baseRevision: String)

/** A GET capability is not authorization by itself. This receipt is only
 * constructed from the exact scoped eligibility response, with the same
 * canonical history revision. The server remains the sole proof authority. */
internal class AnswerReplacementEligibility private constructor(
    val sessionId: String, val baseRevision: String, val userRef: String?, val assistantRef: String?, val version: String
) {
    val eligible: Boolean get() = userRef != null && assistantRef != null

    companion object {
        fun checked(sessionId: String, requestedRevision: String, version: String?,
                    eligible: Boolean?, returnedRevision: String?,
                    userRef: String?, assistantRef: String?, expectedVersion: String = ANSWER_REPLACEMENT_VERSION,
                    contextPolicy: String? = null): AnswerReplacementEligibility? {
            if (!RegenerationIntent.canonicalUuid(sessionId) ||
                !requestedRevision.matches(Regex("[0-9a-f]{64}")) ||
                expectedVersion !in setOf(ANSWER_REPLACEMENT_VERSION, USER_EDIT_VERSION, CURRENT_CHAT_VERSION, CURRENT_CHAT_EDIT_VERSION) ||
                (if (isCurrentChatVersion(expectedVersion)) contextPolicy != CURRENT_CHAT_POLICY else contextPolicy != null) ||
                version != expectedVersion || eligible == null ||
                returnedRevision != requestedRevision) return null
            if (eligible) {
                if (userRef == null || assistantRef == null || userRef == assistantRef ||
                    !RegenerationIntent.canonicalUuid(userRef) ||
                    !RegenerationIntent.canonicalUuid(assistantRef)) return null
            } else if (userRef != null || assistantRef != null) return null
            return AnswerReplacementEligibility(sessionId, requestedRevision, userRef, assistantRef, expectedVersion)
        }
    }
}

/** One opt-in operation. V2 contains exactly four identifiers; the independently
 * authorized edit route adds only the exact new user content. Neither can carry
 * old transcript, provider, or credentials, or fall back to ordinary send. */
internal class AnswerReplacementIntent(
    val sessionId: String,
    val userMessageRef: String,
    val assistantMessageRef: String,
    val baseRevision: String,
    operationId: String = UUID.randomUUID().toString(),
    val editedContent: String? = null,
    val contextPolicy: String? = null,
) {
    init {
        require(listOf(sessionId, userMessageRef, assistantMessageRef, operationId)
            .all { RegenerationIntent.canonicalUuid(it) })
        require(userMessageRef != assistantMessageRef)
        require(baseRevision.matches(Regex("[0-9a-f]{64}")))
        require(editedContent == null || isSafeEditedText(editedContent))
        require(contextPolicy == null || contextPolicy == CURRENT_CHAT_POLICY)
    }

    val target = AnswerReplacementTarget(sessionId, userMessageRef, assistantMessageRef, baseRevision)
    val body = "{\"operation_id\":\"$operationId\",\"user_message_ref\":\"$userMessageRef\",\"assistant_message_ref\":\"$assistantMessageRef\",\"base_revision\":\"$baseRevision\"" +
        (editedContent?.let { ",\"content\":" + quotedEditedText(it) } ?: "") +
        (contextPolicy?.let { ",\"context_policy\":" + quotedEditedText(it) } ?: "") + "}"
    val path = "/v1/sessions/$sessionId/regeneration/${replacementVersion(editedContent != null, contextPolicy != null)}/stream"

    class Frame(
        val type: String,
        val runId: String?,
        val seq: Long?,
        val eventId: String?,
        val userRef: String? = null,
        val messageId: String? = null,
        val status: String? = null,
        val text: String? = null,
        val fullText: String? = null,
        val retryable: Boolean? = null,
        val resumable: Boolean? = null,
    )

    // Only a fresh independent canonical GET, never these SSE values alone,
    // can publish. A cancelled result deliberately carries no partial text.
    internal sealed interface Terminal {
        class Completed(val messageId: String, val text: String) : Terminal
        data object Cancelled : Terminal
        data object Unknown : Terminal
    }

    private var started = false
    private var sealed = false
    private var active: RegenerationIntent.Request? = null
    private var cancelSent = false
    private var runId: String? = null
    private var assistantId: String? = null
    private var sequence = 0L
    private val received = StringBuilder()
    private var cancellationMarked = false
    private var terminal: Terminal? = null

    @Synchronized fun start(): RegenerationIntent.Request {
        check(!started && !sealed)
        started = true
        return RegenerationIntent.Request(path, body, null).also { active = it }
    }

    /** An explicit cursor resume is possible only after an accepted frame.
     * Never automatically resend the initial cursorless POST after ambiguity. */
    @Synchronized fun resume(): RegenerationIntent.Request {
        check(started && !sealed && active == null && runId != null && sequence > 0L)
        return RegenerationIntent.Request(path, body, "$runId:$sequence").also { active = it }
    }

    @Synchronized fun release(request: RegenerationIntent.Request) {
        if (active === request) active = null
    }

    @Synchronized fun seal() {
        if (!sealed) terminal = Terminal.Unknown
        sealed = true
        received.clear()
    }

    @Synchronized fun acceptHttpStatus(status: Int): Boolean {
        if (status != 200) {
            seal()
            return false
        }
        return true
    }

    /** Cancellation is explicit, once only, after the precise start frame.
     * A stop ACK is not a terminal proof; wait for an actual done then GET. */
    @Synchronized fun cancel(): RegenerationIntent.Request {
        check(started && !sealed && !cancelSent && runId != null)
        cancelSent = true
        return RegenerationIntent.Request("$path/cancel", body, null)
    }

    @Synchronized fun acceptCancelAck(status: String?, ackRunId: String?): Boolean {
        if (!cancelSent || status !in setOf("cancelled", "warning") ||
            ackRunId == null || ackRunId != runId) {
            seal()
            return false
        }
        return true
    }

    @Synchronized fun outcome(): Terminal? = terminal

    /** Validate shape before accepting a cursor. Unknown/tool/reasoning frames
     * and unsequenced cannot_resume end the local operation as unconfirmed.
     * Content is bounded and never applied to stored rows. */
    @Synchronized fun accept(request: RegenerationIntent.Request, frame: Frame): Boolean {
        fun invalid(): Nothing {
            seal()
            throw IllegalStateException("回答重生成状态未确认，请刷新会话；不要自动重发。")
        }

        if (active !== request || sealed) invalid()
        val rid = frame.runId ?: invalid()
        val seq = frame.seq ?: invalid()
        if (!RegenerationIntent.canonicalUuid(rid) || seq < 1 || frame.eventId != "$rid:$seq") invalid()
        if (runId == null) {
            val mid = frame.messageId ?: invalid()
            if (frame.type != "start" || seq != 1L || frame.userRef != userMessageRef ||
                !RegenerationIntent.canonicalUuid(mid) || mid == assistantMessageRef ||
                mid == userMessageRef || frame.text != null || frame.fullText != null ||
                frame.status != null) invalid()
            runId = rid
            assistantId = mid
        } else {
            if (rid != runId || (frame.userRef != null && frame.userRef != userMessageRef) ||
                (frame.messageId != null && frame.messageId != assistantId)) invalid()
            if (frame.type !in setOf("start", "content", "cancelled", "done", "error")) invalid()
            if (seq <= sequence) return false
            when (frame.type) {
                "start" -> invalid()
                "content" -> {
                    val text = frame.text ?: invalid()
                    if (cancellationMarked || frame.fullText != null || frame.status != null ||
                        text.length > MAX_UTF16 - received.length) invalid()
                    received.append(text)
                }
                "cancelled" -> {
                    if (cancellationMarked || frame.messageId != assistantId ||
                        frame.fullText == null || frame.fullText != received.toString() ||
                        frame.text != null || frame.status != null) invalid()
                    cancellationMarked = true
                }
                "done" -> {
                    if (frame.messageId != assistantId || frame.fullText == null ||
                        frame.fullText != received.toString() || frame.text != null ||
                        frame.resumable != false) invalid()
                    terminal = when (frame.status) {
                        "completed" -> {
                            if (cancellationMarked || frame.fullText.isBlank() ||
                                frame.fullText.codePointCount(0, frame.fullText.length) > MAX_ANSWER_CHARS)
                                invalid()
                            Terminal.Completed(checkNotNull(assistantId), frame.fullText)
                        }
                        "cancelled" -> {
                            if (!cancellationMarked) invalid()
                            Terminal.Cancelled
                        }
                        else -> invalid()
                    }
                    sealed = true
                    received.clear()
                }
                "error" -> {
                    if (frame.retryable != false || frame.text != null || frame.fullText != null)
                        invalid()
                    seal()
                }
            }
        }
        sequence = seq
        return true
    }

    private companion object {
        const val MAX_ANSWER_CHARS = 32_000
        const val MAX_UTF16 = 2 * MAX_ANSWER_CHARS
    }
}
