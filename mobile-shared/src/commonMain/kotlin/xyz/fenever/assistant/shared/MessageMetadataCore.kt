package xyz.fenever.assistant.shared

import xyz.fenever.assistant.nativeapp.MessageMetadataIdentity
import xyz.fenever.assistant.nativeapp.matchMessageMetadata

/** Portable metadata identity. Never contains account credentials. */
class MetadataRow(val role: String, val content: String, val messageId: String?, val ref: String?)
enum class MetadataAction { REF_UNAVAILABLE, REF_CONFIRMED }
class MetadataResolution internal constructor(
    val snapshotMatches: Boolean,
    val actions: List<MetadataAction>,
)

object MessageMetadataCore {
    fun resolve(local: List<MetadataRow>, remote: List<MetadataRow>): MetadataResolution {
        fun MetadataRow.identity() = MessageMetadataIdentity(role, content, messageId, ref)
        val matched = matchMessageMetadata(local.map { it.identity() }, remote.map { it.identity() })
            ?: return MetadataResolution(false, emptyList())
        return MetadataResolution(true, matched.map {
            if (it) MetadataAction.REF_CONFIRMED else MetadataAction.REF_UNAVAILABLE
        })
    }
}
