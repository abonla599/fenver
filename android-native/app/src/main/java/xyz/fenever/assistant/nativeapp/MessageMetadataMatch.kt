package xyz.fenever.assistant.nativeapp

/** Identity fields only; UI state and server-owned reactions are deliberately not match keys. */
internal data class MessageMetadataIdentity(
    val role: String, val content: String, val messageId: String?, val ref: String?
) {
    val signature get() = Triple(role, content, messageId)
    val confirmedRef get() = ref?.takeIf { it.isNotBlank() }
}

/**
 * A normal metadata refresh is not a full conversation reload. A returned ref may only
 * be attached to the same local row if its ordered signature and any already confirmed
 * ref still agree. Equal signatures with multiple unknown refs are ambiguous, even when
 * the lists have identical contents and length (e.g. two successive "好的").
 *
 * null: the snapshot disagrees; invalidate its actions and reopen the session.
 * false entry: no provable server ref for this row (legacy server or ambiguous twins).
 * true entry: the ref is provable from a known ref or a unique remaining signature.
 */
internal fun matchMessageMetadata(
    local: List<MessageMetadataIdentity>, remote: List<MessageMetadataIdentity>
): List<Boolean>? {
    if (local.size != remote.size) return null
    val localRefs = local.mapNotNull { it.confirmedRef }
    val remoteRefs = remote.mapNotNull { it.confirmedRef }
    if (localRefs.size != localRefs.toSet().size || remoteRefs.size != remoteRefs.toSet().size)
        return null
    if (local.indices.any { i ->
            local[i].signature != remote[i].signature ||
                (local[i].confirmedRef != null && local[i].confirmedRef != remote[i].confirmedRef)
        }) return null

    val unanchored = local.filter { it.confirmedRef == null }.groupingBy { it.signature }.eachCount()
    return local.indices.map { i ->
        remote[i].confirmedRef != null &&
            (local[i].confirmedRef != null || unanchored[local[i].signature] == 1)
    }
}
