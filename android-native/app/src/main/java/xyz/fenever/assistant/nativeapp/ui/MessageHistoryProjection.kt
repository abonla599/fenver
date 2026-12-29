package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.MessageMetadataIdentity
import xyz.fenever.assistant.nativeapp.StoredMessage
import xyz.fenever.assistant.nativeapp.matchMessageMetadata

// View-only metadata must come from the current canonical ordinary answer.
internal fun canonicalReadonlyDisplaySource(m: StoredMessage): String? =
    if (m.role == "assistant" && !m.content.isBlank() &&
        !m.message_ref.isNullOrBlank() && !m.message_id.isNullOrBlank() &&
        m.task_result_id == null && m.automation_id == null && m.automation_event_id == null)
        canonicalReadonlySource(m.readonly_display) else null

private fun projectStoredMessage(m: StoredMessage): UiMsg =
    UiMsg(m.role, m.content, m.message_id, m.model,
        attachments = (m.attachments ?: emptyList()).map { AttItem(it.id, it.name, it.kind, it.size) },
        trace = traceFromStored(m.trace), messageRef = m.message_ref,
        reaction = m.reaction, replyTo = m.reply_to, taskResultId = m.task_result_id,
        replyUserRef = m.reply_user_ref, automationId = m.automation_id,
        automationEventId = m.automation_event_id,
        createdAtMillis = m.message_ref?.takeIf { it.isNotBlank() }?.let { parseCanonicalMessageTime(m.created_at) },
        readonlyDisplaySource = canonicalReadonlyDisplaySource(m))

internal class CanonicalHistoryIntegrityException : IllegalArgumentException("会话消息身份未通过校验")

/** Full canonical load, used by session reopen and a settled quoted turn.
 * Caller must validate the identity/session lease before publishing. */
internal fun projectCanonicalHistory(rows: List<StoredMessage>, taskScope: TaskResultScope? = null): List<UiMsg> {
    val refs = rows.mapNotNull { it.message_ref?.takeIf(String::isNotBlank) }
    if (refs.size != refs.toSet().size || !validTaskResultRows(rows, taskScope) ||
        !validAutomationRows(rows, taskScope)) throw CanonicalHistoryIntegrityException()
    return rows.map(::projectStoredMessage)
}

/** Retain the last visible content, but never let a rejected history read leave
 * stale references, quote links, reactions or server timestamps actionable. */
internal fun invalidateCanonicalMessageMetadata(rows: List<UiMsg>): List<UiMsg> = rows.map {
    if (it.transient) it else it.copy(messageRef = null, reaction = null, replyTo = null, replyUserRef = null, createdAtMillis = null)
        .copy(readonlyDisplaySource = null)
}

/** Quoted attachment text can be normalized by the actual server. A whole
 * snapshot replacement is allowed only after the exact accepted user receipt;
 * no other read may overwrite changes made while this request was in flight. */
internal fun reconcileCanonicalReplyHistory(snapshot: List<UiMsg>, current: List<UiMsg>,
                                            stored: List<StoredMessage>, scope: TaskResultScope,
                                            expectedRef: String?, expectedUserRef: String?): List<UiMsg>? {
    if (current.filter { !it.transient } != snapshot || expectedRef == null) return null
    val rows = try { projectCanonicalHistory(stored, scope) }
        catch (_: CanonicalHistoryIntegrityException) { return null }
    return rows.takeIf { hasCanonicalReplyReceipt(snapshot, rows, expectedRef, expectedUserRef) }
}

/** Normal metadata refresh never replaces ordinary visible history with server
 * content. The sole append exception is an authenticated, scope-bound server event.
 * Stale: local rows changed while fetching; no result must be applied.
 * Conflict: the server disagrees with the unchanged snapshot, so invalidate
 * actions and lock history writes until authoritative reopen.
 * Matched: overlay only provable metadata; splice genuine new task results or automation events in
 * their precise server order, preserving every ordinary row and local key.
 */
internal sealed interface MetadataReconciliation {
    data object Stale : MetadataReconciliation
    data class Conflict(val rows: List<UiMsg>) : MetadataReconciliation
    data class Matched(val rows: List<UiMsg>) : MetadataReconciliation
}

internal fun reconcileMessageMetadata(snapshot: List<UiMsg>, current: List<UiMsg>,
                                     stored: List<StoredMessage>,
                                     taskScope: TaskResultScope? = null): MetadataReconciliation {
    if (current.filter { !it.transient } != snapshot) return MetadataReconciliation.Stale
    fun conflict() = MetadataReconciliation.Conflict(invalidateCanonicalMessageMetadata(current))
    if (snapshot.map { it.localId }.toSet().size != snapshot.size) return conflict()
    if (!validTaskResultRows(stored, taskScope)) return conflict()
    if (!validAutomationRows(stored, taskScope)) return conflict()
    val knownEvents = snapshot.mapNotNull { it.automationEventId }
    if (knownEvents.size != knownEvents.toSet().size) return conflict()
    val knownEventSet = knownEvents.toHashSet()
    val knownResults = snapshot.mapNotNull { it.taskResultId }
    if (knownResults.size != knownResults.toSet().size) return conflict()
    val knownResultSet = knownResults.toHashSet()
    fun newResult(row: StoredMessage) =
        (row.task_result_id != null && row.task_result_id !in knownResultSet) ||
            (row.automation_event_id != null && row.automation_event_id !in knownEventSet)
    val matchedStored = stored.filterNot(::newResult)
    if (snapshot.size != matchedStored.size || snapshot.indices.any {
            snapshot[it].taskResultId != matchedStored[it].task_result_id ||
                snapshot[it].automationId != matchedStored[it].automation_id ||
                snapshot[it].automationEventId != matchedStored[it].automation_event_id
        }) return conflict()
    val match = matchMessageMetadata(
        snapshot.map {
            MessageMetadataIdentity(it.role, it.content, it.messageId,
                it.messageRef ?: it.localSend?.expectedCanonicalRef())
        },
        matchedStored.map { MessageMetadataIdentity(it.role, it.content, it.message_id, it.message_ref) }
    )
    if (match == null) return conflict()
    val metadata = matchedStored.zip(snapshot).mapIndexed { index, (remote, local) ->
        local.localId to if (match[index]) remote else null
    }.toMap()
    // Align to the exact canonical sequence. Transient local UI rows never
    // acquire refs and remain attached to their existing local order.
    val rows = ArrayList<UiMsg>(current.size + stored.size - matchedStored.size)
    var remoteIndex = 0
    for (local in current) {
        if (local.transient) {
            rows.add(local)
        } else {
            while (remoteIndex < stored.size && newResult(stored[remoteIndex])) {
                rows.add(projectStoredMessage(stored[remoteIndex++]))
            }
            remoteIndex++ // consumes the already validated counterpart
            val remote = metadata[local.localId]
            rows.add(local.copy(messageRef = remote?.message_ref, reaction = remote?.reaction,
                replyTo = remote?.reply_to, replyUserRef = remote?.reply_user_ref,
                localSend = local.localSend?.reconciled(),
                createdAtMillis = remote?.message_ref?.takeIf { it.isNotBlank() }
                    ?.let { parseCanonicalMessageTime(remote.created_at) },
                readonlyDisplaySource = remote?.let(::canonicalReadonlyDisplaySource)))
        }
    }
    while (remoteIndex < stored.size) {
        // The match above guarantees only new results remain after the last ordinary row.
        if (!newResult(stored[remoteIndex])) return conflict()
        rows.add(projectStoredMessage(stored[remoteIndex++]))
    }
    return MetadataReconciliation.Matched(rows)
}
