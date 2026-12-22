package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CancellationException
import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal data class LocalAccountRef(val userId: String, val addedAt: String)

/** Noncredential mount-local authority; caller validates actual host and
 * synchronizes final row check/mutation with Prefs. */
internal class AccountPageAuthority(private val identity: RenewalIdentity) {
    private var mounted = true
    private var logoutPending = false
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
    fun dispose() { mounted = false; logoutPending = false }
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
