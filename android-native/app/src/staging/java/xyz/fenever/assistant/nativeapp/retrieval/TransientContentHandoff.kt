package xyz.fenever.assistant.nativeapp.retrieval

import java.net.URI
import java.text.Normalizer
import java.util.Locale
import java.util.concurrent.CancellationException

/** Separate explicit launch and receipt modes; never a retry or fallback. */
internal enum class TransientContentMode { DIRECT, CHOOSER_COMPAT }

private const val CHOOSER_FIXTURE_NAME = "Fenver-B3-Test.txt"
private const val CHOOSER_FIXTURE_MIME = "text/plain"

internal fun transientFixtureNameMatches(mode: TransientContentMode, name: String): Boolean =
    if (mode == TransientContentMode.CHOOSER_COMPAT) name == CHOOSER_FIXTURE_NAME else isB3FixtureName(name)

/** GET_CONTENT only. Neither this syntax nor a provider-returned name proves
 * DocumentsProvider status, provenance, or SAF acceptance. The initial test
 * deliberately supports only a narrow document-shaped content locator in DIRECT. */
internal object TransientContentUri {
    private val authority = Regex("[A-Za-z0-9_-]+(?:\\.[A-Za-z0-9_-]+)*")
    private val id = Regex("[A-Za-z0-9._~:%-]+")
    fun valid(raw: String): Boolean = classify(raw) == null

    private val literalSegment = Regex("[A-Za-z0-9._~-]{1,128}")
    private val forbiddenLiteralSegments = setOf(".", "..", "document", "tree",
        "children", "root", "roots", "search", "recent")

    /** Only the separately chosen system chooser may additionally admit a
     * literal terminal fixture name. Never decode, canonicalize, enumerate or
     * treat this lexical match as provenance. All common URI checks must have
     * passed before the existing parser reports URI_PATH_SHAPE. */
    fun classifyForMode(raw: String, mode: TransientContentMode): TransientContentRefusal? {
        val strict = classify(raw)
        if (mode == TransientContentMode.DIRECT || strict != TransientContentRefusal.URI_PATH_SHAPE)
            return strict
        val path = try { URI(raw).rawPath?.split('/') } catch (_: Exception) { null }
            ?: return TransientContentRefusal.URI_COMPAT_PATH_LENGTH
        if (path.size !in 2..9 || path[0].isNotEmpty())
            return TransientContentRefusal.URI_COMPAT_PATH_LENGTH
        val segments = path.drop(1)
        if (segments.any { !literalSegment.matches(it) })
            return TransientContentRefusal.URI_COMPAT_LITERAL_SEGMENT
        if (segments.any { it.lowercase(Locale.ROOT) in forbiddenLiteralSegments })
            return TransientContentRefusal.URI_COMPAT_RESERVED_SEGMENT
        if (segments.last() != CHOOSER_FIXTURE_NAME)
            return TransientContentRefusal.URI_COMPAT_FIXTURE_TERMINAL
        return null
    }

    /** Same refusal boundary as valid(); only finite reasons, never selected data. */
    fun classify(raw: String): TransientContentRefusal? {
        if (raw.length !in 1..4096) return TransientContentRefusal.URI_LENGTH
        if (raw.any { it.code !in 0x21..0x7e }) return TransientContentRefusal.URI_RAW_CHARACTERS
        val parsed = try { URI(raw) } catch (_: Exception) { return TransientContentRefusal.URI_MALFORMED }
        val host = parsed.rawAuthority ?: return TransientContentRefusal.URI_AUTHORITY
        if (parsed.scheme != "content" || parsed.isOpaque) return TransientContentRefusal.URI_SCHEME
        if (parsed.rawQuery != null || parsed.rawFragment != null) return TransientContentRefusal.URI_QUERY_OR_FRAGMENT
        if (host.length !in 1..255 || !authority.matches(host) ||
            host.lowercase(Locale.ROOT).startsWith("xyz.fenever.assistant")) return TransientContentRefusal.URI_AUTHORITY
        val path = parsed.rawPath?.split('/') ?: return TransientContentRefusal.URI_PATH_SHAPE
        if (path.size != 3 || path[0] != "" || path[1] != "document") return TransientContentRefusal.URI_PATH_SHAPE
        if (!id.matches(path[2])) return TransientContentRefusal.URI_DOCUMENT_ID
        // URI decodes percent escapes; replacement signals malformed UTF-8.
        // Reject further escapes, ambiguous delimiters and traversal even inside
        // opaque IDs, retaining the original locator without normalization.
        val decoded = parsed.path ?: return TransientContentRefusal.URI_DECODED_INVALID
        val documentId = decoded.removePrefix("/document/")
        if (documentId == decoded || documentId.isBlank() ||
            Normalizer.normalize(documentId, Normalizer.Form.NFKC) != documentId) return TransientContentRefusal.URI_DECODED_INVALID
        var i = 0
        while (i < documentId.length) {
            val cp = documentId.codePointAt(i)
            if (cp == 0xfffd || Character.isISOControl(cp) ||
                cp in listOf('%'.code, '\\'.code, '?'.code, '#'.code) ||
                Character.getType(cp) in listOf(Character.FORMAT.toInt(),
                    Character.SURROGATE.toInt(), Character.LINE_SEPARATOR.toInt(),
                    Character.PARAGRAPH_SEPARATOR.toInt())) return TransientContentRefusal.URI_DECODED_INVALID
            i += Character.charCount(cp)
        }
        if (documentId.split('/').any { it.isBlank() } ||
            documentId.split('/', ':').any {
                it == "." || it == ".." || it.equals("tree", ignoreCase = true)
            }) return TransientContentRefusal.URI_TRAVERSAL
        return null
    }
}

/** Staging diagnostics: no payload, authority, locator or display name. */
internal enum class TransientContentRefusal {
    CANCELLED, MISSING_DATA, EXTRA_PAYLOAD, CLIP_SHAPE, MISSING_READ_FLAG,
    UNEXPECTED_WRITE, UNEXPECTED_PERSIST, UNEXPECTED_PREFIX,
    UNEXPECTED_WRITE_PERSIST, UNEXPECTED_WRITE_PREFIX, UNEXPECTED_PERSIST_PREFIX,
    UNEXPECTED_WRITE_PERSIST_PREFIX, URI_MISSING, URI_LENGTH, URI_RAW_CHARACTERS,
    URI_MALFORMED, URI_SCHEME, URI_AUTHORITY, URI_QUERY_OR_FRAGMENT,
    URI_PATH_SHAPE, URI_DOCUMENT_ID, URI_DECODED_INVALID, URI_TRAVERSAL,
    URI_COMPAT_PATH_LENGTH, URI_COMPAT_LITERAL_SEGMENT, URI_COMPAT_RESERVED_SEGMENT,
    URI_COMPAT_FIXTURE_TERMINAL, MALFORMED_CALLBACK, NOT_STAGING
}

internal sealed interface TransientContentParse {
    class Accepted(val receipt: TransientContentResult) : TransientContentParse {
        override fun toString() = "Accepted(redacted)"
    }
    data class Refused(
        val reason: TransientContentRefusal,
        val detail: FlagRefusalDetail? = null,
    ) : TransientContentParse {
        /** Composed exclusively from finite enum names and fixed literal codes.
         * URI_SHAPE_ACCEPTED describes syntax only; it is not a grant. */
        fun diagnosticCode(): String = detail?.let {
            reason.name + "__" + (it.uriRefusal?.name ?: "URI_SHAPE_ACCEPTED") + "__" + it.clip.name
        } ?: reason.name
    }
}

/** For an already-rejected returned grant envelope only. No raw URI or flag
 * integer is stored, and the shape checks do not query a provider. */
internal data class FlagRefusalDetail(
    val uriRefusal: TransientContentRefusal?,
    val clip: TransientClipShape,
)
internal enum class TransientClipShape { CLIP_ABSENT, CLIP_AGREES, CLIP_CONTRADICTS }

/** Distinct from SAF batches or share receipts; only parser may create it.
 * Only the mounted GET_CONTENT callback may supply this envelope. */
internal class TransientContentResult private constructor(internal val uri: String,
    internal val mode: TransientContentMode) {
    override fun toString() = "TransientContentResult(redacted)"
    companion object {
        fun parse(dataUri: String?, clipUris: List<String>?, read: Boolean,
                  write: Boolean, persist: Boolean, prefix: Boolean,
                  mode: TransientContentMode = TransientContentMode.DIRECT): TransientContentResult? =
            (parseDiagnostic(dataUri, clipUris, read, write, persist, prefix, mode) as? TransientContentParse.Accepted)?.receipt

        fun parseDiagnostic(dataUri: String?, clipUris: List<String>?, read: Boolean,
                            write: Boolean, persist: Boolean, prefix: Boolean,
                            mode: TransientContentMode = TransientContentMode.DIRECT): TransientContentParse {
            val raw = dataUri ?: return TransientContentParse.Refused(TransientContentRefusal.URI_MISSING)
            if (!read) return TransientContentParse.Refused(TransientContentRefusal.MISSING_READ_FLAG)
            // A returned persistable OFFER is not persistence. Only the chooser
            // permits a read-only offer; never accept write or prefix in either mode.
            if (write || prefix || (persist && mode == TransientContentMode.DIRECT)) {
                val reason = when {
                    write && persist && prefix -> TransientContentRefusal.UNEXPECTED_WRITE_PERSIST_PREFIX
                    write && persist -> TransientContentRefusal.UNEXPECTED_WRITE_PERSIST
                    write && prefix -> TransientContentRefusal.UNEXPECTED_WRITE_PREFIX
                    persist && prefix -> TransientContentRefusal.UNEXPECTED_PERSIST_PREFIX
                    write -> TransientContentRefusal.UNEXPECTED_WRITE
                    persist -> TransientContentRefusal.UNEXPECTED_PERSIST
                    else -> TransientContentRefusal.UNEXPECTED_PREFIX
                }
                val clip = when {
                    clipUris == null -> TransientClipShape.CLIP_ABSENT
                    clipUris == listOf(raw) -> TransientClipShape.CLIP_AGREES
                    else -> TransientClipShape.CLIP_CONTRADICTS
                }
                // Diagnostic only. Any forbidden combination still rejects, even
                // when URI shape and clip agree; never issue a receipt here.
                return TransientContentParse.Refused(reason, FlagRefusalDetail(
                    TransientContentUri.classifyForMode(raw, mode), clip))
            }
            if (clipUris != null && clipUris != listOf(raw))
                return TransientContentParse.Refused(TransientContentRefusal.CLIP_SHAPE)
            TransientContentUri.classifyForMode(raw, mode)?.let { return TransientContentParse.Refused(it) }
            return TransientContentParse.Accepted(TransientContentResult(raw, mode))
        }
    }
}

internal class TransientContentTicket internal constructor(internal val mode: TransientContentMode = TransientContentMode.DIRECT) {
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
    private val mode: TransientContentMode = TransientContentMode.DIRECT,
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
        return TransientContentTicket(mode).also { pending = it; phase = Phase.WAITING }
    }

    @Synchronized fun accept(ticket: TransientContentTicket, result: TransientContentResult?): Boolean {
        if (!current() || pending !== ticket) return false
        if (phase != Phase.WAITING || result == null || ticket.mode != mode || result.mode != mode ||
            TransientContentUri.classifyForMode(result.uri, mode) != null) {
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
            if (!grant(item, Phase.READING) || fields == null || !transientFixtureNameMatches(mode, fields.displayName) ||
                (fields.sizeBytes != null && fields.sizeBytes < 0)) return fail()
            if (!grant(item, Phase.READING)) return fail()
            val mime = resolver.declaredMimeType(item.uri)
            if (!grant(item, Phase.READING) ||
                (mode == TransientContentMode.CHOOSER_COMPAT && mime != CHOOSER_FIXTURE_MIME)) return fail()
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
                else item.metadata?.takeIf { transientFixtureNameMatches(mode, it.displayName) }?.also {
                    item.metadata = null
                    phase = Phase.DISPLAYED
                }
            }
        } catch (e: CancellationException) { close(); throw e }
        catch (_: RuntimeException) { close(); return null }
    }
}
