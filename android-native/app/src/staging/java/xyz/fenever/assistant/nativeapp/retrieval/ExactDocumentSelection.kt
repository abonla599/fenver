package xyz.fenever.assistant.nativeapp.retrieval

import java.net.URI
import java.text.Normalizer
import java.util.Locale
import java.util.concurrent.CancellationException

/** Dormant B2 adapter; intentionally separate from the synthetic matcher and core port.
 * No URI or grant can enter the core. One selected exact document per foreground scope. */
internal class DocumentPickerTicket internal constructor() {
    override fun toString() = "DocumentPickerTicket(redacted)"
}
internal class SelectedDocumentHandle internal constructor() {
    override fun toString() = "SelectedDocumentHandle(redacted)"
}
internal class ExactPickerResult(
    val uri: String, val readGrant: Boolean, val prefixGrant: Boolean, val oneDocument: Boolean,
) {
    override fun toString() = "ExactPickerResult(redacted)"
}
internal data class SelectedDocumentMetadata(
    val displayName: String, val mimeType: String?, val sizeBytes: Long?, val modifiedAtMillis: Long?,
) {
    override fun toString() = "SelectedDocumentMetadata(redacted)"
}

/** Platform boundary: no file descriptor, streams, opening, listing, upload or persistence. */
internal interface ExactDocumentMetadataResolver {
    fun hasExactReadGrant(uri: String): Boolean
    fun queryMetadata(uri: String): SelectedDocumentMetadata?
}

/** currentAuthority is a snapshot-bound foreground owner/server/route/session/generation check.
 * Caller must invalidate on cancel/back/background/identity change. No IO under monitor.
 * No work is automatically started by picker completion; explicitly request metadata off UI. */
internal class ExactDocumentSelection(
    private val resolver: ExactDocumentMetadataResolver,
    private val currentAuthority: () -> Boolean,
) {
    private class Selected(val handle: SelectedDocumentHandle, val uri: String) {
        var metadataStarted = false
    }
    private var pending: DocumentPickerTicket? = null
    private var selected: Selected? = null
    private var closed = false

    // An observed scope loss permanently retires this instance; a new mount must
    // create a new controller even if the same account/server becomes current again.
    private fun current(): Boolean {
        if (closed) return false
        val authorized = try { currentAuthority() } catch (_: RuntimeException) { false }
        if (!authorized) { closed = true; invalidate() }
        return authorized
    }
    private fun invalidate() { pending = null; selected = null }

    @Synchronized fun begin(explicitUserAction: Boolean): DocumentPickerTicket? {
        if (!current()) { invalidate(); return null }
        if (!explicitUserAction) return null
        invalidate()
        return DocumentPickerTicket().also { pending = it }
    }

    /** Activity RESULT_OK plus the actual Intent data/flags, not an arbitrary URI field. */
    @Synchronized fun accept(ticket: DocumentPickerTicket, result: ExactPickerResult?): SelectedDocumentHandle? {
        if (!current()) { invalidate(); return null }
        if (pending !== ticket) return null
        pending = null
        if (result == null || !result.readGrant || result.prefixGrant || !result.oneDocument ||
            !validExactDocumentUri(result.uri)) return null
        val handle = SelectedDocumentHandle()
        selected = Selected(handle, result.uri)
        return handle
    }

    @Synchronized fun cancel() { invalidate() }
    @Synchronized fun close() { closed = true; invalidate() }

    @Synchronized private fun live(item: Selected): Boolean {
        if (!current()) { invalidate(); return false }
        return selected === item
    }

    @Synchronized private fun capture(handle: SelectedDocumentHandle): Selected? {
        if (!current()) { invalidate(); return null }
        return selected?.takeIf { it.handle === handle }
    }

    @Synchronized private fun consumeRead(handle: SelectedDocumentHandle): Selected? {
        val item = capture(handle) ?: return null
        if (item.metadataStarted) return null
        item.metadataStarted = true
        return item
    }

    @Synchronized private fun discard(item: Selected) {
        if (selected === item) selected = null
    }

    private fun grant(item: Selected): Boolean {
        if (!live(item)) return false
        return try {
            val granted = resolver.hasExactReadGrant(item.uri)
            (granted && live(item)).also { if (!it) discard(item) }
        } catch (e: CancellationException) {
            discard(item); throw e
        } catch (_: RuntimeException) {
            discard(item); false
        }
    }

    /** Revalidation only, never opens. Once revoked, old handles cannot be restored. */
    fun revalidate(handle: SelectedDocumentHandle): Boolean = capture(handle)?.let(::grant) ?: false

    /** One metadata query, only after exact grant + live scope, with post-I/O revalidation.
     * Provider may revoke during query; nothing is published if any check fails. */
    fun readMetadata(handle: SelectedDocumentHandle, explicitUserAction: Boolean): SelectedDocumentMetadata? {
        if (!explicitUserAction) return null
        val item = consumeRead(handle) ?: return null
        if (!grant(item) || !live(item)) return null
        val result = try {
            resolver.queryMetadata(item.uri)
        } catch (e: CancellationException) {
            discard(item); throw e
        } catch (_: RuntimeException) {
            discard(item); null
        }
        if (result == null || !validMetadata(result) || !grant(item) || !live(item)) {
            discard(item); return null
        }
        return result
    }

    companion object {
        /** No canonicalization, prefix/child navigation, query/fragment or tree scope. */
        internal fun validExactDocumentUri(raw: String): Boolean {
            if (raw.length !in 1..4096 || raw.any { it.isISOControl() }) return false
            val uri = try { URI(raw) } catch (_: Exception) { return false }
            if (uri.scheme != "content" || uri.rawAuthority.isNullOrBlank() ||
                !Regex("[A-Za-z0-9_.-]{1,255}").matches(uri.rawAuthority) ||
                uri.rawQuery != null || uri.rawFragment != null || uri.isOpaque) return false
            // SAF document IDs are opaque; encoded slash inside the ID is not a child path.
            val segments = uri.rawPath?.split('/') ?: return false
            return segments.size == 3 && segments[0].isEmpty() && segments[1] == "document" &&
                segments[2].isNotBlank() && uri.path?.none { it.isISOControl() } == true &&
                segments[2] !in listOf(".", "..")
        }

        private val mime = Regex("[A-Za-z0-9!#$&^_.+-]{1,127}/[A-Za-z0-9!#$&^_.+-]{1,127}")
        private fun validDisplayName(name: String): Boolean {
            if (name.length !in 1..256 || name.isBlank()) return false
            val normalized = Normalizer.normalize(name, Normalizer.Form.NFKC)
            if (normalized.isBlank() || normalized in listOf(".", "..")) return false
            // Reject raw AND normalized path-like or display-spoofing code points.
            for (value in listOf(name, normalized)) {
                var i = 0
                while (i < value.length) {
                    val cp = value.codePointAt(i)
                    val kind = Character.getType(cp)
                    if (cp == '/'.code || cp == '\\'.code || cp == ':'.code ||
                        Character.isISOControl(cp) || kind == Character.FORMAT.toInt() ||
                        kind == Character.SURROGATE.toInt() ||
                        kind == Character.LINE_SEPARATOR.toInt() ||
                        kind == Character.PARAGRAPH_SEPARATOR.toInt()) return false
                    i += Character.charCount(cp)
                }
            }
            return true
        }

        internal fun validMetadata(m: SelectedDocumentMetadata): Boolean =
            validDisplayName(m.displayName) &&
                (m.mimeType == null || (mime.matches(m.mimeType) &&
                    m.mimeType.lowercase(Locale.ROOT) != "vnd.android.document/directory")) &&
                (m.sizeBytes == null || m.sizeBytes >= 0) &&
                (m.modifiedAtMillis == null || m.modifiedAtMillis >= 0)
    }
}
