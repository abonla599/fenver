package xyz.fenever.assistant.nativeapp.retrieval

import java.text.Normalizer
import java.util.Locale

/**
 * v0.43 B1: a deliberately unconnected, in-memory metadata matcher.
 *
 * Inputs and grants are synthetic test seams, NOT proof of Android/SAF permission.
 * No file, URI, network, persistence, model or open action exists here. A future
 * platform adapter must provide independently verified grants and current scope
 * at every boundary, and revalidate that grant on an explicit user selection.
 */
internal data class RetrievalScope(
    val owner: String, val namespace: String, val session: String, val generation: Long,
) {
    override fun toString() = "RetrievalScope(redacted)"
}

internal data class SyntheticDocumentKey(val sourceId: String, val documentId: String) {
    override fun toString() = "SyntheticDocumentKey(redacted)"
}

/** Exact caller-approved synthetic grant. Equal names are never identities. */
internal data class SyntheticGrant(val scope: RetrievalScope, val key: SyntheticDocumentKey, val grantId: String) {
    override fun toString() = "SyntheticGrant(redacted)"
}

internal enum class MetadataType { PDF, DOCX, XLSX, TEXT, IMAGE, OTHER }

internal data class SyntheticDocument(
    val key: SyntheticDocumentKey,
    val grant: SyntheticGrant,
    val sourceLabel: String,
    val displayName: String,
    val declaredType: MetadataType? = null,
    val modifiedAtMillis: Long? = null,
    val sizeBytes: Long? = null,
    val userTags: Set<String> = emptySet(),
) {
    override fun toString() = "SyntheticDocument(redacted)"
}

internal data class ModifiedWindow(val fromInclusiveMillis: Long, val untilExclusiveMillis: Long)
internal data class RetrievalQuery(
    val filenameFragment: String? = null,
    val stemSuffix: String? = null,
    val type: MetadataType? = null,
    val modified: ModifiedWindow? = null,
    val userTag: String? = null,
) {
    override fun toString() = "RetrievalQuery(redacted)"
}

internal enum class MatchBasis { EXACT_FILENAME, EXACT_STEM, CONTAINS, TWO_FRAGMENTS, FILTER_ONLY }

/** One-use synthetic selection authority; only the exact pending object may finish. */
internal class SyntheticSelectionTicket internal constructor() {
    override fun toString() = "SyntheticSelectionTicket(redacted)"
}

internal class CandidateTicket internal constructor(
    private val instance: Any, private val revision: Long, private val key: SyntheticDocumentKey,
) {
    internal fun keyFor(currentInstance: Any, currentRevision: Long): SyntheticDocumentKey? =
        key.takeIf { instance === currentInstance && revision == currentRevision }
    override fun toString() = "CandidateTicket(redacted)"
}

/** A candidate is display metadata only. It cannot be opened by this component. */
internal data class RetrievalCandidate(
    val sourceLabel: String, val displayName: String,
    val declaredType: MetadataType?, val modifiedAtMillis: Long?, val sizeBytes: Long?,
    val userTags: Set<String>, val basis: MatchBasis, val ticket: CandidateTicket,
) {
    override fun toString() = "RetrievalCandidate(redacted)"
}

internal sealed interface RetrievalResult {
    data object NoAuthorizedScope : RetrievalResult
    data object InvalidQuery : RetrievalResult
    data object NoMatch : RetrievalResult
    data class SingleCandidate(val candidate: RetrievalCandidate) : RetrievalResult
    data class Ambiguous(val candidates: List<RetrievalCandidate>) : RetrievalResult
}

internal sealed interface SelectionResult {
    data object NoAuthorizedScope : SelectionResult
    data object Rejected : SelectionResult
    data class Ready(val count: Int) : SelectionResult
}

/**
 * One foreground, owner/session/generation-bound index. All operations synchronous;
 * callers must not share between identities and must explicitly close on lifecycle
 * changes. A mismatching current scope closes this instance permanently. Updating
 * or revoking a selection invalidates all previously issued candidate tickets.
 */
internal class SyntheticMetadataIndex(private val scope: RetrievalScope) {
    companion object {
        private const val MAX_RECORDS = 200
        private const val MAX_QUERY = 128
        private const val MAX_NAME = 256
        private const val MAX_LABEL = 64
        private const val MAX_TAGS = 16
        private val opaque = Regex("^[A-Za-z0-9_-]{1,64}$")
        private fun validScope(s: RetrievalScope) =
            listOf(s.owner, s.namespace, s.session).all(opaque::matches) && s.generation >= 0
        private fun validGrant(g: SyntheticGrant) =
            validScope(g.scope) && opaque.matches(g.grantId) &&
                opaque.matches(g.key.sourceId) && opaque.matches(g.key.documentId)

        private fun validLabel(s: String, max: Int): Boolean {
            // Bound before normalization and reject raw paths/control characters.
            if (s.length > max * 2 || s.codePointCount(0, s.length) > max || s.isBlank()) return false
            val normalized = Normalizer.normalize(s, Normalizer.Form.NFKC)
            if (normalized == "." || normalized == "..") return false
            var i = 0
            while (i < normalized.length) {
                val cp = normalized.codePointAt(i)
                val kind = Character.getType(cp)
                if (cp == '/'.code || cp == '\\'.code || cp == ':'.code || Character.isISOControl(cp) ||
                    kind == Character.FORMAT.toInt() || kind == Character.SURROGATE.toInt() ||
                    kind == Character.LINE_SEPARATOR.toInt() || kind == Character.PARAGRAPH_SEPARATOR.toInt()) return false
                i += Character.charCount(cp)
            }
            return true
        }

        private fun normalized(s: String): String {
            val n = Normalizer.normalize(s, Normalizer.Form.NFKC).lowercase(Locale.ROOT)
            val out = StringBuilder()
            var i = 0
            while (i < n.length) {
                val cp = n.codePointAt(i)
                // Collapse punctuation, separator variants and whitespace. Keep
                // letters/digits including CJK, not arbitrary wildcard syntax.
                if (Character.isLetterOrDigit(cp) || Character.getType(cp) == Character.NON_SPACING_MARK.toInt()) {
                    out.appendCodePoint(cp)
                }
                i += Character.charCount(cp)
            }
            return out.toString()
        }

        private fun stem(name: String): String {
            val n = Normalizer.normalize(name, Normalizer.Form.NFKC)
            val dot = n.lastIndexOf('.')
            return if (dot > 0) n.substring(0, dot) else n
        }

        /** Exact tag after Unicode/case/space normalization, not fuzzy matching. */
        private fun tag(s: String) = Normalizer.normalize(s, Normalizer.Form.NFKC)
            .trim().lowercase(Locale.ROOT)

        private fun validTag(t: String) = validLabel(t, MAX_LABEL) && normalized(t).isNotEmpty()

        /** Bounded two literal fragments, both present and distinct, order insensitive.
         * This is intentionally not edit distance, NLP or arbitrary regex matching. */
        private fun twoFragments(needle: String, haystack: String): Boolean {
            val count = needle.codePointCount(0, needle.length)
            if (count < 4) return false
            for (split in 2..count - 2) {
                val offset = needle.offsetByCodePoints(0, split)
                val a = needle.substring(0, offset)
                val b = needle.substring(offset)
                if (a == b) continue
                // Two matches may be out of order, but must occupy distinct
                // spans: overlapping literal occurrences are not two fragments.
                val ia = haystack.indexOf(a)
                val ib = haystack.indexOf(b)
                if (ia >= 0 && ib >= 0 &&
                    (haystack.indexOf(b, ia + a.length) >= 0 ||
                     haystack.indexOf(a, ib + b.length) >= 0)) return true
            }
            return false
        }

        private fun validRecord(r: SyntheticDocument): Boolean =
            validLabel(r.displayName, MAX_NAME) && normalized(r.displayName).isNotEmpty() &&
                validLabel(r.sourceLabel, MAX_LABEL) &&
                (r.sizeBytes == null || r.sizeBytes >= 0) &&
                r.userTags.size <= MAX_TAGS && r.userTags.all(::validTag)
    }

    private data class Entry(
        val document: SyntheticDocument, val filename: String, val stem: String,
    )
    private val instance = Any()
    private var revision = 0L
    private var closed = !validScope(scope)
    private var selectionGranted = false
    private val entries = linkedMapOf<SyntheticDocumentKey, Entry>()
    private val revokedGrantIds = mutableSetOf<String>()
    private var pending: SyntheticSelectionTicket? = null

    private fun current(captured: RetrievalScope): Boolean {
        if (closed) return false
        if (captured != scope) {
            close()
            return false
        }
        return true
    }

    /** Explicit preparation invalidates all previous results and pending callbacks. */
    @Synchronized
    fun beginSelection(currentScope: RetrievalScope, explicitConsent: Boolean): SyntheticSelectionTicket? {
        if (!current(currentScope)) return null
        revision++
        entries.clear()
        selectionGranted = false
        pending = null
        if (!explicitConsent) return null
        return SyntheticSelectionTicket().also { pending = it }
    }

    @Synchronized
    fun cancelSelection(currentScope: RetrievalScope, ticket: SyntheticSelectionTicket) {
        if (current(currentScope) && pending === ticket) {
            pending = null
            revision++
        }
    }

    /** The supplied explicit grant set is independent of metadata. Unselected
     * or other-owner records are ignored without inspecting their metadata.
     * The selection ticket is consumed once, even on malformed/cancelled input.
     * An invalid/conflicting selected record rejects the entire new selection. */
    @Synchronized
    fun completeSelection(
        currentScope: RetrievalScope, ticket: SyntheticSelectionTicket,
        grants: Collection<SyntheticGrant>, records: Collection<SyntheticDocument>,
    ): SelectionResult {
        if (!current(currentScope) || pending !== ticket) return SelectionResult.NoAuthorizedScope
        pending = null
        if (grants.size > MAX_RECORDS || records.size > MAX_RECORDS) return SelectionResult.Rejected
        val accepted = grants.filter { it.scope == scope && it.grantId !in revokedGrantIds }.toSet()
        if (accepted.any { !validGrant(it) }) return SelectionResult.Rejected
        // Multiple conflicting grant IDs for the same opaque document, or a
        // reused grant ID for different documents, are not a valid selection.
        if (accepted.map { it.key }.toSet().size != accepted.size ||
            accepted.map { it.grantId }.toSet().size != accepted.size) return SelectionResult.Rejected
        val next = linkedMapOf<SyntheticDocumentKey, Entry>()
        for (r in records) {
            if (r.grant !in accepted) continue
            if (r.key != r.grant.key || !validRecord(r)) return SelectionResult.Rejected
            val copy = r.copy(userTags = r.userTags.toSet())
            val entry = Entry(copy, normalized(copy.displayName), normalized(stem(copy.displayName)))
            val old = next[r.key]
            if (old != null && old.document != copy) return SelectionResult.Rejected
            next[r.key] = entry
        }
        if (next.isEmpty()) return SelectionResult.NoAuthorizedScope
        entries.putAll(next)
        selectionGranted = true
        return SelectionResult.Ready(entries.size)
    }

    private fun validQuery(q: RetrievalQuery): Boolean {
        val parts = listOfNotNull(q.filenameFragment, q.stemSuffix, q.userTag)
        if (parts.any { !validLabel(it, MAX_QUERY) || normalized(it).isEmpty() }) return false
        if (q.modified != null && q.modified.fromInclusiveMillis >= q.modified.untilExclusiveMillis) return false
        return parts.isNotEmpty() || q.type != null || q.modified != null
    }

    private fun basis(e: Entry, fragment: String?): MatchBasis? {
        if (fragment == null) return MatchBasis.FILTER_ONLY
        return when {
            e.filename == fragment -> MatchBasis.EXACT_FILENAME
            e.stem == fragment -> MatchBasis.EXACT_STEM
            e.filename.contains(fragment) -> MatchBasis.CONTAINS
            twoFragments(fragment, e.stem) -> MatchBasis.TWO_FRAGMENTS
            else -> null
        }
    }

    private fun candidate(e: Entry, match: MatchBasis): RetrievalCandidate = e.document.let { r ->
        RetrievalCandidate(r.sourceLabel, r.displayName, r.declaredType, r.modifiedAtMillis,
            r.sizeBytes, r.userTags.toSet(), match, CandidateTicket(instance, revision, r.key))
    }

    @Synchronized
    fun search(currentScope: RetrievalScope, query: RetrievalQuery): RetrievalResult {
        if (!current(currentScope) || !selectionGranted) return RetrievalResult.NoAuthorizedScope
        if (!validQuery(query)) return RetrievalResult.InvalidQuery
        val fragment = query.filenameFragment?.let(::normalized)
        val suffix = query.stemSuffix?.let(::normalized)
        val wantedTag = query.userTag?.let(::tag)
        val matches = entries.values.mapNotNull { e ->
            val r = e.document
            if (query.type != null && r.declaredType != query.type) return@mapNotNull null
            if (query.modified != null && (r.modifiedAtMillis == null ||
                    r.modifiedAtMillis < query.modified.fromInclusiveMillis ||
                    r.modifiedAtMillis >= query.modified.untilExclusiveMillis)) return@mapNotNull null
            if (wantedTag != null && r.userTags.none { tag(it) == wantedTag }) return@mapNotNull null
            if (suffix != null && !e.stem.endsWith(suffix)) return@mapNotNull null
            basis(e, fragment)?.let { candidate(e, it) }
        }.sortedWith(compareBy<RetrievalCandidate>({ it.basis.ordinal },
            { normalized(it.displayName) }, { normalized(it.sourceLabel) },
            { it.ticket.keyFor(instance, revision)?.sourceId }, { it.ticket.keyFor(instance, revision)?.documentId }))
        return when (matches.size) {
            0 -> RetrievalResult.NoMatch
            1 -> RetrievalResult.SingleCandidate(matches.single())
            else -> RetrievalResult.Ambiguous(matches)
        }
    }

    /** Metadata-only resolution of a still-current ticket, never opens a document.
     * A future platform UI must also bind the live query and explicit candidate
     * selection to its actual current grant; this ticket is not file authority. */
    @Synchronized
    fun resolveCandidate(currentScope: RetrievalScope, ticket: CandidateTicket): RetrievalCandidate? {
        if (!current(currentScope) || !selectionGranted) return null
        val key = ticket.keyFor(instance, revision) ?: return null
        val entry = entries[key] ?: return null
        return candidate(entry, MatchBasis.FILTER_ONLY)
    }

    /** Internal B2 simulation seam: resolve the exact grant, never a file or URI.
     * Callers still must check the latest query ticket, explicit click and port authority. */
    @Synchronized
    fun syntheticGrantForCandidate(currentScope: RetrievalScope, ticket: CandidateTicket): SyntheticGrant? {
        if (!current(currentScope) || !selectionGranted) return null
        val key = ticket.keyFor(instance, revision) ?: return null
        return entries[key]?.document?.grant
    }

    /** Caller reports exact revocation/deletion; no fallback or implicit refresh. */
    @Synchronized
    fun revoke(currentScope: RetrievalScope, grant: SyntheticGrant): Boolean {
        if (!current(currentScope) || grant.scope != scope || !validGrant(grant)) return false
        // A grant revocation may arrive after replacement or while a selection
        // is pending. Tombstone the grant ID (not just the current entry) and
        // never accept a late callback under that old authority.
        if (grant.grantId !in revokedGrantIds && revokedGrantIds.size >= MAX_RECORDS) {
            close()
            return true
        }
        val changed = revokedGrantIds.add(grant.grantId)
        val removed = entries.values.any { it.document.grant.grantId == grant.grantId }
        entries.entries.removeAll { it.value.document.grant.grantId == grant.grantId }
        val hadPending = pending != null
        pending = null
        if (changed || removed || hadPending) revision++
        // The remaining authorized scope, if any, may be searched again.
        selectionGranted = entries.isNotEmpty()
        return changed || removed || hadPending
    }

    @Synchronized
    fun close() {
        closed = true
        selectionGranted = false
        entries.clear()
        revokedGrantIds.clear()
        pending = null
        revision++
    }
}
