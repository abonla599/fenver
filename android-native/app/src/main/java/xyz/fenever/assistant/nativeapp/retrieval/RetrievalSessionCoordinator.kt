package xyz.fenever.assistant.nativeapp.retrieval

/** B2 cloud simulation only. No real platform grants, URIs, or file actions exist here. */
internal data class RetrievalSessionAuthority(
    val owner: String, val server: String, val route: String, val session: String,
    val generation: Long, val host: Any,
) {
    override fun toString() = "RetrievalSessionAuthority(redacted)"
}

internal enum class RetrievalSelectionKind { PICK, SHARE }

/** One exact selection result, never file permission. */
internal class RetrievalSelectionRequest internal constructor(
    private val instance: Any,
    val kind: RetrievalSelectionKind,
    internal val indexTicket: SyntheticSelectionTicket,
) {
    internal fun belongsTo(value: Any) = instance === value
    override fun toString() = "RetrievalSelectionRequest(redacted)"
}

internal data class RetrievalDocumentGrant(
    val key: SyntheticDocumentKey, val grantId: String, val request: RetrievalSelectionRequest,
) {
    override fun toString() = "RetrievalDocumentGrant(redacted)"
}

internal data class RetrievalPortMetadata(
    val grant: RetrievalDocumentGrant, val sourceLabel: String, val displayName: String,
    val declaredType: MetadataType? = null, val modifiedAtMillis: Long? = null,
    val sizeBytes: Long? = null, val userTags: Set<String> = emptySet(),
) {
    override fun toString() = "RetrievalPortMetadata(redacted)"
}

internal enum class RetrievalGrantState { ALLOWED, REVOKED, MISSING, UNKNOWN }
internal enum class RetrievalOpenStatus { OPENED, UNAVAILABLE, UNKNOWN }

/**
 * B2 port is a synthetic-only seam. Both metadata and result echo the exact grant.
 * [open] means a counted simulated action after explicit click, NOT a file-opening
 * API or actual platform permission. A platform adapter at this stage must always
 * refuse it. Future independently approved provider I/O must use a bounded I/O
 * entrypoint outside the Compose main dispatcher and independently recheck its
 * exact current grant before any real effect. No content is returned here.
 */
internal interface RetrievalAccessPort {
    fun grantState(grant: RetrievalDocumentGrant): RetrievalGrantState
    fun metadata(grant: RetrievalDocumentGrant): RetrievalPortMetadata?
    fun open(grant: RetrievalDocumentGrant): RetrievalOpenStatus
}

/**
 * Temporary foreground coordinator. All capabilities are process-local fake test
 * seams, never an operating-system grant. The host must supply current authority,
 * advancing generation/host on every identity, server, route or session change,
 * including A -> B -> A. A mismatch closes the instance irreversibly. Synchronous
 * calls permit deterministic fake tests; no production/UI route uses a real port.
 */
internal class RetrievalSessionCoordinator(
    private val authority: RetrievalSessionAuthority,
    private val currentAuthority: () -> RetrievalSessionAuthority?,
    private val port: RetrievalAccessPort,
) {
    companion object {
        private const val LIMIT = 200
        private val opaque = Regex("^[A-Za-z0-9_-]{1,64}$")
        private fun validAuthority(a: RetrievalSessionAuthority): Boolean =
            a.generation >= 0 && listOf(a.owner, a.server, a.route, a.session).all {
                it.isNotBlank() && it.length <= 512 && it.none(Character::isISOControl)
            }

        private fun matches(a: RetrievalSessionAuthority, b: RetrievalSessionAuthority): Boolean =
            a.owner == b.owner && a.server == b.server && a.route == b.route &&
                a.session == b.session && a.generation == b.generation && a.host === b.host

        private fun validGrant(g: RetrievalDocumentGrant) =
            opaque.matches(g.grantId) && opaque.matches(g.key.sourceId) && opaque.matches(g.key.documentId)
    }

    private val instance = Any()
    // B1 accepts opaque internal scope tokens, not physical server addresses or
    // account strings. The coordinator independently binds all actual authority.
    private val scope = RetrievalScope("b2_owner", "b2_namespace", "b2_session", authority.generation)
    private val index = SyntheticMetadataIndex(scope)
    private var closed = !validAuthority(authority)
    private var epoch = 0L
    private var pending: RetrievalSelectionRequest? = null
    private var processing: RetrievalSelectionRequest? = null
    private val active = linkedMapOf<SyntheticDocumentKey, RetrievalDocumentGrant>()
    private val revokedIds = mutableSetOf<String>()
    private val usedGrantIds = mutableSetOf<String>()
    private val latestTickets = mutableSetOf<CandidateTicket>()

    private fun current(): Boolean {
        if (closed) return false
        val live = try { currentAuthority() } catch (_: Exception) { null }
        if (live == null || !matches(authority, live)) {
            close()
            return false
        }
        return true
    }

    private fun currentAt(expected: Long): Boolean = current() && epoch == expected
    private fun synthetic(grant: RetrievalDocumentGrant) = SyntheticGrant(scope, grant.key, grant.grantId)

    /** Explicit user action only. Existing pending callback and all displayed
     * candidates are superseded, even if this new selection is later cancelled. */
    @Synchronized
    fun beginSelection(kind: RetrievalSelectionKind, explicitUserIntent: Boolean): RetrievalSelectionRequest? {
        if (!current()) return null
        epoch++
        latestTickets.clear()
        active.clear()
        pending = null
        processing = null
        val ticket = index.beginSelection(scope, explicitUserIntent) ?: return null
        return RetrievalSelectionRequest(instance, kind, ticket).also { pending = it }
    }

    @Synchronized
    fun cancelSelection(request: RetrievalSelectionRequest) {
        if (!current() || (pending !== request && processing !== request)) return
        pending = null
        processing = null
        epoch++
        latestTickets.clear()
        index.cancelSelection(scope, request.indexTicket)
    }

    private fun stopSelection(request: RetrievalSelectionRequest, result: SelectionResult): SelectionResult {
        if (processing === request) {
            processing = null
            index.cancelSelection(scope, request.indexTicket)
        }
        return result
    }

    private fun grantAllowed(grant: RetrievalDocumentGrant): Boolean =
        try { port.grantState(grant) == RetrievalGrantState.ALLOWED } catch (_: Exception) { false }

    /** Accept exactly one callback. Reject foreign, conflicting, malformed or
     * revoked grant batches before any port read, never silently use a subset. */
    @Synchronized
    fun completeSelection(
        request: RetrievalSelectionRequest, grants: List<RetrievalDocumentGrant>,
    ): SelectionResult {
        if (!current() || pending !== request) return SelectionResult.NoAuthorizedScope
        pending = null
        processing = request
        val op = epoch
        if (grants.isEmpty()) return stopSelection(request, SelectionResult.NoAuthorizedScope)
        if (grants.size > LIMIT || grants.any {
                it.request !== request || !validGrant(it) || it.grantId in revokedIds ||
                    it.grantId in usedGrantIds
            }) return stopSelection(request, SelectionResult.Rejected)
        val selected = grants.distinct()
        if (selected.map { it.key }.toSet().size != selected.size ||
            selected.map { it.grantId }.toSet().size != selected.size) {
            return stopSelection(request, SelectionResult.Rejected)
        }

        // A different request may not rebind an already admitted grant ID,
        // even if its prior attempt failed or its selection was replaced.
        if (usedGrantIds.size + selected.size > LIMIT) {
            close()
            return SelectionResult.Rejected
        }
        usedGrantIds.addAll(selected.map { it.grantId })

        // First verify the whole selection: denied/missing grant means no metadata
        // need be requested. Recheck immediately before and after each read.
        for (grant in selected) {
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            val permitted = grantAllowed(grant)
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            if (!permitted) {
                revoke(grant)
                return stopSelection(request, SelectionResult.Rejected)
            }
        }

        val documents = mutableListOf<SyntheticDocument>()
        for (grant in selected) {
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            val permitted = grantAllowed(grant)
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            if (!permitted) {
                revoke(grant)
                return stopSelection(request, SelectionResult.Rejected)
            }
            val data = try { port.metadata(grant) } catch (_: Exception) { null }
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            if (data == null || data.grant != grant || data.grant.request !== request) {
                return stopSelection(request, SelectionResult.Rejected)
            }
            val stillAllowed = grantAllowed(grant)
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            if (!stillAllowed) {
                revoke(grant)
                return stopSelection(request, SelectionResult.Rejected)
            }
            // Bounds and shape are checked again by B1 before any publication.
            // Copy tags only after checking their bound to avoid unbounded copy.
            if (data.userTags.size > 16) return stopSelection(request, SelectionResult.Rejected)
            documents.add(SyntheticDocument(grant.key, synthetic(grant), data.sourceLabel,
                data.displayName, data.declaredType, data.modifiedAtMillis, data.sizeBytes, data.userTags.toSet()))
        }

        // Revalidate all grants once more; one earlier document may have become
        // unavailable while later metadata was obtained.
        for (grant in selected) {
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            val permitted = grantAllowed(grant)
            if (!currentAt(op) || processing !== request) return stopSelection(request, SelectionResult.NoAuthorizedScope)
            if (!permitted) {
                revoke(grant)
                return stopSelection(request, SelectionResult.Rejected)
            }
        }

        val outcome = index.completeSelection(scope, request.indexTicket,
            selected.map(::synthetic), documents)
        processing = null
        if (outcome is SelectionResult.Ready && outcome.count == selected.size && currentAt(op)) {
            selected.forEach { active[it.key] = it }
            return outcome
        }
        // A malformed or unexpected partial result cannot leave metadata visible.
        active.clear()
        index.beginSelection(scope, false)
        return if (outcome is SelectionResult.Ready) SelectionResult.Rejected else outcome
    }

    /** Search only current authorized metadata. No content read or open; check
     * live fake grant state before returning candidates, invalidating old tickets. */
    @Synchronized
    fun search(query: RetrievalQuery): RetrievalResult {
        if (!current() || pending != null || processing != null) return RetrievalResult.NoAuthorizedScope
        epoch++
        latestTickets.clear()
        var op = epoch
        for (grant in active.values.toList()) {
            if (!currentAt(op)) return RetrievalResult.NoAuthorizedScope
            val permitted = grantAllowed(grant)
            if (!currentAt(op)) return RetrievalResult.NoAuthorizedScope
            if (!permitted) {
                revoke(grant)
                if (!current()) return RetrievalResult.NoAuthorizedScope
                op = epoch
            }
        }
        if (!currentAt(op)) return RetrievalResult.NoAuthorizedScope
        val result = index.search(scope, query)
        if (!currentAt(op)) return RetrievalResult.NoAuthorizedScope
        when (result) {
            is RetrievalResult.SingleCandidate -> latestTickets.add(result.candidate.ticket)
            is RetrievalResult.Ambiguous -> latestTickets.addAll(result.candidates.map { it.ticket })
            else -> {}
        }
        return result
    }

    /** No auto-selection, even for a unique result. Consume all current query
     * tickets before a simulated effect; a lost/unknown response never retries.
     * The port must independently validate its own grant at dispatch. */
    @Synchronized
    fun select(ticket: CandidateTicket, explicitUserClick: Boolean): RetrievalOpenStatus {
        if (!current() || !explicitUserClick || ticket !in latestTickets ||
            pending != null || processing != null) return RetrievalOpenStatus.UNAVAILABLE
        latestTickets.clear()
        val op = ++epoch
        val bound = index.syntheticGrantForCandidate(scope, ticket) ?: return RetrievalOpenStatus.UNAVAILABLE
        val grant = active[bound.key]?.takeIf { it.grantId == bound.grantId } ?: return RetrievalOpenStatus.UNAVAILABLE
        if (!currentAt(op) || grant.grantId in revokedIds) return RetrievalOpenStatus.UNAVAILABLE
        val allowed = grantAllowed(grant)
        if (!currentAt(op)) return RetrievalOpenStatus.UNAVAILABLE
        if (!allowed) {
            revoke(grant)
            return RetrievalOpenStatus.UNAVAILABLE
        }
        if (!currentAt(op)) return RetrievalOpenStatus.UNAVAILABLE
        val result = try { port.open(grant) } catch (_: Exception) { RetrievalOpenStatus.UNKNOWN }
        if (!currentAt(op)) return RetrievalOpenStatus.UNKNOWN
        if (result != RetrievalOpenStatus.OPENED) revoke(grant)
        return result
    }

    /** Exact synthetic revoke/delete notice. Invalidates pending callbacks and
     * all displayed candidates; tombstones the grant ID for this mount. */
    @Synchronized
    fun revoke(grant: RetrievalDocumentGrant): Boolean {
        if (!current() || !grant.request.belongsTo(instance) || !validGrant(grant)) return false
        // A contradictory grant with a reused ID must not be confused with the
        // active grant. Refuse rather than disclose what other record exists.
        val sameId = active.values.firstOrNull { it.grantId == grant.grantId }
        if (sameId != null && sameId != grant) return false
        if (grant.grantId !in revokedIds && revokedIds.size >= LIMIT) {
            close()
            return true
        }
        val changed = revokedIds.add(grant.grantId)
        val hadPending = pending != null || processing != null
        if (!changed && !hadPending && sameId == null) return false
        epoch++
        latestTickets.clear()
        pending = null
        processing = null
        active.entries.removeAll { it.value.grantId == grant.grantId }
        index.revoke(scope, synthetic(grant))
        return true
    }

    @Synchronized
    fun close() {
        closed = true
        epoch++
        pending = null
        processing = null
        latestTickets.clear()
        active.clear()
        revokedIds.clear()
        usedGrantIds.clear()
        index.close()
    }
}
