package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal fun canWarmSessionSnapshot(owner: String, origin: String, current: RenewalIdentity): Boolean =
    owner.isNotBlank() && owner == current.owner && origin.isNotBlank() && origin == current.server

internal class SessionCatalogTicket(val identity: RenewalIdentity)
internal class SessionCreationTicket(val identity: RenewalIdentity)
internal class SessionDeleteTicket(val identity: RenewalIdentity, val sessionId: String)
internal data class SessionDeleteIntent(val ticket: SessionDeleteTicket, val selection: SessionReadTicket) {
    fun <M> shouldResetSelection(navigation: SessionNavigation<M>, current: RenewalIdentity): Boolean =
        ticket.identity == current && ticket.sessionId == selection.sessionId &&
            navigation.current(selection) { current == ticket.identity }
}

/** One mounted identity's catalog; no credentials or duplicate UI collection. */
internal class SessionCatalogState<M>(
    private val identity: RenewalIdentity,
    warm: Boolean,
    private val write: (List<M>) -> Unit,
) {
    private var mounted = true
    private var latest: SessionCatalogTicket? = null
    private var creation: SessionCreationTicket? = null
    private var pendingDelete: SessionDeleteTicket? = null
    private var activeDelete: SessionDeleteTicket? = null
    private var proof: RenewalIdentity? = identity.takeIf { warm }

    fun begin(current: RenewalIdentity): SessionCatalogTicket? =
        if (mounted && current == identity && identity.owner.isNotBlank())
            SessionCatalogTicket(identity).also { latest = it } else null

    fun current(ticket: SessionCatalogTicket, current: RenewalIdentity): Boolean =
        mounted && latest === ticket && ticket.identity == identity && current == identity

    fun publish(ticket: SessionCatalogTicket, value: List<M>, currentIdentity: RenewalIdentity): Boolean {
        if (!current(ticket, currentIdentity)) return false
        write(value.toList())
        proof = identity
        latest = null
        return true
    }

    fun provenFor(current: RenewalIdentity): Boolean = mounted && proof == identity && current == identity
    fun creationBusy(): Boolean = creation != null
    fun deletionBusy(): Boolean = pendingDelete != null || activeDelete != null

    fun beginCreation(current: RenewalIdentity): SessionCreationTicket? {
        if (!mounted || current != identity || identity.owner.isBlank() || identity.server.isBlank() ||
            creation != null) return null
        return SessionCreationTicket(identity).also { creation = it }
    }

    fun creating(ticket: SessionCreationTicket, current: RenewalIdentity): Boolean =
        mounted && creation === ticket && current == identity && ticket.identity == identity

    fun recordCreated(ticket: SessionCreationTicket, rows: List<M>, row: M,
                      current: RenewalIdentity, idOf: (M) -> String): Boolean {
        if (!creating(ticket, current) || idOf(row).isBlank()) return false
        // Confirmed row is not proof of complete list. Retain existing proof only.
        latest = null
        write(listOf(row) + rows.filterNot { idOf(it) == idOf(row) })
        return true
    }

    fun finishCreation(ticket: SessionCreationTicket) {
        if (creation === ticket) creation = null
    }

    fun prepareDelete(sessionId: String, current: RenewalIdentity): SessionDeleteTicket? {
        if (!provenFor(current) || sessionId.isBlank() || activeDelete != null) return null
        return SessionDeleteTicket(identity, sessionId).also { pendingDelete = it }
    }

    fun pendingDelete(ticket: SessionDeleteTicket, current: RenewalIdentity): Boolean =
        provenFor(current) && pendingDelete === ticket && activeDelete == null

    fun cancelDelete(ticket: SessionDeleteTicket) {
        if (pendingDelete === ticket) pendingDelete = null
    }

    fun claimDelete(ticket: SessionDeleteTicket, current: RenewalIdentity): Boolean {
        if (!pendingDelete(ticket, current)) return false
        pendingDelete = null
        activeDelete = ticket
        return true
    }

    fun deleting(ticket: SessionDeleteTicket, current: RenewalIdentity): Boolean =
        provenFor(current) && activeDelete === ticket

    fun completeDelete(ticket: SessionDeleteTicket, rows: List<M>, current: RenewalIdentity,
                       idOf: (M) -> String): Boolean {
        if (!deleting(ticket, current)) return false
        // Old in-flight GET can contain the removed row.
        latest = null
        write(rows.filterNot { idOf(it) == ticket.sessionId })
        activeDelete = null
        return true
    }

    fun finishDelete(ticket: SessionDeleteTicket) {
        if (activeDelete === ticket) activeDelete = null
    }

    fun dispose() {
        mounted = false; latest = null; proof = null
        creation = null; pendingDelete = null; activeDelete = null
        write(emptyList())
    }
}
