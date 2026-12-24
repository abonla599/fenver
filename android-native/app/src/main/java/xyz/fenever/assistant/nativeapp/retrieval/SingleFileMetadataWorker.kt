package xyz.fenever.assistant.nativeapp.retrieval

import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

/** One process-wide worker with no backlog. Closing a mount invalidates its
 * lease immediately; a hung provider cannot accumulate jobs across mounts. */
private object SingleFileMetadataExecutor {
    val executor = ThreadPoolExecutor(1, 1, 15L, TimeUnit.SECONDS,
        SynchronousQueue<Runnable>(), { task ->
            Thread(task, "fenver-single-file-metadata").apply { isDaemon = true }
        }, ThreadPoolExecutor.AbortPolicy()).apply { allowCoreThreadTimeOut(true) }
}

/** Per-facade worker identity, shared capacity. A stage task cannot be confused
 * with a product task even though both share the underlying executor. */
internal class SingleFileMetadataWorker {
    private val onWorker = ThreadLocal<Boolean>()

    fun isWorker(): Boolean = onWorker.get() == true
    fun tryExecute(action: () -> Unit): Boolean = try {
        SingleFileMetadataExecutor.executor.execute {
            onWorker.set(true)
            try { action() } finally { onWorker.remove() }
        }
        true
    } catch (_: RejectedExecutionException) { false }
}

internal val singleFileMetadataWorker = SingleFileMetadataWorker()
