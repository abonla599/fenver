package xyz.fenever.assistant.nativeapp.update

import java.io.IOException
import java.util.concurrent.atomic.AtomicLong
import xyz.fenever.assistant.nativeapp.RenewalIdentity

/** Single request/download resource lease; no token or Android dependency.
 * attach/cancel are serialized so an early cancellation cannot miss the socket. */
internal class UpdateAttempt<C : Any>(val identity: RenewalIdentity, private val close: (C) -> Unit) {
    val id = ids.incrementAndGet()
    @Volatile private var cancelled = false
    private var connection: C? = null

    fun current(active: RenewalIdentity): Boolean = !cancelled && identity == active
    fun requireCurrent(active: RenewalIdentity) {
        if (!current(active)) throw IOException("更新已取消或服务地址已变化")
    }

    fun attach(resource: C, active: RenewalIdentity): Boolean {
        val accepted = synchronized(this) {
            if (!current(active) || connection != null) false
            else { connection = resource; true }
        }
        if (!accepted) runCatching { close(resource) }
        return accepted
    }

    fun release(resource: C) {
        val owned = synchronized(this) {
            if (connection !== resource) false else { connection = null; true }
        }
        if (owned) runCatching { close(resource) }
    }

    fun cancel() {
        val owned = synchronized(this) {
            cancelled = true
            connection.also { connection = null }
        }
        if (owned != null) runCatching { close(owned) }
    }

    companion object { private val ids = AtomicLong() }
}

internal data class UpdateAskStamp(val identity: RenewalIdentity, val askedAt: Long)
internal fun updateMayAsk(last: UpdateAskStamp?, identity: RenewalIdentity,
                          now: Long, cooldown: Long): Boolean =
    last == null || last.identity != identity || now - last.askedAt >= cooldown
