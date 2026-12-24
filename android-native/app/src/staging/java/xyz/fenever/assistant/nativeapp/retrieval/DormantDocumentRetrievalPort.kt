package xyz.fenever.assistant.nativeapp.retrieval

import java.util.UUID
import java.util.Locale

/**
 * Dormant staging-only bridge. No UI/Activity entry, real provider or coordinator caller.
 * Core sees request-bound opaque IDs and bounded metadata only, never the exact URI.
 * Future caller must construct and use this port on bounded worker IO, retire it on
 * lifecycle changes, and obtain separate consent before enabling real provider access.
 * No actual open exists, even with a valid grant.
 */
internal class DormantDocumentRetrievalPort(
    resolver: ExactDocumentMetadataResolver,
    private val currentAuthority: () -> Boolean,
) : RetrievalAccessPort {
    private class Operation(val request: RetrievalSelectionRequest, val ticket: DocumentBatchTicket) {
        var handle: DocumentBatchHandle? = null
        var loading = false
    }
    private data class GrantRecord(val grant: RetrievalDocumentGrant,
                                   val batchHandle: DocumentBatchHandle,
                                   val itemHandle: DocumentBatchItemHandle,
                                   val metadata: RetrievalPortMetadata)
    private val selection = ExactDocumentBatchSelection(resolver, currentAuthority)
    private var operation: Operation? = null
    private var grants = emptyMap<RetrievalDocumentGrant, GrantRecord>()
    private var closed = false
    private val usedRequests = mutableSetOf<RetrievalSelectionRequest>()

    private fun current(): Boolean {
        if (closed) return false
        val valid = try { currentAuthority() } catch (_: RuntimeException) { false }
        if (!valid) close()
        return valid
    }

    @Synchronized fun begin(request: RetrievalSelectionRequest, explicitUserAction: Boolean): DocumentBatchTicket? {
        if (!current() || !explicitUserAction || request in usedRequests) return null
        if (usedRequests.size >= MAX_EXACT_DOCUMENT_BATCH) { close(); return null }
        usedRequests += request
        cancel()
        val source = when (request.kind) {
            RetrievalSelectionKind.PICK -> DocumentSelectionSource.OPEN_DOCUMENT
            RetrievalSelectionKind.SHARE -> DocumentSelectionSource.EXPLICIT_SHARE
        }
        val ticket = selection.begin(source, true) ?: return null
        operation = Operation(request, ticket)
        return ticket
    }

    @Synchronized fun accept(request: RetrievalSelectionRequest, ticket: DocumentBatchTicket,
                             result: ExactDocumentBatchResult?): Boolean {
        if (!current()) return false
        val op = operation ?: return false
        if (op.request !== request || op.ticket !== ticket) return false
        val handle = selection.accept(ticket, result) ?: return false
        op.handle = handle
        return true
    }

    @Synchronized fun cancel() { operation = null; grants = emptyMap(); selection.cancel() }
    @Synchronized fun close() { closed = true; operation = null; grants = emptyMap(); selection.close() }

    @Synchronized private fun captureLoad(request: RetrievalSelectionRequest): Operation? {
        if (!current()) return null
        val op = operation ?: return null
        if (op.request !== request || op.handle == null || op.loading) return null
        op.loading = true
        return op
    }

    /** Explicit metadata action after consent/selection; only full successful batch
     * can create grants. No URI enters a grant, log, source label or tag. */
    fun load(request: RetrievalSelectionRequest, explicitUserAction: Boolean): List<RetrievalDocumentGrant>? {
        if (!explicitUserAction) return null
        val op = captureLoad(request) ?: return null
        val handle = op.handle ?: return null
        val records = selection.readMetadata(handle, true) ?: return null
        return synchronized(this) {
            if (!current() || operation !== op || records.isEmpty()) return@synchronized null
            val mapped = records.mapIndexed { index, record ->
                val key = SyntheticDocumentKey("selected", UUID.randomUUID().toString())
                val grant = RetrievalDocumentGrant(key, UUID.randomUUID().toString(), request)
                val m = record.metadata
                // Ordinal distinguishes same-name entries without exposing a URI/authority,
                // or implying that this label is an actual provider name.
                val metadata = RetrievalPortMetadata(grant, "本次已选文件 ${index + 1}", m.displayName,
                    declaredType(m.mimeType), m.modifiedAtMillis, m.sizeBytes, emptySet())
                GrantRecord(grant, handle, record.handle, metadata)
            }
            if (mapped.map { it.grant.key }.toSet().size != mapped.size ||
                mapped.map { it.grant.grantId }.toSet().size != mapped.size) {
                cancel(); return@synchronized null
            }
            grants = mapped.associateBy { it.grant }
            mapped.map { it.grant }
        }
    }

    @Synchronized private fun capture(grant: RetrievalDocumentGrant): GrantRecord? {
        if (!current()) return null
        val op = operation ?: return null
        if (op.request !== grant.request) return null
        return grants[grant]
    }

    @Synchronized private fun stillMapped(record: GrantRecord): Boolean =
        current() && grants[record.grant] === record

    @Synchronized private fun discardIfMapped(record: GrantRecord) {
        if (grants[record.grant] === record) cancel()
    }

    private fun revalidate(record: GrantRecord): Boolean {
        if (!stillMapped(record)) return false
        val allowed = selection.revalidateItem(record.batchHandle, record.itemHandle)
        if (!allowed) { discardIfMapped(record); return false }
        return stillMapped(record)
    }

    override fun grantState(grant: RetrievalDocumentGrant): RetrievalGrantState {
        val record = capture(grant) ?: return RetrievalGrantState.MISSING
        return if (revalidate(record)) RetrievalGrantState.ALLOWED else RetrievalGrantState.REVOKED
    }

    override fun metadata(grant: RetrievalDocumentGrant): RetrievalPortMetadata? {
        val record = capture(grant) ?: return null
        return record.metadata.takeIf { revalidate(record) }
    }

    override fun open(grant: RetrievalDocumentGrant): RetrievalOpenStatus = RetrievalOpenStatus.UNAVAILABLE

    companion object {
        /** Only explicit declared MIME; never infer a type from file extension. */
        private fun declaredType(raw: String?): MetadataType? = when (raw?.lowercase(Locale.ROOT)) {
            null -> null
            "application/pdf" -> MetadataType.PDF
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document" -> MetadataType.DOCX
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" -> MetadataType.XLSX
            else -> when {
                raw.startsWith("text/", ignoreCase = true) -> MetadataType.TEXT
                raw.startsWith("image/", ignoreCase = true) -> MetadataType.IMAGE
                else -> MetadataType.OTHER
            }
        }
    }
}
