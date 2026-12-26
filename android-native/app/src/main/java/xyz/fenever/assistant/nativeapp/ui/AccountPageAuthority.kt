package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CancellationException
import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal data class LocalAccountRef(val userId: String, val addedAt: String)

/** One mount-local, noncredential confirmation; reference identity prevents
 * an old dialog callback from consuming a subsequently reopened confirmation. */
internal class AccountRemovalConfirmation internal constructor(
    val target: LocalAccountRef,
    val displayName: String,
)

/** Noncredential mount-local authority; caller validates actual host and
 * synchronizes final row check/mutation with Prefs. */
internal class AccountPageAuthority(private val identity: RenewalIdentity) {
    private var mounted = true
    private var logoutPending = false
    private var pendingRemoval: AccountRemovalConfirmation? = null
    fun current(active: RenewalIdentity): Boolean =
        mounted && identity.owner.isNotBlank() && identity.server.isNotBlank() && active == identity
    fun matches(active: RenewalIdentity, target: LocalAccountRef, rows: List<LocalAccountRef>,
                activeTarget: Boolean): Boolean =
        current(active) && target.userId.isNotBlank() &&
            (target.userId == identity.owner) == activeTarget && target in rows
    fun claimLogout(active: RenewalIdentity, target: LocalAccountRef): Boolean {
        if (!current(active) || target.userId != identity.owner || logoutPending) return false
        logoutPending = true
        return true
    }
    fun finishLogout() { logoutPending = false }

    fun requestRemoval(active: RenewalIdentity, target: LocalAccountRef,
                       rows: List<LocalAccountRef>, displayName: String): AccountRemovalConfirmation? {
        if (pendingRemoval != null || displayName.isBlank() ||
            !matches(active, target, rows, activeTarget = false)) return null
        return AccountRemovalConfirmation(target, displayName).also { pendingRemoval = it }
    }

    fun dismissRemoval(ticket: AccountRemovalConfirmation) {
        if (pendingRemoval === ticket) pendingRemoval = null
    }

    /** Consumed once, even when the exact row or host identity has become stale.
     * Caller must keep the final check and credential/mutation in one Prefs lock. */
    fun claimRemoval(active: RenewalIdentity, ticket: AccountRemovalConfirmation,
                     rows: List<LocalAccountRef>): Boolean {
        if (pendingRemoval !== ticket) return false
        pendingRemoval = null
        return matches(active, ticket.target, rows, activeTarget = false)
    }

    fun dispose() { mounted = false; logoutPending = false; pendingRemoval = null }
}

internal suspend fun revokeThenForgetAccount(current: () -> Boolean,
                                            revoke: suspend () -> Unit,
                                            forget: () -> Boolean): Boolean {
    if (!current()) return false
    try { revoke() }
    catch (ce: CancellationException) { throw ce }
    catch (_: Exception) { /* local logout is permitted offline */ }
    return current() && forget()
}
