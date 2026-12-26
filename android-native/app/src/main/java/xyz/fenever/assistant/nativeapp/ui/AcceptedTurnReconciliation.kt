package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.ChatMessageDto
import xyz.fenever.assistant.nativeapp.StoredMessage

/** Exact fresh user identity recorded by Start + the settled Done of that
 * same stream. This is read authority only, not permission to repeat a POST. */
internal data class AcceptedTurnProof(
    val localUserId: Long,
    val userRef: String,
    val answerId: String,
    val answerText: String,
    val cancelled: Boolean,
)

/** A legacy Start without a user receipt may still reconcile an exact
 * ordinary snapshot. Conflicting/malformed modern frames never downgrade. */
internal class AcceptedTurnReceiptTracker {
    private var start: Pair<String, String?>? = null
    var sawUserReceipt: Boolean = false
        private set
    var conflicted: Boolean = false
        private set

    fun observe(messageId: String, userRef: String?) {
        if (userRef != null) sawUserReceipt = true
        val next = messageId to userRef
        if (messageId.isBlank() || (userRef != null && !canonicalReceiptRef(userRef)) ||
            (start != null && start != next)) {
            conflicted = true
            return
        }
        start = next
    }

    fun proof(localUserId: Long, doneId: String?, outcome: TurnOutcome,
              answerText: String): AcceptedTurnProof? {
        val receipt = start ?: return null
        val ref = receipt.second ?: return null
        if (conflicted || !canonicalReceiptRef(ref) || doneId != receipt.first ||
            (outcome != TurnOutcome.COMPLETED && outcome != TurnOutcome.SERVER_CANCELLED)) return null
        return AcceptedTurnProof(localUserId, ref, receipt.first, answerText,
            cancelled = outcome == TurnOutcome.SERVER_CANCELLED)
    }
}

/** The ordinary context builder omits empty rows. An accepted attachment-only
 * intent is the current user turn (not an empty old history row). It must
 * remain the final actual user DTO so the server attaches files to that turn,
 * never a previous assistant message. Existing context and budgets unchanged. */
internal fun appendAttachmentOnlyAcceptedUser(outbound: List<ChatMessageDto>,
                                              accepted: UiMsg?): List<ChatMessageDto> =
    if (accepted != null && accepted.role == "user" && !accepted.transient &&
        accepted.localSend != null && accepted.content.isEmpty() && accepted.attachments.isNotEmpty() &&
        outbound.lastOrNull() != ChatMessageDto("user", ""))
        outbound + ChatMessageDto("user", "")
    else outbound

/** A real accepted fresh row permits an authoritative read of the complete
 * history, including intervening other-device and async rows. Never infer
 * identity from text, array offset, or whichever assistant arrived last. */
internal fun reconcileCanonicalAcceptedTurn(snapshot: List<UiMsg>, current: List<UiMsg>,
                                            stored: List<StoredMessage>, scope: TaskResultScope,
                                            proof: AcceptedTurnProof): List<UiMsg>? {
    val knownRefs = snapshot.mapNotNull { it.messageRef?.takeIf(String::isNotBlank) }
    if (current.filter { !it.transient } != snapshot ||
        snapshot.map { it.localId }.toSet().size != snapshot.size ||
        knownRefs.size != knownRefs.toSet().size ||
        !canonicalReceiptRef(proof.userRef) || proof.answerId.isBlank() ||
        proof.userRef in knownRefs ||
        snapshot.count { it.localSend?.serverUserRef == proof.userRef } != 1) return null
    val pending = snapshot.singleOrNull { it.localId == proof.localUserId } ?: return null
    val send = pending.localSend ?: return null
    if (pending.role != "user" || pending.isServerEvent || pending.replyTo != null ||
        pending.messageRef != null || send.phase != LocalSendPhase.SERVER_ACCEPTED ||
        send.serverUserRef != proof.userRef) return null
    val canonical = try { projectCanonicalHistory(stored, scope) }
        catch (_: CanonicalHistoryIntegrityException) { return null }
    val userIndex = canonical.indexOfFirst { it.messageRef == proof.userRef }
    val user = canonical.getOrNull(userIndex) ?: return null
    if (user.role != "user" || user.isServerEvent || user.replyTo != null || user.replyUserRef != null)
        return null
    // Current server appends the filenames to history, while the older receipt
    // protocol may return original text. Do not accept unrelated text.
    val attachmentText = if (pending.attachments.isEmpty()) pending.content else
        (if (pending.content.isEmpty()) "" else pending.content + "\n") +
            "[附件] " + pending.attachments.joinToString("、") { it.name }
    if (user.content != pending.content && user.content != attachmentText) return null
    val answers = canonical.withIndex().filter { it.value.messageId == proof.answerId }
    val answerEntry = answers.singleOrNull()
    val answer = answerEntry?.value
    if (answer == null) {
        // Current server deliberately saves no assistant row for an empty
        // cancelled completion. Nothing else can masquerade as its result.
        if (answers.isNotEmpty() || !proof.cancelled || proof.answerText.isNotEmpty()) return null
    } else if (answerEntry.index <= userIndex || answer.role != "assistant" || answer.isServerEvent ||
        answer.replyTo != null || answer.replyUserRef != null ||
        !canonicalReceiptRef(answer.messageRef) || answer.content != proof.answerText) return null

    val byRef = snapshot.filter { !it.messageRef.isNullOrBlank() }.groupBy { it.messageRef }
    // The pending answer (including a UI-only stopped suffix) is not saved by
    // writing local text. Match the actual Done identity for local render key.
    val localAnswer = snapshot.drop(snapshot.indexOf(pending) + 1)
        .singleOrNull { it.role == "assistant" && !it.isServerEvent && it.messageId == proof.answerId }
    return canonical.map { row ->
        val local = when {
            row === user -> pending
            row === answer -> localAnswer
            else -> byRef[row.messageRef]?.singleOrNull()?.takeIf {
                it.role == row.role && it.content == row.content && it.messageId == row.messageId &&
                    it.taskResultId == row.taskResultId && it.automationId == row.automationId &&
                    it.automationEventId == row.automationEventId
            }
        }
        if (local == null) row else row.copy(
            localId = local.localId,
            model = row.model ?: local.model,
            feedback = if (row.isServerEvent) null else local.feedback,
            attachments = row.attachments.ifEmpty { local.attachments },
            traceExpanded = local.traceExpanded,
            localSend = local.localSend?.reconciled(),
        )
    }
}
