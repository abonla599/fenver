package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.AnswerReplacementIntent
import xyz.fenever.assistant.nativeapp.AnswerReplacementTarget
import xyz.fenever.assistant.nativeapp.AnswerReplacementReconciliation
import xyz.fenever.assistant.nativeapp.SessionDetail
import kotlinx.serialization.json.JsonPrimitive

/** The only publication criterion for a future answered replacement action:
 * both histories must be canonical owner-scoped GETs with validated event
 * identities, and the current screen lease/snapshot must still be unchanged.
 * No mutation here; callers retain the captured rows on any false result. */
internal fun confirmedAnswerReplacementHistory(before: SessionDetail, fresh: SessionDetail,
                                                target: AnswerReplacementTarget,
                                                outcome: AnswerReplacementIntent.Terminal,
                                                scope: TaskResultScope,
                                                editedContent: String? = null, stillCurrent: () -> Boolean): Boolean {
    if (!stillCurrent() || scope.owner.isBlank() || scope.sessionId != target.sessionId ||
        before.session_id != target.sessionId || fresh.session_id != target.sessionId ||
        before.historyRevision != target.baseRevision) return false
    if (!validTaskResultRows(before.messages, scope) || !validAutomationRows(before.messages, scope) ||
        !validTaskResultRows(fresh.messages, scope) || !validAutomationRows(fresh.messages, scope)) return false
    val confirmed = AnswerReplacementReconciliation.confirmed(before.messages, fresh.messages,
            target.userMessageRef, target.assistantMessageRef, target.baseRevision, fresh.historyRevision,
            outcome, editedContent) { row ->
            val event = row.task_result_id != null || row.automation_id != null ||
                row.automation_event_id != null
            AnswerReplacementReconciliation.Identity(row.role, row.content, row.message_ref,
                row.message_id, serverEvent = event,
                plainReplacement = !event && row.role == "assistant" && row.reply_to == null &&
                    row.reply_user_ref == null && row.attachments == null && row.upload_ids == null &&
                    row.trace == null && row.memory_ids == null && row.source_provider_id == null &&
                    row.reaction == null && row.model == null && "[附件]" !in row.content,
                plainUser = !event && row.role == "user" && row.message_id == null && row.reply_to == null &&
                    row.reply_user_ref == null && row.attachments == null && row.upload_ids == null &&
                    row.trace == null && row.memory_ids == null && row.reaction == null && row.model == null &&
                    "[附件]" !in row.content,
                provider = (row.source_provider_id as? JsonPrimitive)?.takeIf { it.isString }?.content)
        }
    return confirmed && stillCurrent()
}


/** Compare every displayed durable row, not only the clicked reference. Local
 * feedback, trace expansion and keys are presentation-only; unconfirmed local
 * sends and transient rows block replacement entirely. */
internal fun replacementCanonicalSnapshotMatches(detail: SessionDetail, visible: List<UiMsg>,
                                                  scope: TaskResultScope): Boolean {
    if (detail.session_id != scope.sessionId || visible.any { it.transient || it.localSend != null }) return false
    val canonical = try { projectCanonicalHistory(detail.messages, scope) }
        catch (_: CanonicalHistoryIntegrityException) { return false }
    return visible.size == canonical.size && visible.indices.all { i ->
        visible[i].copy(localId = canonical[i].localId, feedback = null, traceExpanded = false) == canonical[i]
    }
}

/** No optimistic update. Keep unchanged visible rows (stable keys and original
 * feedback/trace expansion) and adopt only the verified new answer and new
 * validated server events from fresh canonical GET. */
internal fun confirmedAnswerReplacementRows(before: SessionDetail, fresh: SessionDetail,
                                            target: AnswerReplacementTarget,
                                            outcome: AnswerReplacementIntent.Terminal,
                                            scope: TaskResultScope, visible: List<UiMsg>,
                                            editedContent: String? = null, stillCurrent: () -> Boolean): List<UiMsg>? {
    if (!stillCurrent() || !replacementCanonicalSnapshotMatches(before, visible, scope) ||
        !confirmedAnswerReplacementHistory(before, fresh, target, outcome, scope, editedContent, stillCurrent)) return null
    val projected = try { projectCanonicalHistory(fresh.messages, scope) }
        catch (_: CanonicalHistoryIntegrityException) { return null }
    val rows = AnswerReplacementReconciliation.retainVerifiedRows(visible, projected) { it.messageRef } ?: return null
    return rows.takeIf { stillCurrent() }
}
