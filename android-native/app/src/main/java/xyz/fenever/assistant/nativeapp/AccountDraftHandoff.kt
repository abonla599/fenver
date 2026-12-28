package xyz.fenever.assistant.nativeapp

/** Plain, process-only drafts handed off only by an explicit local account switch.
 * Key includes the local account incarnation; no credential, URI, attachment,
 * quoted message ref or editor lease is retained past the composer lifetime. */
internal data class DraftAccountKey(val owner: String, val server: String, val addedAt: String) {
    val valid: Boolean get() = owner.isNotBlank() && server.isNotBlank() && addedAt.isNotBlank()
}
internal data class PlainAccountDraft(val text: String, val start: Int, val end: Int)
internal fun canHandOffDraft(sessionId: String, text: String): Boolean =
    sessionId.length <= 128 && text.length in 1..65536

internal class AccountDraftHandoff {
    private data class Registration(val key: DraftAccountKey, val lease: Any,
                                    val snapshot: () -> Map<String, PlainAccountDraft>)
    private var active: Registration? = null
    private val retained = linkedMapOf<DraftAccountKey, Map<String, PlainAccountDraft>>()

    @Synchronized fun register(key: DraftAccountKey, snapshot: () -> Map<String, PlainAccountDraft>): Any? {
        if (!key.valid) return null
        val lease = Any()
        active = Registration(key, lease, snapshot)
        return lease
    }
    @Synchronized fun retire(lease: Any?) {
        if (lease != null && active?.lease === lease) active = null
    }
    fun capture(key: DraftAccountKey) {
        val registration = synchronized(this) { active?.takeIf { it.key == key } } ?: return
        // Never call a composer (which checks Prefs authority) under the archive lock.
        val values = try { registration.snapshot() } catch (_: Exception) { return }
        val captured = values.entries.asSequence()
            .filter { (sid, draft) -> canHandOffDraft(sid, draft.text) }
            .take(32).associate { (sid, d) -> sid to d.copy(start = d.start.coerceIn(0, d.text.length),
                end = d.end.coerceIn(0, d.text.length)) }
        synchronized(this) {
            if (active !== registration) return
            retained.remove(key)
            if (captured.isNotEmpty()) retained[key] = captured
            while (retained.size > 5) retained.remove(retained.keys.first())
        }
    }
    @Synchronized fun take(key: DraftAccountKey): Map<String, PlainAccountDraft> =
        if (key.valid) retained.remove(key).orEmpty() else emptyMap()
    @Synchronized fun forgetOwner(owner: String) {
        retained.keys.filter { it.owner == owner }.forEach { retained.remove(it) }
        if (active?.key?.owner == owner) active = null
    }
    @Synchronized fun clear() { retained.clear(); active = null }
}
internal val accountDraftHandoff = AccountDraftHandoff()
