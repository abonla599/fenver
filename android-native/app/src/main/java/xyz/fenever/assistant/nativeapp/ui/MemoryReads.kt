package xyz.fenever.assistant.nativeapp.ui

/** Identity only: no credential/token or authorization header is kept in UI state. */
internal data class MemoryScopeKey(val owner: String, val server: String, val generation: Long)
internal class MemoryReadTicket(val scope: MemoryScopeKey, val query: String)

/** Each mounted page has one active read; the submitted query never changes during a
 * request. Scope generation closes an A -> B -> A or same-UID/new-origin race. */
internal class MemoryReadCycle(private val scope: MemoryScopeKey?) {
    private var mounted = true
    private var active: MemoryReadTicket? = null

    fun mounted(currentScope: MemoryScopeKey?): Boolean =
        mounted && scope != null && scope == currentScope

    fun begin(query: String, currentScope: MemoryScopeKey?): MemoryReadTicket? {
        if (!mounted(currentScope)) return null
        val identity = scope ?: return null
        return MemoryReadTicket(identity, query).also { active = it }
    }

    fun current(ticket: MemoryReadTicket, currentScope: MemoryScopeKey?): Boolean =
        mounted(currentScope) && active === ticket && ticket.scope == scope

    fun invalidate() { active = null }

    fun dispose() {
        mounted = false
        active = null
    }
}

/** Read-only endpoint contract: list 50, search 20. No retries or writes are
 * added here. The existing Api transport remains the authentication authority. */
internal class MemoryReadRepository<T : Any>(
    private val listRaw: suspend (MemoryScopeKey, Int) -> T,
    private val searchRaw: suspend (MemoryScopeKey, String, Int) -> T,
) {
    suspend fun read(ticket: MemoryReadTicket, current: () -> Boolean): T? {
        if (!current()) return null
        val result = if (ticket.query.isBlank()) listRaw(ticket.scope, 50) else searchRaw(ticket.scope, ticket.query, 20)
        return result.takeIf { current() }
    }
}

internal data class MemoryCacheSnapshot<T : Any>(
    val items: List<T> = emptyList(),
    val loaded: Boolean = false,
    val count: String = "",
)

internal fun memoryCountLabel(size: Int): String = if (size >= 50) "50+ 条" else "$size 条"

internal class MemoryCacheTicket(val scope: MemoryScopeKey, val list: Boolean)
internal data class MemoryListPublication(val count: String?)

/** One process-local warm snapshot. All reads/writes/adoption are synchronized;
 * the count label and loaded-list flags cannot publish for a previous scope.
 * Count-only prefetch does not mark the list loaded. A list refresh owns both
 * lanes, but later count-only prefetch cannot discard a valid list cache. */
internal class ScopedMemoryCache<T : Any> {
    private var scope: MemoryScopeKey? = null
    private var snapshot = MemoryCacheSnapshot<T>()
    private var latestCount: MemoryCacheTicket? = null
    private var latestList: MemoryCacheTicket? = null

    @Synchronized
    fun adopt(currentScope: MemoryScopeKey?) {
        if (scope == currentScope) return
        scope = currentScope
        snapshot = MemoryCacheSnapshot()
        latestCount = null
        latestList = null
    }

    @Synchronized
    fun snapshot(currentScope: MemoryScopeKey?): MemoryCacheSnapshot<T> =
        if (currentScope != null && scope == currentScope) snapshot else MemoryCacheSnapshot()

    /** A memory write may already have reached the server even if a later
     * read fails or the settings page closes. Retire warm values and both
     * in-flight read lanes, but never invalidate another identity's cache. */
    @Synchronized
    fun invalidate(currentScope: MemoryScopeKey): Boolean {
        if (scope != currentScope) return false
        snapshot = MemoryCacheSnapshot()
        latestCount = null
        latestList = null
        return true
    }

    @Synchronized
    fun beginCount(read: MemoryReadTicket): MemoryCacheTicket? {
        if (scope != read.scope || read.query.isNotBlank()) return null
        return MemoryCacheTicket(read.scope, false).also { latestCount = it }
    }

    @Synchronized
    fun beginList(read: MemoryReadTicket): MemoryCacheTicket? {
        if (scope != read.scope || read.query.isNotBlank()) return null
        return MemoryCacheTicket(read.scope, true).also {
            latestList = it
            latestCount = it
        }
    }

    @Synchronized
    fun publishCount(ticket: MemoryCacheTicket, count: String, currentScope: MemoryScopeKey?): Boolean {
        if (ticket.list || ticket.scope != scope || ticket.scope != currentScope ||
            latestCount !== ticket || count.isBlank()) return false
        snapshot = snapshot.copy(count = count)
        latestCount = null
        return true
    }

    @Synchronized
    fun publishList(ticket: MemoryCacheTicket, items: List<T>,
                    currentScope: MemoryScopeKey?): MemoryListPublication? {
        if (!ticket.list || ticket.scope != scope || ticket.scope != currentScope ||
            latestList !== ticket) return null
        val count = if (latestCount === ticket) memoryCountLabel(items.size) else null
        snapshot = snapshot.copy(items = items.toList(), loaded = true,
            count = count ?: snapshot.count)
        latestList = null
        if (latestCount === ticket) latestCount = null
        return MemoryListPublication(count)
    }
}
