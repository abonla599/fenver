package xyz.fenever.assistant.nativeapp.ui

/** A reference cannot silently retarget another row or a changed identity. */
private fun sameReplyTargetIdentity(prior: UiMsg, current: UiMsg): Boolean =
    prior.messageRef == current.messageRef && prior.role == current.role &&
        prior.content == current.content && prior.messageId == current.messageId &&
        prior.taskResultId == current.taskResultId && prior.automationId == current.automationId &&
        prior.automationEventId == current.automationEventId

/** A local quote row is pending only when it came from the accepted local
 * send path. A legacy canonical row with no ref is not a new local send. */
private fun pendingQuotedUser(row: UiMsg): Boolean = row.role == "user" &&
    row.messageRef == null && row.localSend != null && row.localSend.phase != LocalSendPhase.CANONICAL

/** No adjacent-message inference: the server owns reply_to and each confirmed
 * message reference. A locally accepted user intent can appear as pending
 * until the quoted turn's canonical read succeeds. */
internal fun relatedReplyRows(rows: List<UiMsg>, target: UiMsg): List<UiMsg> {
    val ref = target.messageRef?.takeIf { it.isNotBlank() } ?: return emptyList()
    if (target.transient) return emptyList()
    val canonicalTarget = rows.singleOrNull { !it.transient && it.messageRef == ref } ?: return emptyList()
    if (!sameReplyTargetIdentity(target, canonicalTarget)) return emptyList()
    val refCounts = rows.mapNotNull { it.messageRef }.groupingBy { it }.eachCount()
    fun linked(row: UiMsg) = !row.transient && row.messageRef != ref &&
        row.replyTo?.message_ref == ref && row.replyTo.role == target.role
    val directUserRefs = rows.filter { it.role == "user" && linked(it) &&
        !it.messageRef.isNullOrBlank() && refCounts[it.messageRef] == 1 }
        .mapNotNull { it.messageRef }.toSet()
    return rows.filter { row ->
        if (!linked(row)) return@filter false
        if (row.role == "user") pendingQuotedUser(row) ||
            (!row.messageRef.isNullOrBlank() && refCounts[row.messageRef] == 1)
        else row.role == "assistant" && !row.isServerEvent && !row.messageRef.isNullOrBlank() &&
            refCounts[row.messageRef] == 1 &&
            row.replyUserRef != null && row.replyUserRef in directUserRefs
    }
}

/** Only Start's exact accepted user receipt can verify this quote. Other
 * devices may submit identical text to the same target during this turn.
 * An old service without a receipt leaves the turn unconfirmed; never guess. */
internal fun hasCanonicalReplyReceipt(snapshot: List<UiMsg>, canonical: List<UiMsg>, expectedRef: String,
                                      expectedUserRef: String? = null): Boolean {
    if (expectedRef.isBlank() || !canonicalReceiptRef(expectedUserRef)) return false
    val priorTarget = snapshot.singleOrNull { !it.transient && it.messageRef == expectedRef } ?: return false
    val target = canonical.singleOrNull { !it.transient && it.messageRef == expectedRef } ?: return false
    if (!sameReplyTargetIdentity(priorTarget, target)) return false
    val known = snapshot.mapNotNull { it.messageRef }.toHashSet()
    if (expectedUserRef in known) return false
    val pending = snapshot.singleOrNull { !it.transient && pendingQuotedUser(it) &&
        it.replyTo?.message_ref == expectedRef && it.replyTo.role == target.role } ?: return false
    if (pending.localSend?.serverUserRef != expectedUserRef) return false
    val candidate = relatedReplyRows(canonical, target).singleOrNull { it.role == "user" &&
        it.messageRef == expectedUserRef && !it.messageRef.isNullOrBlank() } ?: return false
    return canonical.count { it.messageRef == candidate.messageRef } == 1
}

/** A quoted stream's terminal proof is an actual linked assistant, not merely
 * an ordinary row reusing the stream's non-unique message ID. */
internal fun canonicalQuotedAnswerMatchesReceipt(answer: UiMsg?, targetRef: String,
                                                  acceptedUserRef: String?): Boolean =
    canonicalReceiptRef(acceptedUserRef) && targetRef.isNotBlank() &&
        answer != null && !answer.transient && !answer.isServerEvent && answer.role == "assistant" &&
        !answer.messageRef.isNullOrBlank() && answer.replyTo?.message_ref == targetRef &&
        answer.replyUserRef == acceptedUserRef
