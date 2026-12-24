package xyz.fenever.assistant.nativeapp.retrieval

import java.net.URI
import java.text.Normalizer
import java.util.Locale
import java.util.concurrent.CancellationException

/** GET_CONTENT only. Neither this syntax nor a provider-returned name proves
 * DocumentsProvider status, provenance, or SAF acceptance. The initial test
 * deliberately supports only a narrow document-shaped content locator. */
internal object TransientContentUri {
    private val authority = Regex("[A-Za-z0-9_-]+(?:\\.[A-Za-z0-9_-]+)*")
    private val id = Regex("[A-Za-z0-9._~:%-]+")
    fun valid(raw: String): Boolean {
        if (raw.length !in 1..4096 || raw.any { it.code !in 0x21..0x7e }) return false
        val parsed = try { URI(raw) } catch (_: Exception) { return false }
        val host = parsed.rawAuthority ?: return false
        if (parsed.scheme != "content" || parsed.isOpaque || parsed.rawQuery != null ||
            parsed.rawFragment != null || host.length !in 1..255 || !authority.matches(host) ||
            host.lowercase(Locale.ROOT).startsWith("xyz.fenever.assistant")) return false
        val path = parsed.rawPath?.split('/') ?: return false
        if (path.size != 3 || path[0] != "" || path[1] != "document" ||
            !id.matches(path[2])) return false
        // URI decodes percent escapes; replacement signals malformed UTF-8.
        // Reject further escapes, ambiguous delimiters and traversal even inside
        // opaque IDs, retaining the original locator without normalization.
        val decoded = parsed.path ?: return false
        val documentId = decoded.removePrefix("/document/")
        if (documentId == decoded || documentId.isBlank() ||
            Normalizer.normalize(documentId, Normalizer.Form.NFKC) != documentId) return false
        var i = 0
        while (i < documentId.length) {
            val cp = documentId.codePointAt(i)
            if (cp == 0xfffd || Character.isISOControl(cp) ||
                cp in listOf('%'.code, '\\'.code, '?'.code, '#'.code) ||
                Character.getType(cp) in listOf(Character.FORMAT.toInt(),
                    Character.SURROGATE.toInt(), Character.LINE_SEPARATOR.toInt(),
                    Character.PARAGRAPH_SEPARATOR.toInt())) return false
            i += Character.charCount(cp)
        }
        if (documentId.split('/').any { it.isBlank() }) return false
        return documentId.split('/', ':').none {
            it == "." || it == ".." || it.equals("tree", ignoreCase = true)
        }
    }
}

/** Distinct from SAF batches or share receipts; only parser may create it.
 * Only the mounted GET_CONTENT callback may supply this envelope. */
internal class TransientContentResult private constructor(internal val uri: String) {
    override fun toString() = "TransientContentResult(redacted)"
    companion object {
        fun parse(dataUri: String?, clipUris: List<String>?, read: Boolean,
                  write: Boolean, persist: Boolean, prefix: Boolean): TransientContentResult? {
            val raw = dataUri ?: return null
            if (!read || write || persist || prefix || (clipUris != null && clipUris != listOf(raw)) ||
                !TransientContentUri.valid(raw)) return null
            return TransientContentResult(raw)
        }
    }
}

internal class TransientContentTicket internal constructor() {
    override fun toString() = "TransientContentTicket(redacted)"
}

internal data class TransientOpenableMetadata(val displayName: String, val sizeBytes: Long?) {
    override fun toString() = "TransientOpenableMetadata(redacted)"
}

/** Restricted platform port: no API to access file bytes or persist URI grants. */
internal interface TransientContentMetadataResolver {
    fun hasExactReadGrant(uri: String): Boolean
    fun queryOpenableMetadata(uri: String): TransientOpenableMetadata?
    fun declaredMimeType(uri: String): String?
}

/** One mount, one GET_CONTENT receipt, and explicit second approval. The caller
 * independently enforces staging identity, foreground roundtrip and bounded
 * non-main worker; only this class owns the URI and metadata. No locks across IPC.
 * Closing invalidates the application lease, not the OS transient grant. */
internal class TransientContentHandoff(
    private val resolver: TransientContentMetadataResolver,
    private val currentScope: () -> Boolean,
    private val workerAllowed: () -> Boolean = { false },
) {
    private enum class Phase { IDLE, WAITING, ACCEPTED, READING, READY, SEARCHING, DISPLAYED, CLOSED }
    private class Selection(val ticket: TransientContentTicket, val uri: String) {
        var metadata: SelectedDocumentMetadata? = null
    }
    private var phase = Phase.IDLE
    private var pending: TransientContentTicket? = null
    private var selection: Selection? = null

    private fun scope(): Boolean = try { currentScope() } catch (_: RuntimeException) { false }
    private fun worker(): Boolean = try { workerAllowed() } catch (_: RuntimeException) { false }
    @Synchronized fun close() { phase = Phase.CLOSED; pending = null; selection = null }
    @Synchronized private fun current(): Boolean {
        if (phase == Phase.CLOSED) return false
        if (!scope()) { close(); return false }
        return true
    }

    @Synchronized fun begin(explicit: Boolean): TransientContentTicket? {
        if (!current() || !explicit || phase != Phase.IDLE) return null
        return TransientContentTicket().also { pending = it; phase = Phase.WAITING }
    }

    @Synchronized fun accept(ticket: TransientContentTicket, result: TransientContentResult?): Boolean {
        if (!current() || pending !== ticket) return false
        if (phase != Phase.WAITING || result == null || !TransientContentUri.valid(result.uri)) {
            close(); return false
        }
        selection = Selection(ticket, result.uri)
        phase = Phase.ACCEPTED
        return true
    }

    @Synchronized private fun consume(ticket: TransientContentTicket, explicit: Boolean,
                                       expected: Phase, next: Phase): Selection? {
        if (!current() || pending !== ticket) return null
        val item = selection
        if (!explicit || phase != expected || item == null || !worker()) {
            close(); return null
        }
        phase = next
        return item
    }

    @Synchronized private fun live(item: Selection, expected: Phase): Boolean =
        current() && worker() && selection === item && phase == expected

    private fun grant(item: Selection, expected: Phase): Boolean =
        live(item, expected) && resolver.hasExactReadGrant(item.uri) && live(item, expected)

    /** Read only after second explicit approval; check exact grant before/after
     * each provider operation and never expose a nonmatching raw name. */
    fun complete(ticket: TransientContentTicket, explicit: Boolean): Boolean {
        val item = consume(ticket, explicit, Phase.ACCEPTED, Phase.READING) ?: return false
        try {
            if (!grant(item, Phase.READING)) return fail()
            val fields = resolver.queryOpenableMetadata(item.uri)
            if (!grant(item, Phase.READING) || fields == null || !isB3FixtureName(fields.displayName) ||
                (fields.sizeBytes != null && fields.sizeBytes < 0)) return fail()
            if (!grant(item, Phase.READING)) return fail()
            val mime = resolver.declaredMimeType(item.uri)
            if (!grant(item, Phase.READING)) return fail()
            val metadata = SelectedDocumentMetadata(fields.displayName, mime, fields.sizeBytes, null)
            if (!ExactDocumentSelection.validMetadata(metadata)) return fail()
            return synchronized(this) {
                if (!live(item, Phase.READING)) fail()
                else { item.metadata = metadata; phase = Phase.READY; true }
            }
        } catch (e: CancellationException) { close(); throw e }
        catch (_: RuntimeException) { return fail() }
    }

    private fun fail(): Boolean { close(); return false }

    /** One explicitly requested fixed-name local lookup; no generic URI/name
     * lookup, no second metadata query and no file contents. */
    fun searchFixture(ticket: TransientContentTicket, explicit: Boolean): SelectedDocumentMetadata? {
        val item = consume(ticket, explicit, Phase.READY, Phase.SEARCHING) ?: return null
        try {
            if (!grant(item, Phase.SEARCHING)) { close(); return null }
            return synchronized(this) {
                if (!live(item, Phase.SEARCHING)) { close(); null }
                else item.metadata?.takeIf { isB3FixtureName(it.displayName) }?.also {
                    item.metadata = null
                    phase = Phase.DISPLAYED
                }
            }
        } catch (e: CancellationException) { close(); throw e }
        catch (_: RuntimeException) { close(); return null }
    }
}
