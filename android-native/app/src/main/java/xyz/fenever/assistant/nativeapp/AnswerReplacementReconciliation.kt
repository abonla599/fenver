package xyz.fenever.assistant.nativeapp

/** Pure reconciliation predicate. Rows include exact metadata through their
 * equality operator. The caller must use owner-scoped fresh canonical GET,
 * validate server events with existing TaskResultScope and ensure its captured
 * account/session/screen and pre-operation snapshot are still current.
 * Failure must keep the original visible transcript and history lock. */
internal object AnswerReplacementReconciliation {
    internal data class Identity(
        val role: String, val content: String, val ref: String?, val messageId: String?,
        val serverEvent: Boolean = false,
        val plainReplacement: Boolean = false,
        val plainUser: Boolean = false,
        val provider: String? = null,
    )

    fun <Row> confirmed(before: List<Row>, after: List<Row>, userRef: String, oldAssistantRef: String,
                        oldRevision: String, returnedRevision: String?,
                        outcome: AnswerReplacementIntent.Terminal, editedContent: String? = null, identity: (Row) -> Identity): Boolean {
        if (outcome === AnswerReplacementIntent.Terminal.Unknown ||
            !RegenerationIntent.canonicalUuid(userRef) ||
            !RegenerationIntent.canonicalUuid(oldAssistantRef) || userRef == oldAssistantRef ||
            !oldRevision.matches(Regex("[0-9a-f]{64}")) ||
            returnedRevision?.matches(Regex("[0-9a-f]{64}")) != true) return false
        val old = before.map(identity)
        val fresh = after.map(identity)
        fun uniqueRefs(rows: List<Identity>): Boolean {
            val refs = rows.mapNotNull { it.ref?.takeIf(String::isNotBlank) }
            return refs.size == rows.size && refs.size == refs.toSet().size
        }
        if (!uniqueRefs(old) || !uniqueRefs(fresh)) return false
        val ordinary = old.filterNot { it.serverEvent }
        // Eligibility belongs to the last completed ordinary pair. No heuristic
        // grants it; the trusted GET supplied both refs. This checks consistency.
        val origin = ordinary.getOrNull(ordinary.size - 2) ?: return false
        val target = ordinary.lastOrNull() ?: return false
        if (origin.role != "user" || origin.ref != userRef || target.role != "assistant" ||
            target.ref != oldAssistantRef || !target.plainReplacement) return false
        if (editedContent != null && (!isSafeEditedText(editedContent) || editedContent == origin.content ||
            !origin.plainUser || origin.provider.isNullOrBlank())) return false
        val oldIds = old.mapNotNull { it.messageId }.toSet()
        val oldRefs = old.mapNotNull { it.ref }.toSet()

        var newUserRef: String? = null
        val newRef = when (outcome) {
            is AnswerReplacementIntent.Terminal.Completed -> {
                if (returnedRevision == oldRevision || outcome.messageId in oldIds || outcome.messageId in oldRefs ||
                    !RegenerationIntent.canonicalUuid(outcome.messageId)) return false
                val matches = fresh.filter { it.messageId == outcome.messageId }
                val answer = matches.singleOrNull() ?: return false
                val ref = answer.ref ?: return false
                if (answer.role != "assistant" || answer.serverEvent || !answer.plainReplacement ||
                    answer.content != outcome.text || !RegenerationIntent.canonicalUuid(ref) ||
                    ref == outcome.messageId || ref in oldRefs || ref in oldIds || fresh.any { it.ref == oldAssistantRef }) return false
                if (editedContent != null) {
                    val newOrigin = fresh.filterNot { it.serverEvent }.let { it.getOrNull(it.size - 2) } ?: return false
                    val replacementUserRef = newOrigin.ref ?: return false
                    if (!newOrigin.plainUser || newOrigin.role != "user" || newOrigin.messageId != null ||
                        newOrigin.provider != origin.provider || newOrigin.content != editedContent ||
                        !RegenerationIntent.canonicalUuid(replacementUserRef) ||
                        replacementUserRef in oldRefs || replacementUserRef in oldIds ||
                        replacementUserRef == ref || replacementUserRef == outcome.messageId ||
                        fresh.any { it.ref == userRef }) return false
                    newUserRef = replacementUserRef
                }
                ref
            }
            AnswerReplacementIntent.Terminal.Cancelled -> oldAssistantRef
            AnswerReplacementIntent.Terminal.Unknown -> return false
        }

        // Allow newly verified server events to arrive interleaved. Existing
        // events, ordinary rows, relative order, and metadata are not discardable.
        val relevant = after.zip(fresh).filterNot { (_, row) ->
            row.serverEvent && row.ref !in oldRefs && row.messageId !in oldIds
        }
        if (relevant.size != before.size) return false
        return before.indices.all { i ->
            val row = old[i]
            val (actual, actualIdentity) = relevant[i]
            if (row.ref == oldAssistantRef && outcome is AnswerReplacementIntent.Terminal.Completed)
                actualIdentity.ref == newRef
            else if (row.ref == userRef && newUserRef != null) actualIdentity.ref == newUserRef
            else before[i] == actual
        }
    }

    /** Only after confirmed() and owner/event validation: retain unchanged
     * local row identities. Reject absent or duplicate refs defensively instead
     * of associating unrelated presentation state with a fresh answer. */
    fun <Row> retainVerifiedRows(visible: List<Row>, projected: List<Row>,
                                 ref: (Row) -> String?): List<Row>? {
        fun unique(rows: List<Row>): Map<String, Row>? {
            val result = LinkedHashMap<String, Row>()
            for (row in rows) {
                val key = ref(row)?.takeIf { it.isNotBlank() } ?: return null
                if (result.containsKey(key)) return null
                result[key] = row
            }
            return result
        }
        val previous = unique(visible) ?: return null
        if (unique(projected) == null) return null
        return projected.map { previous[checkNotNull(ref(it))] ?: it }
    }
}
