package xyz.fenever.assistant.nativeapp.retrieval

/** A mount-local, non-saveable one-shot receipt. It contains no selected URI. */
internal class SingleFileRoundtripTicket internal constructor() {
    override fun toString() = "SingleFileRoundtripTicket(redacted)"
}

/**
 * Pure authority for a deliberately launched document-picker round trip.
 *
 * Keep one instance per mounted retrieval attempt, including a unique non-saveable
 * ActivityResult registry key. Never use this gate as proof of an OS URI grant:
 * the exact-document parser, port and grant revalidation remain independent.
 *
 * A host may accept a result before ON_RESUME, but may not query metadata until
 * both the single picker return and a second explicit, resumed approval. The
 * only lifecycle exception is one bounded intentional launch/pause/(stop)/return
 * sequence. Android lifecycle observations alone cannot identify the other
 * foreground activity: an unproven result is always rejected, and there is no
 * background exemption for provider work or a subsequent lifecycle departure.
 *
 * currentScope must be a thread-safe, immutable identity/route/mount-epoch
 * check independent of this gate. retire closes the underlying handoff and
 * must not wait for provider IPC. Neither callback runs under the gate lock.
 * scope/workerScope may be invoked by the underlying handoff while it has its
 * own locks: they latch invalidation but NEVER invoke retire there. An observed
 * mismatch cannot be revived; host lifecycle/dispose/close delivers retirement.
 */
internal class SingleFileRoundtripGate(
    private val currentScope: () -> Boolean,
    private val retire: () -> Unit,
    initiallyResumed: Boolean = false,
    private val nowMillis: () -> Long = { System.nanoTime() / 1_000_000L },
) {
    private enum class Phase { IDLE, BEGUN, LAUNCHED, RECEIPT, READING, READY, CLOSED }
    private val lock = Any()
    private var phase = Phase.IDLE
    private var foreground = initiallyResumed
    private var ticket: SingleFileRoundtripTicket? = null
    private var pausedOnce = false
    private var stoppedOnce = false
    private var launchedAt: Long? = null
    private var retirementDelivered = false

    private fun scopeCurrent(): Boolean = try { currentScope() } catch (_: RuntimeException) { false }
    private fun time(): Long? = try { nowMillis() } catch (_: RuntimeException) { null }

    private fun invalidateLocked() {
        phase = Phase.CLOSED
        ticket = null
        foreground = false
        launchedAt = null
    }

    private fun validLocked(external: Boolean, now: Long?): Boolean {
        if (phase == Phase.CLOSED) return false
        if (!external) {
            invalidateLocked()
            return false
        }
        // Includes time waiting for return and explicit metadata confirmation;
        // no clock is needed once the picker receipt has been consumed.
        if (phase == Phase.LAUNCHED || phase == Phase.RECEIPT) {
            val start = launchedAt
            if (start == null || now == null || now < start || now - start >= ROUNDTRIP_MILLIS) {
                invalidateLocked()
                return false
            }
        }
        return true
    }

    private fun notifyRetired() {
        val notify = synchronized(lock) {
            if (phase != Phase.CLOSED || retirementDelivered) false
            else { retirementDelivered = true; true }
        }
        if (notify) retire()
    }

    /** Ownership is valid during the single admitted picker pause, but not
     * during ordinary background or after timeout, mismatch or cancellation. */
    fun scope(): Boolean {
        val external = scopeCurrent()
        val now = time()
        return synchronized(lock) {
            validLocked(external, now) && (foreground ||
                (pausedOnce && (phase == Phase.LAUNCHED || phase == Phase.RECEIPT)))
        }
    }

    /** For an explicitly approved metadata load or subsequent metadata-only
     * search. Does not imply permission to run on the Android main thread. */
    fun workerScope(): Boolean {
        val external = scopeCurrent()
        val now = time()
        return synchronized(lock) {
            validLocked(external, now) && foreground &&
                (phase == Phase.READING || phase == Phase.READY)
        }
    }

    /** One call per mounted gate; rejection cannot silently create a new lease. */
    fun begin(explicit: Boolean): SingleFileRoundtripTicket? {
        val external = scopeCurrent()
        val now = time()
        val result = synchronized(lock) {
            if (!validLocked(external, now) || !explicit || !foreground || phase != Phase.IDLE) null
            else SingleFileRoundtripTicket().also { ticket = it; phase = Phase.BEGUN }
        }
        notifyRetired()
        return result
    }

    /** Invoke immediately before actual launch. On launcher exceptions close. */
    fun markLaunched(receipt: SingleFileRoundtripTicket): Boolean {
        val external = scopeCurrent()
        val now = time()
        val accepted = synchronized(lock) {
            if (!validLocked(external, now) || ticket !== receipt) false
            else if (!foreground || phase != Phase.BEGUN || now == null) {
                invalidateLocked(); false
            } else {
                launchedAt = now
                phase = Phase.LAUNCHED
                true
            }
        }
        notifyRetired()
        return accepted
    }

    fun paused() {
        val external = scopeCurrent()
        val now = time()
        synchronized(lock) {
            if (validLocked(external, now)) {
                if (phase == Phase.LAUNCHED && foreground && !pausedOnce) {
                    pausedOnce = true
                    foreground = false
                } else invalidateLocked()
            }
        }
        notifyRetired()
    }

    fun stopped() {
        val external = scopeCurrent()
        val now = time()
        synchronized(lock) {
            if (validLocked(external, now)) {
                if (pausedOnce && !foreground && !stoppedOnce &&
                    (phase == Phase.LAUNCHED || phase == Phase.RECEIPT)) stoppedOnce = true
                else invalidateLocked()
            }
        }
        notifyRetired()
    }

    fun resumed() {
        val external = scopeCurrent()
        val now = time()
        synchronized(lock) {
            if (validLocked(external, now)) {
                if (phase == Phase.IDLE) foreground = true
                else if (!foreground && pausedOnce &&
                    (phase == Phase.LAUNCHED || phase == Phase.RECEIPT)) foreground = true
                else invalidateLocked()
            }
        }
        notifyRetired()
    }

    /** The host has parsed the actual picker result without querying a provider.
     * A cancellation, malformed envelope, duplicate or unobserved pause fails
     * closed. A callback from another mount is not this mount's receipt. */
    fun acceptReceipt(receipt: SingleFileRoundtripTicket, valid: Boolean): Boolean {
        val external = scopeCurrent()
        val now = time()
        val accepted = synchronized(lock) {
            if (!validLocked(external, now) || ticket !== receipt) false
            else if (!valid || phase != Phase.LAUNCHED || !pausedOnce) {
                invalidateLocked(); false
            } else {
                phase = Phase.RECEIPT
                true
            }
        }
        notifyRetired()
        return accepted
    }

    fun canApproveMetadata(receipt: SingleFileRoundtripTicket): Boolean {
        val external = scopeCurrent()
        val now = time()
        return synchronized(lock) {
            validLocked(external, now) && ticket === receipt && foreground && phase == Phase.RECEIPT
        }
    }

    /** Deliberately separate from the OS result and main-thread callback. */
    fun approveMetadata(receipt: SingleFileRoundtripTicket, explicit: Boolean): Boolean {
        val external = scopeCurrent()
        val now = time()
        val approved = synchronized(lock) {
            if (!validLocked(external, now) || ticket !== receipt) false
            else if (!explicit || !foreground || phase != Phase.RECEIPT) {
                invalidateLocked(); false
            } else {
                phase = Phase.READING
                launchedAt = null
                true
            }
        }
        notifyRetired()
        return approved
    }

    /** Host publication point after the worker returned; a stale result is
     * never displayed. Still recheck canPublish and mount/query generation at
     * application of any subsequent immutable search result. */
    fun metadataReady(receipt: SingleFileRoundtripTicket, success: Boolean): Boolean {
        val external = scopeCurrent()
        val now = time()
        val ready = synchronized(lock) {
            if (!validLocked(external, now) || ticket !== receipt) false
            else if (!success || !foreground || phase != Phase.READING) {
                invalidateLocked(); false
            } else {
                phase = Phase.READY
                true
            }
        }
        notifyRetired()
        return ready
    }

    fun canPublish(receipt: SingleFileRoundtripTicket): Boolean {
        val external = scopeCurrent()
        val now = time()
        return synchronized(lock) {
            validLocked(external, now) && ticket === receipt && foreground && phase == Phase.READY
        }
    }

    /** End the mount on navigation, identity switch, refusal, cancellation,
     * launch failure, disposal or timeout. Never start another attempt here. */
    fun close() {
        synchronized(lock) { invalidateLocked() }
        notifyRetired()
    }

    companion object {
        internal const val ROUNDTRIP_MILLIS = 120_000L
    }
}
