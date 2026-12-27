package xyz.fenever.assistant.nativeapp.ui

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import xyz.fenever.assistant.nativeapp.IdleFields
import xyz.fenever.assistant.nativeapp.MESSAGE_REACTIONS
import xyz.fenever.assistant.nativeapp.SessionDetail

internal fun JsonArray.extendsPrefix(prefix: JsonArray?, size: Int): Boolean =
    prefix != null && prefix.size == size && this.size >= size && prefix.indices.all { this[it] == prefix[it] }

/** Only a scoped foreground GET can extend ordinary history. Never infer a
 * question/answer pair: they may arrive separately, with events in between. */
internal fun reconcileIdleHistory(snapshot: List<UiMsg>, current: List<UiMsg>, detail: SessionDetail,
                                  scope: TaskResultScope, prefix: JsonArray? = null): MetadataReconciliation {
    if (detail.session_id != scope.sessionId || current.filterNot { it.transient } != snapshot)
        return MetadataReconciliation.Stale
    fun conflict() = MetadataReconciliation.Conflict(invalidateCanonicalMessageMetadata(current))
    val stored = detail.messages
    if (stored.size > snapshot.size && detail.idleFields == IdleFields.UNVERIFIED) return conflict()
    if (stored.count { it.task_result_id == null && it.automation_event_id == null } <=
        snapshot.count { !it.isServerEvent })
        return reconcileMessageMetadata(snapshot, current, stored, scope)

    if (scope.owner.isBlank() || scope.sessionId.isBlank() || detail.idleFields != IdleFields.PLAIN ||
        detail.historyRevision?.matches(Regex("[0-9a-f]{64}")) != true || stored.size <= snapshot.size ||
        snapshot.map { it.localId }.toSet().size != snapshot.size) return conflict()
    val rows = try { projectCanonicalHistory(stored, scope) }
        catch (_: CanonicalHistoryIntegrityException) { return conflict() }
    val wire = detail.legacyWire
    val legacy = snapshot.any { !it.isServerEvent && it.createdAtMillis == null }
    if (legacy && wire?.extendsPrefix(prefix, snapshot.size) != true) return conflict()
    val ids = HashSet<String>()
    for ((i, row) in rows.withIndex()) {
        val remote = stored[i]
        val undated = legacy && i < snapshot.size && !row.isServerEvent &&
            remote.created_at == null && "created_at" !in checkNotNull(wire)[i].jsonObject
        if (!undated && (row.createdAtMillis == null || remote.created_at?.endsWith("+00:00") != true))
            return conflict()
        if (row.content.isBlank() ||
            (row.reaction != null && row.reaction !in MESSAGE_REACTIONS) ||
            !ids.add(row.messageRef ?: return conflict())) return conflict()
        if (remote.trace != null && (row.trace.any { it.kind !in setOf("thinking", "tool", "search", "omitted") } ||
                traceToJson(row.trace) != remote.trace)) return conflict()
        if (!row.isServerEvent) {
            if (!canonicalReceiptRef(row.messageRef)) return conflict()
            if (row.messageId != null && (!canonicalReceiptRef(row.messageId) || !ids.add(row.messageId))) return conflict()
        }
        if (i < snapshot.size) {
            val local = snapshot[i]
            if (local.localSend != null && local.localSend.phase != LocalSendPhase.CANONICAL) return conflict()
            // A settled local stream can retain its display model when GET omits it.
            if (local.copy(localId = row.localId, feedback = null, traceExpanded = false, localSend = null,
                    model = null) != row)
                return conflict()
        } else if (!row.isServerEvent) {
            if (row.role == "user") {
                val provider = remote.source_provider_id as? JsonPrimitive
                if (provider == null || !provider.isString || provider.content.isBlank()) return conflict()
            } else if (row.role != "assistant" || row.messageId == null ||
                (remote.memory_ids != null && (remote.memory_ids !is JsonArray ||
                    remote.memory_ids.any { it !is JsonPrimitive || !it.isString || it.content.isBlank() })))
                return conflict()
        }
    }
    return MetadataReconciliation.Matched(current + rows.drop(snapshot.size))
}
