package xyz.fenever.assistant.nativeapp.ui

/** One mounted queue owner; immutable list values allow independent Compose
 * bucket observation. No durable storage, transport or implicit dispatch. */
internal class RelayQueueBuckets<T>(
    private val queues: MutableMap<String, List<T>>,
    private val paused: MutableMap<String, Boolean>,
    private val id: (T) -> String,
    private val chars: (T) -> Int,
) {
    fun items(key: String): List<T> = queues[key].orEmpty()
    fun isPaused(key: String): Boolean = paused[key] == true
    // A pause belongs to existing pending intents, not to future messages.
    // In particular, an idle ON_STOP must not poison the next foreground turn.
    fun pause(key: String) {
        if (items(key).isNotEmpty()) paused[key] = true else paused.remove(key)
    }
    fun resume(key: String) { paused.remove(key) }
    private fun replaceItems(key: String, next: List<T>) {
        if (next.isEmpty()) {
            queues.remove(key)
            paused.remove(key)
        } else queues[key] = next
    }
    fun enqueue(key: String, item: T): Boolean {
        val items = items(key)
        // A queued intent has one identity within its conversation. Repeated
        // callbacks must not put the same intent into dispatch order twice.
        if (items.any { id(it) == id(item) } ||
            items.size >= 20 || items.sumOf { chars(it).toLong() } + chars(item) > 20_000) return false
        queues[key] = items + item
        return true
    }
    fun retain(key: String, item: T) {
        val rest = items(key)
        if (rest.none { id(it) == id(item) }) queues[key] = listOf(item) + rest
        pause(key)
    }
    fun takeHead(key: String, expected: T): Boolean {
        val items = items(key)
        if (items.firstOrNull() != expected) return false
        replaceItems(key, items.drop(1))
        return true
    }
    fun take(key: String, expected: T): Boolean {
        val items = items(key)
        if (expected !in items) return false
        replaceItems(key, items.filter { id(it) != id(expected) })
        return true
    }
    /** Commit a user reorder only if the entire rendered queue is still current.
     * A dispatch claim, edit, insertion or deletion invalidates the snapshot.
     * Moving a pending item changes no pause flag, dispatch slot or payload. */
    fun move(key: String, expected: List<T>, itemId: String, target: Int): Boolean {
        val current = items(key)
        if (current != expected || target !in current.indices) return false
        val index = current.indexOfFirst { id(it) == itemId }
        if (index < 0) return false
        if (index == target) return true
        queues[key] = current.toMutableList().apply { add(target, removeAt(index)) }.toList()
        return true
    }
    fun edit(key: String, itemId: String, update: (T) -> T): Boolean {
        val before = items(key)
        if (before.none { id(it) == itemId }) return false
        val after = before.map { if (id(it) == itemId) update(it) else it }
        // Editing changes the payload, never the identity used by exact claims
        // and reorder snapshots. Do not allow an edit to alias a different item.
        if (before.indices.any { id(before[it]) != id(after[it]) }) return false
        // Keep the same text budget as enqueue. A failed preflight may restore
        // an extra item to a full queue; allow edits that reduce that backlog
        // but never let editing increase an already over-limit bucket.
        val previousChars = before.sumOf { chars(it).toLong() }
        val proposedChars = after.sumOf { chars(it).toLong() }
        if (proposedChars > 20_000 && proposedChars > previousChars) return false
        queues[key] = after
        return true
    }
    fun delete(key: String, itemId: String) {
        val rest = items(key).filter { id(it) != itemId }
        replaceItems(key, rest)
    }
    fun clear() { queues.clear(); paused.clear() }
}
