package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.HistoryRevision
import xyz.fenever.assistant.nativeapp.IdleFields
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.SessionDetail
import xyz.fenever.assistant.nativeapp.retryRef

/** Explicit, same-selection recovery only. Unlike a drawer switch, keep the current
 * epoch, list and editor mounted while the authoritative session read is pending.
 * The host keeps its conflict lock until Applied and never settles a pending turn here. */
internal suspend fun recoverHistoryConflict(
    navigation: SessionNavigation<UiMsg>, ticket: SessionReadTicket,
    identity: RenewalIdentity, history: HistoryRevision<UiMsg>,
    current: () -> Boolean, fetch: suspend (String) -> SessionDetail,
    applied: (SessionDetail, HistoryRevision.Retry?) -> Unit,
): SessionReadOutcome {
    if (ticket.sessionId.isBlank() || ticket.owner.isBlank() || ticket.server.isBlank() ||
        identity.owner != ticket.owner || identity.server != ticket.server ||
        !navigation.current(ticket, current)) return SessionReadOutcome.Stale
    val read = history.beginRead()
    lateinit var detail: SessionDetail
    lateinit var rows: List<UiMsg>
    val repository = SessionReadRepository<UiMsg> { request ->
        detail = fetch(request.sessionId)
        if (detail.historyRevision?.matches(Regex("[0-9a-f]{64}")) != true ||
            detail.idleFields == IdleFields.UNVERIFIED) throw CanonicalHistoryIntegrityException()
        rows = projectCanonicalHistory(detail.messages,
            TaskResultScope(request.owner, request.sessionId))
        SessionReadResult(detail.session_id, rows)
    }
    val result = navigation.load(ticket, repository) { history.isCurrentRead(read) && current() }
    if (result == SessionReadOutcome.Applied) {
        val retry = history.reconcile(read, identity, ticket.sessionId, ticket.epoch,
            rows, detail.historyRevision, detail.retryRef(), detail.legacyWire)
        applied(detail, retry)
    }
    return result
}
