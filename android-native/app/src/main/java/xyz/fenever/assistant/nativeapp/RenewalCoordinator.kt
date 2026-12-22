package xyz.fenever.assistant.nativeapp

import java.util.concurrent.CancellationException

/** Nonpersisted identity generation. Never use a credential as a map key/log string. */
internal data class RenewalIdentity(val owner: String, val server: String, val generation: Long)
internal class RenewalScope(val identity: RenewalIdentity, val token: String)

/** Distinguish definitive authentication failure from recoverable concurrency and
 * transport state. Only Terminal may preserve the caller's original HTTP 401. */
internal sealed interface ReauthOutcome {
    data class Recovered(val scope: RenewalScope) : ReauthOutcome
    data object RetryLater : ReauthOutcome
    data object Terminal : ReauthOutcome
    data object Stale : ReauthOutcome
}

internal interface RenewalStore {
    fun current(scope: RenewalScope): Boolean
    fun secret(scope: RenewalScope): String?
    fun commit(scope: RenewalScope, token: String, oldSecret: String? = null,
               newSecret: String? = null): RenewalScope?
    fun dropExpiredSecret(scope: RenewalScope, oldSecret: String)
}

internal class RenewalReply(val status: Int, val token: String = "", val secret: String = "",
                            val expires: String? = null)
internal fun interface RenewalExchange {
    fun call(scope: RenewalScope, secret: String?): RenewalReply
}

/** All IO stays outside the coordinator/state lock. Capture -> send -> CAS.
 * One active attempt per identity; stale completions cannot update a new one. */
internal class RenewalCoordinator(
    private val store: RenewalStore,
    private val exchange: RenewalExchange,
    private val now: () -> Long = System::currentTimeMillis,
) {
    companion object {
        const val THRESHOLD_SECONDS = 7L * 24 * 3600
        const val COOLDOWN_MS = 6L * 3600 * 1000
    }

    private class State(val identity: RenewalIdentity) {
        var remainingSeconds = -1L
        var lastRenewAt: Long? = null
        var lastReauthAt: Long? = null
        var busy = false
    }

    private var state: State? = null
    // Each active collector owns its originating identity's renewal deferral.
    // Closing an old stream never closes a newer identity's lease.
    private val streams = mutableMapOf<RenewalIdentity, Int>()

    private fun stateFor(scope: RenewalScope): State? {
        if (!store.current(scope)) return null
        return state?.takeIf { it.identity == scope.identity }
            ?: State(scope.identity).also { state = it }
    }

    @Synchronized fun noteExpiry(scope: RenewalScope, raw: String?, status: Int) {
        if (status !in 200..299) return
        val value = raw?.toLongOrNull() ?: return
        if (value >= 0) stateFor(scope)?.remainingSeconds = value
    }

    @Synchronized fun streamOpen(scope: RenewalScope): Boolean {
        if (!store.current(scope)) return false
        streams[scope.identity] = (streams[scope.identity] ?: 0) + 1
        return true
    }

    @Synchronized fun streamClose(scope: RenewalScope) {
        val remaining = (streams[scope.identity] ?: 0) - 1
        if (remaining > 0) streams[scope.identity] = remaining else streams.remove(scope.identity)
    }

    private fun cooled(last: Long?, time: Long) = last == null || time - last >= COOLDOWN_MS

    private fun shouldRenew(s: State, time: Long): Boolean =
        s.remainingSeconds >= 0 && s.remainingSeconds <= THRESHOLD_SECONDS &&
            (streams[s.identity] ?: 0) == 0 && !s.busy && cooled(s.lastRenewAt, time)

    fun renewIfDue(scope: RenewalScope) {
        val claim = synchronized(this) {
            val s = stateFor(scope) ?: return
            val time = now()
            if (!shouldRenew(s, time)) return
            s.busy = true
            s.lastRenewAt = time
            s
        }
        try {
            if (!store.current(scope)) return
            val reply = safeExchange(scope, null) ?: return
            if (reply.status !in 200..299 || reply.token.isEmpty()) return
            val fresh = store.commit(scope, reply.token) ?: return
            // Drop the previous token's expiry hint even if no fresh header.
            synchronized(this) {
                if (state === claim) claim.remainingSeconds = -1L
            }
            noteExpiry(fresh, reply.expires, reply.status)
        } finally {
            synchronized(this) { claim.busy = false }
        }
    }

    fun reauth(scope: RenewalScope): ReauthOutcome {
        val claim = synchronized(this) {
            val s = stateFor(scope) ?: return ReauthOutcome.Stale
            val time = now()
            if (s.busy || !cooled(s.lastReauthAt, time)) return ReauthOutcome.RetryLater
            val secret = store.secret(scope) ?: return ReauthOutcome.Stale
            if (secret.isEmpty()) return ReauthOutcome.Terminal
            s.busy = true
            s.lastReauthAt = time
            s to secret
        }
        val (gate, secret) = claim
        try {
            if (!store.current(scope)) return ReauthOutcome.Stale
            val reply = safeExchange(scope, secret) ?: return ReauthOutcome.RetryLater
            if (!store.current(scope)) return ReauthOutcome.Stale
            if (reply.status == 410) store.dropExpiredSecret(scope, secret)
            if (reply.status == 401 || reply.status == 410) return ReauthOutcome.Terminal
            if (reply.status !in 200..299 || reply.token.isEmpty() || reply.secret.isEmpty())
                return ReauthOutcome.RetryLater
            val fresh = store.commit(scope, reply.token, secret, reply.secret)
                ?: return ReauthOutcome.Stale
            synchronized(this) {
                if (state === gate) gate.remainingSeconds = -1L
            }
            noteExpiry(fresh, reply.expires, reply.status)
            return ReauthOutcome.Recovered(fresh)
        } finally {
            synchronized(this) { gate.busy = false }
        }
    }

    private fun safeExchange(scope: RenewalScope, secret: String?): RenewalReply? =
        try { exchange.call(scope, secret) }
        catch (ce: CancellationException) { throw ce }
        catch (_: Exception) { null }
}
