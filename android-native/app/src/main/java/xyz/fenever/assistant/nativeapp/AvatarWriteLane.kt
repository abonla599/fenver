package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Avatar writes are infrequent and process-wide serialized, including a
 * possible remount of the prior owner. A waiting operation is cancellable;
 * its caller must capture/revalidate credentials inside [run], not before
 * admission. No queue holds photo data beyond the caller's own lifetime.
 */
internal class AvatarWriteLane {
    private val mutex = Mutex()

    suspend fun <T> run(block: suspend () -> T): T = mutex.withLock { block() }
}
