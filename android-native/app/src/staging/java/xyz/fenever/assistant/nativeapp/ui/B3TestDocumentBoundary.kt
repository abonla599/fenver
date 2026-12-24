package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import xyz.fenever.assistant.nativeapp.retrieval.MetadataType
import xyz.fenever.assistant.nativeapp.retrieval.RetrievalResult
import xyz.fenever.assistant.nativeapp.retrieval.isB3FixtureName

/** A mount owns at most one OS request and one result. No second launch can
 * bind a delayed callback to new authority. Disposal consumes even an empty slot. */
internal class B3SingleReceiptSlot<T : Any> {
    private var used = false
    private var pending: T? = null
    @Synchronized fun arm(ticket: T): Boolean {
        if (used) return false
        used = true
        pending = ticket
        return true
    }
    @Synchronized fun take(): T? = pending.also { pending = null }
    @Synchronized fun close() { used = true; pending = null }
}

/** Main checks actual route before publication, including before Compose disposal;
 * an observed loss permanently retires this mount's worker lease. */
internal class B3MountLease(initiallyLive: Boolean) {
    private val live = AtomicBoolean(initiallyLive)
    fun isLive(): Boolean = live.get()
    fun allowsPublication(actualRouteCurrent: Boolean): Boolean {
        if (!actualRouteCurrent) retire()
        return live.get()
    }
    fun retire() { live.set(false) }
}

/** No unbounded IO pool or queued provider work: even a hung provider occupies
 * just one process-wide worker. A later mount must fail closed while it is busy.
 * UI cancellation retires authority, not a blocking IPC; the main thread never waits. */
internal class B3BoundedMetadataWorker {
    private val onWorker = ThreadLocal<Boolean>()
    private val executor = ThreadPoolExecutor(1, 1, 15L, TimeUnit.SECONDS,
        SynchronousQueue<Runnable>(), { task ->
            Thread(task, "fenver-stage-b3-metadata").apply { isDaemon = true }
        }, ThreadPoolExecutor.AbortPolicy()).apply { allowCoreThreadTimeOut(true) }

    fun isWorker(): Boolean = onWorker.get() == true
    fun tryExecute(action: () -> Unit): Boolean = try {
        executor.execute {
            onWorker.set(true)
            try { action() } finally { onWorker.remove() }
        }
        true
    } catch (_: RejectedExecutionException) { false }
}

/** Staging display only: the fixed name is a test convention, NOT provenance
 * or an additional permission. A non-matching result is never exposed in UI. */
internal const val B3_FIXTURE_STEM = "Fenver-B3-Test"
internal data class B3FixtureDisplay(
    val name: String, val type: MetadataType?,
    val sizeBytes: Long?, val modifiedAtMillis: Long?,
) {
    override fun toString() = "B3FixtureDisplay(redacted)"
}

internal fun b3FixtureDisplay(result: RetrievalResult): B3FixtureDisplay? {
    val c = (result as? RetrievalResult.SingleCandidate)?.candidate ?: return null
    if (!isB3FixtureName(c.displayName)) return null
    return B3FixtureDisplay(c.displayName, c.declaredType, c.sizeBytes, c.modifiedAtMillis)
}
