package xyz.fenever.assistant.nativeapp.ui

import java.util.UUID

/**
 * UI-only delivery state. Neither queued intents nor the Start receipt are
 * permission to write history, resend, or reveal a server-owned message ref.
 * A positively verified canonical history alone reconciles the existing row.
 */
enum class LocalSendPhase { SENDING, SERVER_ACCEPTED, UNCONFIRMED, CANONICAL }

data class LocalSendPresentation(
    val queueIntentId: String? = null,
    val canonicalRefRequired: Boolean = false,
    val phase: LocalSendPhase = LocalSendPhase.SENDING,
    val serverUserRef: String? = null,
) {
    fun observeStart(ref: String?): LocalSendPresentation {
        if (phase != LocalSendPhase.SENDING || !canonicalReceiptRef(ref)) return this
        return copy(phase = LocalSendPhase.SERVER_ACCEPTED, serverUserRef = ref)
    }
    fun unresolved(): LocalSendPresentation =
        if (phase == LocalSendPhase.SENDING) copy(phase = LocalSendPhase.UNCONFIRMED) else this

    fun reconciled(): LocalSendPresentation = copy(phase = LocalSendPhase.CANONICAL)

    // Fresh nonquote appends (including attachments) preserve the real Start
    // row reference. Quoted turns use their independent receipt protocol.
    fun expectedCanonicalRef(): String? = serverUserRef?.takeIf { canonicalRefRequired }
}

internal fun canonicalReceiptRef(ref: String?): Boolean {
    if (ref.isNullOrBlank()) return false
    val id = runCatching { UUID.fromString(ref) }.getOrNull() ?: return false
    return id.toString() == ref && id.variant() == 2 && id.version() == 4
}

/** Server message IDs are action metadata, not unique Compose item keys. A
 * whole-history PUT can contain duplicate message IDs. Local row identity and
 * the accepted pending intent transition are stable and never use those IDs. */
internal fun chatMessageRenderKey(localId: Long, queueIntentId: String?): String =
    queueIntentId?.let { "intent-$it" } ?: "local-$localId"

internal enum class PendingChatPhase { WAITING, CLAIMED, RETRY_REQUIRED }
internal data class PendingChatRow<T>(
    val item: T,
    val phase: PendingChatPhase,
    val canEditOrDelete: Boolean,
    val canRetry: Boolean,
)

/** Pure display projection. The active unopened claim stays visible while its
 * queue slot is reserved, but its accepted local UiMsg replaces it by the
 * same local intent identity. No content-based deduplication. */
internal fun <T> projectPendingChatRows(
    queued: List<T>,
    unopenedClaim: T?,
    acceptedIntentIds: Set<String>,
    paused: Boolean,
    retryAllowed: Boolean,
    id: (T) -> String,
): List<PendingChatRow<T>> {
    val claimedId = unopenedClaim?.let(id)
    val shown = HashSet<String>()
    val rows = ArrayList<PendingChatRow<T>>()
    if (unopenedClaim != null && claimedId != null && claimedId !in acceptedIntentIds) {
        shown.add(claimedId)
        rows.add(PendingChatRow(unopenedClaim, PendingChatPhase.CLAIMED, false, false))
    }
    queued.forEachIndexed { index, item ->
        val key = id(item)
        if (key !in acceptedIntentIds && key != claimedId && shown.add(key)) {
            val retryHead = index == 0 && unopenedClaim == null && paused
            rows.add(PendingChatRow(item,
                if (retryHead) PendingChatPhase.RETRY_REQUIRED else PendingChatPhase.WAITING,
                true, retryHead && retryAllowed))
        }
    }
    return rows
}
