package xyz.fenever.assistant.nativeapp.retrieval

import java.util.concurrent.CancellationException

/** A narrow ASCII naming convention for the manually created test fixture.
 * Naming is NOT proof of provenance; a user must also explicitly attest the
 * selected document is their disposable test fixture before any metadata query.
 * Match the raw provider display name without normalization or truncation. */
private val FIXTURE_NAME = Regex("Fenver-B3-Test(?:\\.[A-Za-z0-9]{1,10})?", RegexOption.IGNORE_CASE)

internal fun isB3FixtureName(value: String): Boolean =
    value.all { it.code in 0x21..0x7E } && FIXTURE_NAME.matches(value)

/** Defence in depth for the stage-only test entry. No unapproved display name
 * can enter its core retrieval index or UI. This is a metadata-only boundary:
 * neither this wrapper nor its delegate reads file contents. */
internal class B3FixtureMetadataResolver(
    private val delegate: ExactDocumentMetadataResolver,
) : ExactDocumentMetadataResolver {
    override fun hasExactReadGrant(uri: String): Boolean =
        if (!ExactDocumentSelection.validExactDocumentUri(uri)) false else try {
            delegate.hasExactReadGrant(uri)
        } catch (e: CancellationException) { throw e }
        catch (_: RuntimeException) { false }

    override fun queryMetadata(uri: String): SelectedDocumentMetadata? {
        if (!hasExactReadGrant(uri)) return null
        return try {
            val result = delegate.queryMetadata(uri) ?: return null
            if (!isB3FixtureName(result.displayName) || !hasExactReadGrant(uri)) null else result
        } catch (e: CancellationException) { throw e }
        catch (_: RuntimeException) { null }
    }
}
