package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Avatar writes stay process-wide serialized for the same server-issued owner,
 * including a possible remount of the prior owner. Use the owner alone rather
 * than origin or generation so two aliases of the same account cannot overtake
 * each other. Distinct owners do not wait for an unrelated owner's slow IO.
 * A waiting operation is cancellable; its caller must capture/revalidate
 * credentials inside [run], not before admission. Idle entries are removed,
 * and no queue holds photo data beyond the caller's own lifetime.
 */
internal class AvatarWriteLane {
    private class Entry(val mutex: Mutex = Mutex(), var users: Int = 0)
    private val entries = mutableMapOf<String, Entry>()

    suspend fun <T> run(owner: String, block: suspend () -> T): T {
        val entry = synchronized(entries) {
            entries.getOrPut(owner) { Entry() }.also { it.users++ }
        }
        try {
            return entry.mutex.withLock { block() }
        } finally {
            synchronized(entries) {
                entry.users--
                if (entry.users == 0) entries.remove(owner)
            }
        }
    }
}
