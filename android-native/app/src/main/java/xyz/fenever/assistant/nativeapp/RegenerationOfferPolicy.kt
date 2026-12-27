package xyz.fenever.assistant.nativeapp

/**
 * A local presentation filter, not authority to send a paid request. Only the
 * server can prove private receipts, authorize the provider and reserve a run.
 * The limits match plain-text-v1 ingress (Python counts Unicode code points).
 */
internal data class RegenerationOfferRow(
    val role: String,
    val content: String,
    val messageRef: String?,
    val messageId: String? = null,
    val sourceProviderId: String? = null,
    val hasUnsupportedMetadata: Boolean = false,
    val taskResultId: String? = null,
    val automationId: String? = null,
    val automationEventId: String? = null,
)

internal object RegenerationOfferPolicy {
    private const val MAX_CHAT_MESSAGES = 50
    private const val MAX_MESSAGE_CHARS = 32_000
    private const val MAX_PROVIDER_ID_CHARS = 256

    private fun fits(value: String, limit: Int) =
        value.codePointCount(0, value.length) <= limit

    /** The caller still must validate canonical task/automation scope before
     * publishing this result and bind the one-use history revision separately.
     */
    fun retryRef(sessionId: String, capabilitySessionId: String?, revision: String?,
                 rows: List<RegenerationOfferRow>): String? {
        if (capabilitySessionId != sessionId || !RegenerationIntent.canonicalUuid(sessionId) ||
            revision?.matches(Regex("[0-9a-f]{64}")) != true) return null
        val refs = HashSet<String>()
        var count = 0
        var last: RegenerationOfferRow? = null
        for (row in rows) {
            if (!row.messageRef.isNullOrBlank() && !refs.add(row.messageRef)) return null
            val marked = row.taskResultId != null || row.automationId != null ||
                row.automationEventId != null
            if (marked) {
                val task = !row.taskResultId.isNullOrBlank() &&
                    row.automationId == null && row.automationEventId == null
                val automation = row.taskResultId == null &&
                    !row.automationId.isNullOrBlank() && !row.automationEventId.isNullOrBlank()
                if (!(task || automation) || row.role != "assistant" ||
                    row.messageRef.isNullOrBlank() || row.messageId != row.messageRef ||
                    row.hasUnsupportedMetadata || row.content.isBlank()) return null
                continue
            }
            if (row.role != "user" && row.role != "assistant") return null
            if (++count > MAX_CHAT_MESSAGES || !fits(row.content, MAX_MESSAGE_CHARS) ||
                row.hasUnsupportedMetadata || "[附件]" in row.content) return null
            last = row
        }
        val target = last ?: return null
        val ref = target.messageRef ?: return null
        val provider = target.sourceProviderId ?: return null
        return ref.takeIf { target.role == "user" && target.content.isNotBlank() &&
            RegenerationIntent.canonicalUuid(it) && provider.isNotBlank() &&
            fits(provider, MAX_PROVIDER_ID_CHARS) }
    }
}
