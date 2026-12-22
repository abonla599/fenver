package xyz.fenever.assistant.nativeapp.export

import xyz.fenever.assistant.nativeapp.RenewalIdentity
import java.util.concurrent.ConcurrentHashMap

/** One export click. Only noncredential identity and session id are retained
 * by the process watcher; the one-use ticket itself is never cached here. */
internal data class ExportIntent(val identity: RenewalIdentity, val sessionId: String) {
    fun current(now: RenewalIdentity): Boolean =
        identity.owner.isNotBlank() && identity.server.isNotBlank() &&
            sessionId.isNotBlank() && identity == now
}

/** Preserve at most one automatic resign per session and originating identity lifetime. */
internal class ExportRetryBudget {
    private val retried = ConcurrentHashMap.newKeySet<ExportIntent>()
    fun claim(intent: ExportIntent, now: RenewalIdentity): Boolean =
        intent.current(now) && retried.add(intent)
}
