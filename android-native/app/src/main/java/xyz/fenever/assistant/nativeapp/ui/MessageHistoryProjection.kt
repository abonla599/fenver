package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.MessageMetadataIdentity
import xyz.fenever.assistant.nativeapp.StoredMessage
import xyz.fenever.assistant.nativeapp.matchMessageMetadata

/** Full canonical load, used by session reopen and a settled quoted turn.
 * Caller must validate the identity/session lease before publishing. */
internal fun projectCanonicalHistory(rows: List<StoredMessage>): List<UiMsg> =
    rows.map { m ->
        UiMsg(m.role, m.content, m.message_id, m.model,
            attachments = (m.attachments ?: emptyList()).map { AttItem(it.id, it.name, it.kind, it.size) },
            trace = traceFromStored(m.trace), messageRef = m.message_ref,
            reaction = m.reaction, replyTo = m.reply_to)
    }

/** Normal metadata refresh never replaces visible history with server content.
 * Stale: local rows changed while fetching; no result must be applied.
 * Conflict: the server disagrees with the unchanged snapshot, so invalidate
 * actions and lock history writes until authoritative reopen.
 * Matched: overlay only provable server-owned metadata on the current rows.
 */
internal sealed interface MetadataReconciliation {
    data object Stale : MetadataReconciliation
    data class Conflict(val rows: List<UiMsg>) : MetadataReconciliation
    data class Matched(val rows: List<UiMsg>) : MetadataReconciliation
}

internal fun reconcileMessageMetadata(snapshot: List<UiMsg>, current: List<UiMsg>,
                                     stored: List<StoredMessage>): MetadataReconciliation {
    if (current.filter { !it.transient } != snapshot) return MetadataReconciliation.Stale
    val match = matchMessageMetadata(
        snapshot.map { MessageMetadataIdentity(it.role, it.content, it.messageId, it.messageRef) },
        stored.map { MessageMetadataIdentity(it.role, it.content, it.message_id, it.message_ref) }
    )
    if (match == null) {
        return MetadataReconciliation.Conflict(current.map {
            if (it.transient) it else it.copy(messageRef = null, reaction = null, replyTo = null)
        })
    }
    val metadata = stored.zip(snapshot).mapIndexed { index, (remote, local) ->
        local.localId to if (match[index]) remote else null
    }.toMap()
    return MetadataReconciliation.Matched(current.map { local ->
        if (local.transient) local else {
            val remote = metadata[local.localId]
            local.copy(messageRef = remote?.message_ref, reaction = remote?.reaction, replyTo = remote?.reply_to)
        }
    })
}
