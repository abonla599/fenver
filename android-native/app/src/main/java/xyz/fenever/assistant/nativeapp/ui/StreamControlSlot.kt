package xyz.fenever.assistant.nativeapp.ui

/**
 * Private mounted-run action claim, not a second turn lifecycle. The slot never
 * authorizes a request by itself: caller must check captured identity and the
 * transport must enforce the immutable scope. No UI StateFlow or persistence.
 *
 * The transport reports a run ID from upstream IO; UI action claims run on Main.
 * Slot publication and owner claims are synchronized, and cross-thread read-only
 * snapshots have volatile visibility. No scope checks or network I/O under locks.
 * The generic scope/job are opaque to this pure helper.
 */
internal class StreamControlSlot<S : Any, J : Any> {
    internal class Owner<S : Any, J : Any>(
        val scope: S, val job: J, val sessionId: String, val epoch: Int,
    ) {
        @Volatile
        var runId: String? = null
            private set
        @Volatile
        var stopClaimed = false
            private set
        @Volatile
        var detachRequested = false
            private set
        @Synchronized
        fun claimDetach(): Boolean {
            if (!stopClaimed || detachRequested) return false
            detachRequested = true
            return true
        }
        private var approval: String? = null
        private val seen = mutableSetOf<String>()
        private val claimed = mutableSetOf<String>()

        @Synchronized
        fun observeRun(id: String): Boolean {
            if (id.isBlank() || (runId != null && runId != id)) return false
            runId = id
            return true
        }

        @Synchronized
        fun claimStop(): Boolean {
            if (stopClaimed) return false
            stopClaimed = true
            return true
        }

        @Synchronized
        fun observeApproval(id: String): Boolean {
            if (id.isBlank() || stopClaimed || !seen.add(id)) return false
            approval = id
            return true
        }

        @Synchronized
        fun isApproval(id: String): Boolean = approval == id

        @Synchronized
        fun claimApproval(id: String): Boolean =
            !stopClaimed && isApproval(id) && claimed.add(id)
    }

    private var mounted = true
    @Volatile
    var active: Owner<S, J>? = null
        private set

    @Synchronized
    fun begin(scope: S, job: J, sessionId: String, epoch: Int): Owner<S, J> {
        check(mounted && active == null)
        return Owner(scope, job, sessionId, epoch).also { active = it }
    }

    fun current(owner: Owner<S, J>): Boolean = active === owner

    /** Publish only on the exact still-mounted run, atomically with release/begin. */
    @Synchronized
    fun observeRun(owner: Owner<S, J>, id: String): Boolean =
        active === owner && owner.observeRun(id)

    @Synchronized
    fun claimStop(owner: Owner<S, J>): Boolean = active === owner && owner.claimStop()

    @Synchronized
    fun detach(owner: Owner<S, J>): J? =
        if (active === owner && owner.claimDetach()) owner.job else null

    @Synchronized
    fun dispose() {
        mounted = false
        active = null
    }

    @Synchronized
    fun release(owner: Owner<S, J>) {
        if (current(owner)) active = null
    }
}
