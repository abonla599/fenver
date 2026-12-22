package xyz.fenever.assistant.nativeapp.ui

internal data class ProviderScopeKey(val owner: String, val server: String, val generation: Long, val admin: Boolean)
internal class ProviderReadTicket(val scope: ProviderScopeKey)
internal class ProviderReadCycle(private val scope: ProviderScopeKey?) {
    private var mounted = true
    private var latest: ProviderReadTicket? = null
    fun mounted(currentScope: ProviderScopeKey?): Boolean = mounted && scope != null && scope == currentScope
    fun begin(currentScope: ProviderScopeKey?): ProviderReadTicket? {
        if (!mounted(currentScope)) return null
        return ProviderReadTicket(scope ?: return null).also { latest = it }
    }
    fun current(ticket: ProviderReadTicket, currentScope: ProviderScopeKey?): Boolean =
        mounted(currentScope) && latest === ticket && ticket.scope == scope
    fun dispose() { mounted = false; latest = null }
}
internal class ProviderReadRepository<T : Any>(private val fetch: suspend () -> T) {
    suspend fun read(ticket: ProviderReadTicket, current: (ProviderReadTicket) -> Boolean): T? {
        if (!current(ticket)) return null
        return fetch().takeIf { current(ticket) }
    }
}
internal data class ProviderCatalogSnapshot<R : Any, P : Any>(
    val shared: List<R> = emptyList(), val mine: List<R> = emptyList(),
    val myDefault: String? = null, val presets: List<P> = emptyList(), val loaded: Boolean = false,
)
/** Cache may hold sanitized display records only, never an unmasked key, token or form. */
internal class ScopedProviderCatalog<R : Any, P : Any> {
    private var scope: ProviderScopeKey? = null
    private var snapshot = ProviderCatalogSnapshot<R, P>()
    private var ticket: ProviderReadTicket? = null
    @Synchronized fun adopt(currentScope: ProviderScopeKey?) {
        if (scope == currentScope) return
        scope = currentScope; snapshot = ProviderCatalogSnapshot(); ticket = null
    }
    @Synchronized fun snapshot(currentScope: ProviderScopeKey?): ProviderCatalogSnapshot<R, P> =
        if (currentScope != null && scope == currentScope) snapshot else ProviderCatalogSnapshot()
    @Synchronized fun begin(read: ProviderReadTicket, currentScope: ProviderScopeKey?): Boolean {
        if (read.scope != scope || read.scope != currentScope) return false
        ticket = read; return true
    }
    @Synchronized fun publish(read: ProviderReadTicket, response: ProviderCatalogSnapshot<R, P>,
                              currentScope: ProviderScopeKey?): Boolean {
        if (read.scope != scope || read.scope != currentScope || ticket !== read) return false
        snapshot = response.copy(shared = response.shared.toList(), mine = response.mine.toList(),
            presets = response.presets.toList(), loaded = true)
        ticket = null; return true
    }
}

/** Disk proof is origin/owner/role; fresh mount mints its own process generation.
 * Missing legacy proof makes only the warm model list unavailable, never deletes data. */
internal fun canWarmProviderSnapshot(storedOwner: String, storedOrigin: String, storedAdmin: Boolean?,
                                     current: ProviderScopeKey?): Boolean =
    current != null && storedOwner.isNotBlank() && storedOwner == current.owner &&
        storedOrigin.isNotBlank() && storedOrigin == current.server && storedAdmin == current.admin

/** A mounted host may learn a changed role, never a changed account/origin/generation. */
internal fun ProviderScopeKey.sameMountAs(mount: ProviderScopeKey?): Boolean =
    mount != null && owner == mount.owner && server == mount.server && generation == mount.generation

internal class ProviderAdoptionIntent(private val origin: ProviderScopeKey) {
    fun current(scope: ProviderScopeKey?): Boolean = origin.admin && scope == origin
    fun cleanupAllowed(adopted: ProviderScopeKey, current: ProviderScopeKey?): Boolean =
        adopted.server == origin.server && adopted == current
}
