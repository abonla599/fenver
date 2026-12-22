package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal class AuthFormLease(val identity: RenewalIdentity)

/** Mount/form authority only. Passwords, answers, tokens and response bodies
 * never live here. Rebinding is possible solely on an explicit idle address edit. */
internal class AuthFormAuthority(private var identity: RenewalIdentity) {
    private var mounted = true
    private var active: AuthFormLease? = null
    private var invalidated = false
    fun originCurrent(current: RenewalIdentity): Boolean = mounted && identity == current
    fun begin(current: RenewalIdentity): AuthFormLease? =
        if (originCurrent(current) && identity.server.isNotBlank() && active == null)
            AuthFormLease(identity).also { active = it; invalidated = false } else null
    fun current(lease: AuthFormLease, current: RenewalIdentity): Boolean =
        originCurrent(current) && active === lease && !invalidated && lease.identity == identity
    fun finish(lease: AuthFormLease): Boolean {
        if (active !== lease) return false
        active = null; invalidated = false
        return true
    }
    // Do not publish after Back, but keep the in-flight slot until its exact finally.
    fun invalidate() { if (active != null) invalidated = true }
    fun rebind(previous: RenewalIdentity, next: RenewalIdentity): Boolean {
        if (!originCurrent(previous) || active != null) return false
        identity = next
        return true
    }
    fun dispose() { mounted = false; active = null; invalidated = false }
}
