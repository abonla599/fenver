package xyz.fenever.assistant.nativeapp

import okhttp3.Response

internal fun Response.historyRevision(): String? =
    headers("X-Fenver-History-Revision").singleOrNull()?.takeIf {
        code == 200 && priorResponse == null && it.matches(Regex("[0-9a-f]{64}"))
    }

/** Never attach a read token to a general-purpose message scope. */
internal class HistoryPermit(private val identity: RenewalIdentity, private val id: String, revision: String) {
    private val value = java.util.concurrent.atomic.AtomicReference(revision)
    fun take(scope: MessageScope, sessionId: String): String {
        check(scope.renewal?.identity == identity && scope.owner == identity.owner &&
            scope.server == identity.server && sessionId == id)
        return checkNotNull(value.getAndSet(null))
    }
}

/** Main-thread only. Bind only after publishing the reconciled GET projection.
 * Starting a mutation retires all older reads, including a suspended idle poll. */
internal class HistoryRevision<Row> {
    private var generation = 0L
    private var base: Base<Row>? = null
    private class Base<Row>(val identity: RenewalIdentity, val id: String, val epoch: Int,
                            val rows: List<Row>, val revision: String)

    fun beginRead() = ++generation

    fun reconcile(read: Long, identity: RenewalIdentity, id: String, epoch: Int,
                  rows: List<Row>, revision: String?) {
        if (read != generation) return
        base = revision?.takeIf { it.matches(Regex("[0-9a-f]{64}")) }?.let {
            Base(identity, id, epoch, rows.toList(), it)
        }
    }

    fun ready(identity: RenewalIdentity, id: String, epoch: Int, rows: List<Row>): Boolean =
        base?.let { it.identity == identity && it.id == id && it.epoch == epoch && it.rows == rows } == true

    fun consume(identity: RenewalIdentity, id: String, epoch: Int, rows: List<Row>): HistoryPermit? {
        val saved = base ?: return null
        if (!ready(identity, id, epoch, rows)) return null
        ++generation
        base = null
        return HistoryPermit(identity, id, saved.revision)
    }
}
