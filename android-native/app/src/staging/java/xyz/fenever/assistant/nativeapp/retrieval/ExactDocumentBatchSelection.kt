package xyz.fenever.assistant.nativeapp.retrieval

import java.util.concurrent.CancellationException

internal const val MAX_EXACT_DOCUMENT_BATCH = 200
internal enum class DocumentSelectionSource { OPEN_DOCUMENT, EXPLICIT_SHARE }

/** URI remains platform-private. A share result is not authorization to read until an
 * explicitly initiated single-use in-memory handoff ticket accepts that result. */
internal class ExactDocumentBatchResult private constructor(
    val source: DocumentSelectionSource,
    private val uris: List<String>,
) {
    override fun toString() = "ExactDocumentBatchResult(redacted)"
    internal fun snapshot(): List<String> = uris.toList()
    companion object {
        /** Validate the complete raw selection BEFORE dedup; only byte-identical URI strings
         * are equivalent. A conflicting duplicate/mixed flag invalidates the whole batch. */
        fun validate(source: DocumentSelectionSource, raw: List<ExactPickerResult>): ExactDocumentBatchResult? {
            if (raw.size !in 1..MAX_EXACT_DOCUMENT_BATCH) return null
            val unique = LinkedHashSet<String>()
            for (r in raw) {
                if (!r.readGrant || r.prefixGrant || !r.oneDocument ||
                    !ExactDocumentSelection.validExactDocumentUri(r.uri)) return null
                unique += r.uri
            }
            return ExactDocumentBatchResult(source, unique.toList())
        }
    }
}

/** Pure handoff envelope parser; Android supplies only raw URI strings and
 * actual flags. Exact lexical equality is intentional; no canonicalization. */
internal object ExactDocumentBatchParser {
    fun picker(dataUri: String?, clip: List<String>?, readGrant: Boolean,
               prefixGrant: Boolean): ExactDocumentBatchResult? {
        val selected = if (clip == null) dataUri?.let { listOf(it) } ?: return null
            else {
                if (clip.size !in 1..MAX_EXACT_DOCUMENT_BATCH ||
                    (dataUri != null && dataUri != clip.first())) return null
                clip
            }
        return make(DocumentSelectionSource.OPEN_DOCUMENT, selected, readGrant, prefixGrant)
    }

    fun share(explicitUserAction: Boolean, multiple: Boolean, streams: List<String>?,
              dataUri: String?, clip: List<String>?, readGrant: Boolean,
              prefixGrant: Boolean): ExactDocumentBatchResult? {
        if (!explicitUserAction || streams == null || streams.size !in 1..MAX_EXACT_DOCUMENT_BATCH ||
            (!multiple && streams.size != 1) || (clip != null && clip != streams) ||
            (dataUri != null && dataUri != streams.first())) return null
        // Intentionally rejects typical arbitrary FileProvider shares in this
        // dormant version; only exact SAF document URIs qualify.
        return make(DocumentSelectionSource.EXPLICIT_SHARE, streams, readGrant, prefixGrant)
    }

    private fun make(source: DocumentSelectionSource, uris: List<String>, readGrant: Boolean,
                     prefixGrant: Boolean): ExactDocumentBatchResult? {
        if (uris.size !in 1..MAX_EXACT_DOCUMENT_BATCH) return null
        return ExactDocumentBatchResult.validate(source, uris.map {
            ExactPickerResult(it, readGrant, prefixGrant, true)
        })
    }
}

internal class DocumentBatchTicket internal constructor() {
    override fun toString() = "DocumentBatchTicket(redacted)"
}
internal class DocumentBatchHandle internal constructor() {
    override fun toString() = "DocumentBatchHandle(redacted)"
}
internal class DocumentBatchItemHandle internal constructor() {
    override fun toString() = "DocumentBatchItemHandle(redacted)"
}
internal data class SelectedDocumentRecord(
    val handle: DocumentBatchItemHandle, val metadata: SelectedDocumentMetadata,
) {
    override fun toString() = "SelectedDocumentRecord(redacted)"
}

/** Separate batch lease, staged only. No partial publication. All URI grant checks
 * and metadata calls run outside monitor; caller must dispatch bounded worker IO
 * and close scope on lifecycle events. Revalidate again at every consumer boundary. */
internal class ExactDocumentBatchSelection(
    private val resolver: ExactDocumentMetadataResolver,
    private val currentAuthority: () -> Boolean,
) {
    private class Pending(val ticket: DocumentBatchTicket, val source: DocumentSelectionSource)
    private class Item(val handle: DocumentBatchItemHandle, val uri: String)
    private class Batch(val handle: DocumentBatchHandle, val items: List<Item>) {
        var readStarted = false
        var metadataComplete = false
    }

    private var pending: Pending? = null
    private var batch: Batch? = null
    private var closed = false
    private fun invalidate() { pending = null; batch = null }
    private fun current(): Boolean {
        if (closed) return false
        val authorized = try { currentAuthority() } catch (_: RuntimeException) { false }
        if (!authorized) { closed = true; invalidate() }
        return authorized
    }

    @Synchronized fun begin(source: DocumentSelectionSource, explicitUserAction: Boolean): DocumentBatchTicket? {
        if (!current() || !explicitUserAction) return null
        invalidate()
        return DocumentBatchTicket().also { pending = Pending(it, source) }
    }

    @Synchronized fun accept(ticket: DocumentBatchTicket, result: ExactDocumentBatchResult?): DocumentBatchHandle? {
        if (!current()) return null
        val request = pending ?: return null
        if (request.ticket !== ticket) return null
        pending = null
        if (result == null || result.source != request.source) return null
        return DocumentBatchHandle().also { handle ->
            batch = Batch(handle, result.snapshot().map { Item(DocumentBatchItemHandle(), it) })
        }
    }

    @Synchronized fun cancel() { invalidate() }
    @Synchronized fun close() { closed = true; invalidate() }

    @Synchronized private fun capture(handle: DocumentBatchHandle): Batch? =
        if (!current()) null else batch?.takeIf { it.handle === handle }

    @Synchronized private fun live(selected: Batch): Boolean = current() && batch === selected

    @Synchronized private fun discard(selected: Batch) {
        if (batch === selected) batch = null
    }

    @Synchronized private fun consume(handle: DocumentBatchHandle): Batch? {
        val selected = capture(handle) ?: return null
        if (selected.readStarted) return null
        selected.readStarted = true
        return selected
    }

    @Synchronized private fun complete(selected: Batch): Boolean {
        if (!live(selected)) return false
        selected.metadataComplete = true
        return true
    }

    private fun checkGrant(selected: Batch, item: Item): Boolean {
        if (!live(selected)) return false
        return try {
            (resolver.hasExactReadGrant(item.uri) && live(selected)).also { if (!it) discard(selected) }
        } catch (e: CancellationException) {
            discard(selected); throw e
        } catch (_: RuntimeException) {
            discard(selected); false
        }
    }

    private fun checkAll(selected: Batch): Boolean =
        selected.items.all { checkGrant(selected, it) } && live(selected)

    /** An explicit click may revalidate an issued opaque item, but never open it.
     * Revoking any item invalidates the whole batch lease. */
    fun revalidate(handle: DocumentBatchHandle, itemHandle: DocumentBatchItemHandle): Boolean {
        val selected = capture(handle) ?: return false
        if (!synchronized(this) { live(selected) && selected.metadataComplete &&
                selected.items.any { it.handle === itemHandle } }) return false
        return checkAll(selected)
    }

    // Core port checks each grant independently and checks the entire set before
    // publication. A failed item check still discards the complete private lease.
    internal fun revalidateItem(handle: DocumentBatchHandle, itemHandle: DocumentBatchItemHandle): Boolean {
        val selected = capture(handle) ?: return false
        val item = synchronized(this) {
            if (!live(selected) || !selected.metadataComplete) null
            else selected.items.firstOrNull { it.handle === itemHandle }
        } ?: return false
        return checkGrant(selected, item)
    }

    fun readMetadata(handle: DocumentBatchHandle, explicitUserAction: Boolean): List<SelectedDocumentRecord>? {
        if (!explicitUserAction) return null
        val selected = consume(handle) ?: return null
        // Preflight every item: a mixed ungranted set never produces metadata queries.
        if (!checkAll(selected)) return null
        val records = ArrayList<SelectedDocumentRecord>(selected.items.size)
        for (item in selected.items) {
            if (!checkGrant(selected, item)) return null
            val value = try {
                resolver.queryMetadata(item.uri)
            } catch (e: CancellationException) {
                discard(selected); throw e
            } catch (_: RuntimeException) {
                discard(selected); null
            }
            if (value == null || !ExactDocumentSelection.validMetadata(value) ||
                !checkGrant(selected, item)) {
                discard(selected); return null
            }
            records += SelectedDocumentRecord(item.handle, value)
        }
        // A previously checked item may have been revoked during a later query.
        if (!checkAll(selected) || !complete(selected)) return null
        return records.toList()
    }
}
