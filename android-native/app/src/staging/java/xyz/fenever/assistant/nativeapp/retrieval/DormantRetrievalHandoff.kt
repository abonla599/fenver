package xyz.fenever.assistant.nativeapp.retrieval

import java.util.concurrent.CancellationException
import java.util.concurrent.atomic.AtomicBoolean

/** The future host receives this opaque one-shot receipt, never a core request,
 * a platform ticket, a URI or an OS grant. */
internal class RetrievalHandoffTicket internal constructor() {
    override fun toString() = "RetrievalHandoffTicket(redacted)"
}

/**
 * Staging-only dormant handoff. No registered ActivityResult/receiver, UI caller
 * or real resolver invocation exists. One instance = one explicitly started
 * foreground selection; on retry/identity change/navigation create a fresh
 * instance and close the old one. Both sides are retired on every failed or
 * cancelled admitted operation. Never share the port/coordinator with a host.
 *
 * The supplied worker gate must be true only on an approved bounded non-main
 * worker. The core currently synchronously revalidates the port under its own
 * monitor; real provider IPC/threading needs separate review before activation.
 * This wrapper does not hold its own monitor across any worker IO or underlying
 * close. Tests supply only an in-memory fake resolver and worker gate.
 * A future host must use its current mount/query generation before applying any
 * returned immutable result: a lifecycle/search event after the final live check
 * may already have superseded it. A concurrent search here is refused, not queued.
 */
internal class DormantRetrievalHandoff(
    private val authority: RetrievalSessionAuthority,
    private val currentAuthority: () -> RetrievalSessionAuthority?,
    resolver: ExactDocumentMetadataResolver,
    private val workerAllowed: () -> Boolean = { false },
) {
    private enum class Phase { WAITING, ACCEPTED, COMPLETING, READY }
    private class Operation(val ticket: RetrievalHandoffTicket,
                            val request: RetrievalSelectionRequest,
                            val platformTicket: DocumentBatchTicket) {
        var phase = Phase.WAITING
        var grants = emptyList<RetrievalDocumentGrant>()
    }

    private val retired = AtomicBoolean(false)
    private var operation: Operation? = null
    // Register a single worker before dispatch. Core monitor can be held by
    // synchronous permission revalidation. Lifecycle close never waits for it.
    private var workerActive = false
    private var portRetired = false
    private var coreCleanupClaimed = false
    private val port = DormantDocumentRetrievalPort(resolver) { currentScope() != null }
    private val coordinator = RetrievalSessionCoordinator(authority, ::currentScope, port)

    private fun currentScope(): RetrievalSessionAuthority? {
        if (retired.get()) return null
        val candidate = try { currentAuthority() } catch (_: RuntimeException) { null } ?: return null
        return candidate.takeIf {
            it.owner == authority.owner && it.server == authority.server && it.route == authority.route &&
                it.session == authority.session && it.generation == authority.generation &&
                it.host === authority.host && !retired.get()
        }
    }

    private fun worker(): Boolean = try { workerAllowed() } catch (_: RuntimeException) { false }

    /** Only begin/accept use the monitor for non-I/O atomic ticket transitions. */
    fun begin(kind: RetrievalSelectionKind, explicitUserAction: Boolean): RetrievalHandoffTicket? {
        if (!explicitUserAction) return null
        val ticket = try {
            synchronized(this) {
                if (currentScope() == null || operation != null) return@synchronized null
                val request = coordinator.beginSelection(kind, true) ?: return@synchronized null
                val platform = port.begin(request, true) ?: return@synchronized null
                RetrievalHandoffTicket().also {
                    operation = Operation(it, request, platform)
                }
            }
        } catch (e: CancellationException) {
            close(); throw e
        } catch (_: RuntimeException) { null }
        if (ticket == null || currentScope() == null) { close(); return null }
        return ticket
    }

    /** The future callback supplies an already-parsed envelope. No work launches here. */
    fun accept(ticket: RetrievalHandoffTicket, result: ExactDocumentBatchResult?): Boolean {
        if (currentScope() == null) { close(); return false }
        val accepted = try {
            synchronized(this) {
                val op = operation ?: return false
                // A foreign late callback never affects a different handoff instance.
                if (op.ticket !== ticket) return false
                if (currentScope() == null || op.phase != Phase.WAITING ||
                    !port.accept(op.request, op.platformTicket, result)) false
                else { op.phase = Phase.ACCEPTED; true }
            }
        } catch (e: CancellationException) {
            close(); throw e
        } catch (_: RuntimeException) { false }
        if (!accepted || currentScope() == null) { close(); return false }
        return true
    }

    @Synchronized private fun captureCompletion(ticket: RetrievalHandoffTicket): Operation? {
        val op = operation ?: return null
        if (workerActive || op.ticket !== ticket || op.phase != Phase.ACCEPTED ||
            currentScope() == null) return null
        workerActive = true
        op.phase = Phase.COMPLETING
        return op
    }

    @Synchronized private fun owns(ticket: RetrievalHandoffTicket): Boolean = operation?.ticket === ticket

    @Synchronized private fun live(op: Operation, phase: Phase): Boolean =
        currentScope() != null && operation === op && op.phase == phase

    /** Explicit worker entry. No URI/port grant/request escapes; only all-or-nothing
     * SelectionResult. Cancellation retires both sides, even during provider work. */
    fun complete(ticket: RetrievalHandoffTicket, explicitUserAction: Boolean): SelectionResult {
        if (currentScope() == null) { close(); return SelectionResult.NoAuthorizedScope }
        if (!owns(ticket)) return SelectionResult.NoAuthorizedScope
        if (!explicitUserAction || !worker()) { close(); return SelectionResult.NoAuthorizedScope }
        val op = captureCompletion(ticket) ?: run { close(); return SelectionResult.NoAuthorizedScope }
        try {
            val grants = port.load(op.request, true) ?: run { close(); return SelectionResult.Rejected }
            if (!live(op, Phase.COMPLETING)) { close(); return SelectionResult.NoAuthorizedScope }
            val result = coordinator.completeSelection(op.request, grants)
            if (result !is SelectionResult.Ready || result.count != grants.size) {
                close()
                return if (result is SelectionResult.Ready) SelectionResult.Rejected else result
            }
            val published = synchronized(this) {
                if (!live(op, Phase.COMPLETING)) false else {
                    op.grants = grants.toList()
                    op.phase = Phase.READY
                    true
                }
            }
            if (!published || currentScope() == null) { close(); return SelectionResult.NoAuthorizedScope }
            return result
        } catch (e: CancellationException) {
            close(); throw e
        } catch (_: RuntimeException) {
            close(); return SelectionResult.Rejected
        } finally {
            finishWorker()
        }
    }

    @Synchronized private fun captureReady(): Operation? {
        if (workerActive) return null
        val ready = operation?.takeIf { live(it, Phase.READY) } ?: return null
        workerActive = true
        return ready
    }

    /** Only non-content metadata lookup; any lost lease retires the whole batch.
     * Grant revalidation may perform permission checks, so also worker-only. */
    fun search(query: RetrievalQuery): RetrievalResult {
        if (currentScope() == null || !worker()) { close(); return RetrievalResult.NoAuthorizedScope }
        val op = captureReady() ?: return RetrievalResult.NoAuthorizedScope
        try {
            val grants = op.grants
            if (grants.isEmpty() || !grants.all { port.grantState(it) == RetrievalGrantState.ALLOWED } ||
                !live(op, Phase.READY)) { close(); return RetrievalResult.NoAuthorizedScope }
            val result = coordinator.search(query)
            if (!live(op, Phase.READY) ||
                !grants.all { port.grantState(it) == RetrievalGrantState.ALLOWED } ||
                !live(op, Phase.READY)) { close(); return RetrievalResult.NoAuthorizedScope }
            return result
        } catch (e: CancellationException) {
            close(); throw e
        } catch (_: RuntimeException) {
            close(); return RetrievalResult.NoAuthorizedScope
        } finally {
            finishWorker()
        }
    }

    /** Never open or dispatch anything, even for a valid candidate. */
    fun open(): RetrievalOpenStatus = RetrievalOpenStatus.UNAVAILABLE

    fun cancel() = close()

    /** Claim core cleanup exactly once, after the port was retired and any
     * registered worker has left the core. Never acquire the core monitor here. */
    private fun claimCoreCleanup(): Boolean {
        if (!retired.get() || !portRetired || workerActive || coreCleanupClaimed) return false
        coreCleanupClaimed = true
        return true
    }

    private fun finishWorker() {
        val clean = synchronized(this) {
            workerActive = false
            claimCoreCleanup()
        }
        if (clean) coordinator.close()
    }

    /** Immediately invalidate authority and clear the platform lease. If a
     * worker is in synchronous core/permission revalidation, that worker will
     * clear the closed core in finally without making lifecycle/host close wait.
     * No wrapper monitor held while either underlying side closes. */
    fun close() {
        if (!retired.compareAndSet(false, true)) return
        synchronized(this) { operation = null }
        try {
            port.close()
        } finally {
            val clean = synchronized(this) {
                portRetired = true
                claimCoreCleanup()
            }
            if (clean) coordinator.close()
        }
    }
}
