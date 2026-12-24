package xyz.fenever.assistant.nativeapp.retrieval

import java.net.URI
import java.text.Normalizer
import java.util.Locale
import java.util.concurrent.CancellationException

/** Exact selected content locator, not proof of local origin or provider type.
 * Standard document ID behavior is unchanged. For a non-document locator only
 * a bounded, literal ASCII filename terminal is admitted; that name must then
 * exactly match provider-declared metadata and have a non-directory MIME. No
 * canonicalization, fallback, enumeration, path opening or tree scope. */
internal object SingleFileUri {
    private val authority = Regex("[A-Za-z0-9_-]+(?:\\.[A-Za-z0-9_-]+)*")
    private val id = Regex("[A-Za-z0-9._~:%-]+")
    private val literalSegment = Regex("[A-Za-z0-9_-][A-Za-z0-9._~-]{0,127}")
    private val filename = Regex("[A-Za-z0-9_-][A-Za-z0-9._~-]{0,115}\\.[A-Za-z0-9]{1,10}")
    private val reserved = setOf("document", "tree", "children", "root", "roots",
        "search", "recent", "collection", "collections", "list", "items", "directory", "directories")

    /** Pure validated shape; never expose the terminal or locator through toString. */
    private sealed interface Shape {
        data object DocumentId : Shape
        class LiteralFile(val terminal: String) : Shape {
            override fun toString() = "LiteralFile(redacted)"
        }
    }

    fun valid(raw: String): Boolean = shape(raw) != null

    /** Exact metadata binding. The literal branch cannot treat a provider ID
     * or a parent path as a filename, and never reconstructs a locator. */
    fun matchesDeclaredName(raw: String, name: String): Boolean = when (val shape = shape(raw)) {
        null -> false
        Shape.DocumentId -> true
        is Shape.LiteralFile -> shape.terminal == name
    }

    /** A null MIME remains unknown for standard document IDs only. For the
     * literal alternative an explicit valid, non-directory MIME is required;
     * it is still provider-declared and never proof of file contents. */
    fun matchesDeclaredMime(raw: String, mime: String?): Boolean = when (shape(raw)) {
        null -> false
        Shape.DocumentId -> true
        is Shape.LiteralFile -> {
            val type = mime?.lowercase(Locale.ROOT)
            type != null && SingleFileMetadataValidator.validDeclaredMime(mime) &&
                !type.startsWith("vnd.android.cursor.dir/") &&
                type.substringAfter('/') !in setOf("directory", "folder", "collection",
                    "x-directory", "x-folder", "x-collection")
        }
    }

    private fun shape(raw: String): Shape? {
        if (raw.length !in 1..4096 || raw.any { it.code !in 0x21..0x7e }) return null
        val parsed = try { URI(raw) } catch (_: Exception) { return null }
        val host = parsed.rawAuthority ?: return null
        if (parsed.scheme != "content" || parsed.isOpaque || parsed.rawQuery != null ||
            parsed.rawFragment != null || host.length !in 1..255 || !authority.matches(host) ||
            host.lowercase(Locale.ROOT).startsWith("xyz.fenever.assistant")) return null
        val path = parsed.rawPath?.split('/') ?: return null
        if (path.size == 3 && path[0] == "" && path[1] == "document") {
            if (!id.matches(path[2])) return null
            if (!validDocumentId(parsed)) return null
            return Shape.DocumentId
        }
        // Literal branch only: no percent escapes (including encoded spaces,
        // Unicode or separators), no generic numeric IDs, no hidden/ambiguous
        // segments. Check decoded equality without using it to rewrite the URI.
        if (path.size !in 2..9 || path[0] != "" || parsed.rawPath != parsed.path) return null
        val parts = path.drop(1)
        if (parts.any { !literalSegment.matches(it) || it.endsWith('.') ||
                it.contains("..") || it.lowercase(Locale.ROOT) in reserved }) return null
        val terminal = parts.last()
        if (!filename.matches(terminal)) return null
        val stem = terminal.substringBeforeLast('.')
        if (stem.lowercase(Locale.ROOT) in reserved) return null
        return Shape.LiteralFile(terminal)
    }

    /** Preserve the previous document-ID lexical policy without modification. */
    private fun validDocumentId(parsed: URI): Boolean {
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
        if (documentId.split('/').any { it.isBlank() } ||
            documentId.split('/', ':').any { it == "." || it == ".." || it.equals("tree", ignoreCase = true) })
            return false
        return true
    }
}

/** Only the mounted, explicitly launched single-file chooser may deliver this
 * receipt. A persistable offer is unused, never taken or persisted. */
internal class SingleFileReceipt private constructor(internal val uri: String) {
    override fun toString() = "SingleFileReceipt(redacted)"
    companion object {
        fun parse(dataUri: String?, clipUris: List<String>?, read: Boolean,
                  write: Boolean, persist: Boolean, prefix: Boolean): SingleFileReceipt? {
            val raw = dataUri ?: return null
            if (!read || write || prefix || (clipUris != null && clipUris != listOf(raw)) ||
                !SingleFileUri.valid(raw)) return null
            // The OS may offer persistence; this component never exercises it.
            @Suppress("UNUSED_VARIABLE") val unusedOffer = persist
            return SingleFileReceipt(raw)
        }
    }
}

internal class SingleFileTicket internal constructor() {
    override fun toString() = "SingleFileTicket(redacted)"
}

internal data class SingleFileOpenableMetadata(val name: String, val sizeBytes: Long?) {
    override fun toString() = "SingleFileOpenableMetadata(redacted)"
}

/** Provider-declared values only. Unknown MIME/size remains null. No date API. */
internal data class SingleFileMetadata(val name: String, val declaredMime: String?, val sizeBytes: Long?) {
    override fun toString() = "SingleFileMetadata(redacted)"
}

internal data class SingleFileQuery(val filenameFragment: String? = null, val stemSuffix: String? = null) {
    override fun toString() = "SingleFileQuery(redacted)"
}

internal sealed interface SingleFileSearchResult {
    data class Match(val metadata: SingleFileMetadata) : SingleFileSearchResult {
        override fun toString() = "Match(redacted)"
    }
    data object NoMatch : SingleFileSearchResult
    data object InvalidQuery : SingleFileSearchResult
    data object NoAuthorizedScope : SingleFileSearchResult
}

/** This port has no operation for file contents, bytes, opening, listing,
 * saving, or persistent grants. */
internal interface SingleFileMetadataResolver {
    fun hasExactReadGrant(uri: String): Boolean
    fun queryOpenableMetadata(uri: String): SingleFileOpenableMetadata?
    fun declaredMimeType(uri: String): String?
}

internal object SingleFileMetadataValidator {
    private val mime = Regex("[A-Za-z0-9!#\$&^_.+-]{1,127}/[A-Za-z0-9!#\$&^_.+-]{1,127}")

    private fun safeLabel(value: String, limit: Int): Boolean {
        if (value.length !in 1..limit || value.isBlank()) return false
        val normalized = Normalizer.normalize(value, Normalizer.Form.NFKC)
        if (normalized.length !in 1..limit || normalized.isBlank()) return false
        for (text in listOf(value, normalized)) {
            if (text.trim() in listOf(".", "..")) return false
            var i = 0
            while (i < text.length) {
                val cp = text.codePointAt(i)
                val kind = Character.getType(cp)
                if (cp == '/'.code || cp == '\\'.code || cp == ':'.code ||
                    Character.isISOControl(cp) || kind == Character.FORMAT.toInt() ||
                    kind == Character.SURROGATE.toInt() || kind == Character.LINE_SEPARATOR.toInt() ||
                    kind == Character.PARAGRAPH_SEPARATOR.toInt()) return false
                i += Character.charCount(cp)
            }
        }
        return true
    }
    fun validName(value: String): Boolean = safeLabel(value, 256)
    fun validDeclaredMime(value: String?): Boolean = value == null ||
        (mime.matches(value) && !value.equals("vnd.android.document/directory", ignoreCase = true))

    fun validMetadata(value: SingleFileMetadata): Boolean =
        validName(value.name) && validDeclaredMime(value.declaredMime) &&
            (value.sizeBytes == null || value.sizeBytes >= 0)

    private fun matchKey(value: String): String =
        Normalizer.normalize(value, Normalizer.Form.NFKC).trim().lowercase(Locale.ROOT)

    fun validQuery(query: SingleFileQuery): Boolean {
        val parts = listOfNotNull(query.filenameFragment, query.stemSuffix)
        return parts.isNotEmpty() && parts.all { safeLabel(it, 128) }
    }

    /** Literal substring/suffix only. Case and compatible Unicode characters
     * are normalized solely for matching, never for URI or display identity. */
    fun matches(name: String, query: SingleFileQuery): Boolean {
        if (!validName(name) || !validQuery(query)) return false
        val filename = matchKey(name)
        val dot = filename.lastIndexOf('.')
        val stem = if (dot > 0) filename.substring(0, dot) else filename
        return (query.filenameFragment == null || filename.contains(matchKey(query.filenameFragment))) &&
            (query.stemSuffix == null || stem.endsWith(matchKey(query.stemSuffix)))
    }
}

/** One active mount, one chooser receipt, one metadata read after independent
 * explicit approval. A thread-safe currentScope binds owner/server/session and
 * navigation/mount epoch; workerAllowed includes monotonic deadline & foreground.
 * No external call runs under our monitor. No observed scope loss is reversible. */
internal class SingleFileMetadataHandoff(
    private val resolver: SingleFileMetadataResolver,
    private val currentScope: () -> Boolean,
    private val workerAllowed: () -> Boolean,
) {
    private enum class Phase { IDLE, WAITING, ACCEPTED, READING, READY, SEARCHING, CLOSED }
    private class Selection(val ticket: SingleFileTicket, val uri: String) {
        var metadata: SingleFileMetadata? = null
    }
    private var phase = Phase.IDLE
    private var pending: SingleFileTicket? = null
    private var selection: Selection? = null

    private fun scope(): Boolean = try { currentScope() } catch (_: RuntimeException) { false }
    private fun worker(): Boolean = try { workerAllowed() } catch (_: RuntimeException) { false }
    @Synchronized fun close() { phase = Phase.CLOSED; pending = null; selection = null }
    @Synchronized private fun current(): Boolean {
        if (phase == Phase.CLOSED) return false
        if (!scope()) { close(); return false }
        return true
    }

    @Synchronized fun begin(explicit: Boolean): SingleFileTicket? {
        if (!current() || !explicit || phase != Phase.IDLE) return null
        return SingleFileTicket().also { pending = it; phase = Phase.WAITING }
    }

    @Synchronized fun accept(ticket: SingleFileTicket, result: SingleFileReceipt?): Boolean {
        if (!current() || pending !== ticket) return false
        if (phase != Phase.WAITING || result == null || !SingleFileUri.valid(result.uri)) {
            close(); return false
        }
        selection = Selection(ticket, result.uri)
        phase = Phase.ACCEPTED
        return true
    }

    @Synchronized private fun consume(ticket: SingleFileTicket, explicit: Boolean,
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

    fun complete(ticket: SingleFileTicket, explicit: Boolean): Boolean {
        val item = consume(ticket, explicit, Phase.ACCEPTED, Phase.READING) ?: return false
        try {
            if (!grant(item, Phase.READING)) return fail()
            val fields = resolver.queryOpenableMetadata(item.uri)
            if (!grant(item, Phase.READING) || fields == null ||
                !SingleFileMetadataValidator.validName(fields.name) ||
                !SingleFileUri.matchesDeclaredName(item.uri, fields.name) ||
                (fields.sizeBytes != null && fields.sizeBytes < 0)) return fail()
            if (!grant(item, Phase.READING)) return fail()
            val mime = resolver.declaredMimeType(item.uri)
            if (!grant(item, Phase.READING)) return fail()
            val metadata = SingleFileMetadata(fields.name, mime, fields.sizeBytes)
            if (!SingleFileMetadataValidator.validMetadata(metadata) ||
                !SingleFileUri.matchesDeclaredMime(item.uri, mime)) return fail()
            return synchronized(this) {
                if (!live(item, Phase.READING)) fail()
                else { item.metadata = metadata; phase = Phase.READY; true }
            }
        } catch (e: CancellationException) { close(); throw e }
        catch (_: RuntimeException) { return fail() }
    }

    private fun fail(): Boolean { close(); return false }
    private fun noScope(): SingleFileSearchResult { close(); return SingleFileSearchResult.NoAuthorizedScope }

    /** Repeatable explicit local search of ONE in-memory metadata record. Invalid
     * input and no match reveal no metadata. Always revalidate exact grant before
     * and after matching; no metadata query or provider traversal here. The host
     * checks its current query generation before publishing. */
    fun search(ticket: SingleFileTicket, query: SingleFileQuery, explicit: Boolean): SingleFileSearchResult {
        val item = consume(ticket, explicit, Phase.READY, Phase.SEARCHING)
            ?: return SingleFileSearchResult.NoAuthorizedScope
        try {
            if (!grant(item, Phase.SEARCHING)) return noScope()
            val metadata = synchronized(this) {
                if (live(item, Phase.SEARCHING)) item.metadata else null
            } ?: return noScope()
            val result = when {
                !SingleFileMetadataValidator.validQuery(query) -> SingleFileSearchResult.InvalidQuery
                !SingleFileMetadataValidator.matches(metadata.name, query) -> SingleFileSearchResult.NoMatch
                else -> SingleFileSearchResult.Match(metadata)
            }
            if (!grant(item, Phase.SEARCHING)) return noScope()
            return synchronized(this) {
                if (!live(item, Phase.SEARCHING)) noScope()
                else { phase = Phase.READY; result }
            }
        } catch (e: CancellationException) { close(); throw e }
        catch (_: RuntimeException) { return noScope() }
    }
}
