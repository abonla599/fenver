package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.JsonArray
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
                            val rows: List<Row>, val revision: String, val legacyWire: JsonArray?)

    private var retry: Retry? = null
    class Retry(val ref: String)
    private var replacement: Replacement? = null
    class Replacement internal constructor(val userRef: String, val assistantRef: String, val version: String)

    fun beginRead(): Long {
        retry = null
        replacement = null
        return ++generation
    }

    fun isCurrentRead(read: Long) = read == generation

    fun reconcile(read: Long, identity: RenewalIdentity, id: String, epoch: Int,
                  rows: List<Row>, revision: String?, retryRef: String? = null,
                  legacyWire: JsonArray? = null): Retry? {
        if (read != generation) return null
        replacement = null
        base = revision?.takeIf { it.matches(Regex("[0-9a-f]{64}")) }?.let {
            Base(identity, id, epoch, rows.toList(), it, legacyWire)
        }
        retry = retryRef?.takeIf { base != null }?.let { Retry(it) }
        return retry
    }

    fun legacyPrefix(read: Long, identity: RenewalIdentity, id: String, epoch: Int, rows: List<Row>): JsonArray? {
        if (!isCurrentRead(read) || identity.server.isBlank() || !ready(identity, id, epoch, rows)) return null
        return base?.legacyWire
    }

    class RetryPermit(val ref: String, val permit: HistoryPermit)

    fun consumeRetry(expected: Retry, identity: RenewalIdentity, id: String, epoch: Int,
                     rows: List<Row>, ref: String): RetryPermit? {
        if (retry !== expected || expected.ref != ref) return null
        return consume(identity, id, epoch, rows)?.let { RetryPermit(ref, it) }
    }

    /** Bind an independently authenticated v2 eligibility reply to the exact
     * already-published canonical GET and its shared one-use write grant. */
    fun bindReplacement(read: Long, identity: RenewalIdentity, id: String, epoch: Int,
                        rows: List<Row>, receipt: AnswerReplacementEligibility): Replacement? {
        if (read != generation) return null
        replacement = null
        if (!receipt.eligible || receipt.sessionId != id || receipt.baseRevision != base?.revision ||
            !ready(identity, id, epoch, rows)) return null
        return Replacement(checkNotNull(receipt.userRef), checkNotNull(receipt.assistantRef), receipt.version)
            .also { replacement = it }
    }

    class ReplacementPermit(val userRef: String, val assistantRef: String, val permit: HistoryPermit,
                            val version: String = ANSWER_REPLACEMENT_VERSION, val contextPolicy: String? = null)

    fun consumeReplacement(expected: Replacement, identity: RenewalIdentity, id: String, epoch: Int,
                           rows: List<Row>, assistantRef: String, contextPolicy: String? = null): ReplacementPermit? {
        if (replacement !== expected || expected.assistantRef != assistantRef ||
            expected.version != replacementVersion(false, contextPolicy != null) ||
            (contextPolicy != null && contextPolicy != CURRENT_CHAT_POLICY)) return null
        return consume(identity, id, epoch, rows)?.let {
            ReplacementPermit(expected.userRef, expected.assistantRef, it, expected.version, contextPolicy)
        }
    }

    fun consumeEdit(expected: Replacement, identity: RenewalIdentity, id: String, epoch: Int,
                    rows: List<Row>, userRef: String, contextPolicy: String? = null): ReplacementPermit? {
        if (replacement !== expected || expected.userRef != userRef ||
            expected.version != replacementVersion(true, contextPolicy != null) ||
            (contextPolicy != null && contextPolicy != CURRENT_CHAT_POLICY)) return null
        return consume(identity, id, epoch, rows)?.let {
            ReplacementPermit(expected.userRef, expected.assistantRef, it, expected.version, contextPolicy)
        }
    }

    fun ready(identity: RenewalIdentity, id: String, epoch: Int, rows: List<Row>): Boolean =
        base?.let { it.identity == identity && it.id == id && it.epoch == epoch && it.rows == rows } == true

    fun consume(identity: RenewalIdentity, id: String, epoch: Int, rows: List<Row>): HistoryPermit? {
        val saved = base ?: return null
        if (!ready(identity, id, epoch, rows)) return null
        ++generation
        retry = null
        replacement = null
        base = null
        return HistoryPermit(identity, id, saved.revision)
    }
}
