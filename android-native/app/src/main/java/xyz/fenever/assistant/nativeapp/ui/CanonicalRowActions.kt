package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.MESSAGE_REACTIONS

/** A changed user message is a new server row, not the former immutable receipt. */
internal fun editedUserMessage(row: UiMsg, text: String) =
    row.copy(content = text, messageRef = null, reaction = null, replyTo = null,
        replyUserRef = null, createdAtMillis = null, localSend = null)

internal data class MessageReactionTarget(val localId: Long, val messageRef: String,
                                          val role: String, val messageId: String?,
                                          val content: String, val desired: String?) {
    fun current(rows: List<UiMsg>): Boolean =
        rows.count { !it.transient && it.messageRef == messageRef } == 1 &&
            rows.singleOrNull { it.localId == localId }?.let {
                !it.transient && it.messageRef == messageRef && it.role == role &&
                    it.messageId == messageId && it.content == content
            } == true
}

internal fun captureMessageReaction(rows: List<UiMsg>, rendered: UiMsg, emoji: String): MessageReactionTarget? {
    if (emoji !in MESSAGE_REACTIONS || rendered.transient || rendered.role !in listOf("user","assistant")) return null
    val ref = rendered.messageRef?.takeIf { it.isNotBlank() } ?: return null
    val row = rows.singleOrNull { it.localId == rendered.localId } ?: return null
    return MessageReactionTarget(rendered.localId, ref, rendered.role, rendered.messageId, rendered.content,
        emoji.takeUnless { it == row.reaction }).takeIf { it.current(rows) }
}

internal fun applyMessageReactionReceipt(rows: List<UiMsg>, target: MessageReactionTarget,
                                        returnedRef: String, returnedReaction: String?): List<UiMsg>? {
    if (!target.current(rows) || target.messageRef != returnedRef || target.desired != returnedReaction) return null
    return rows.map { if (it.localId == target.localId) it.copy(reaction = returnedReaction) else it }
}

internal fun invalidateMessageReactionTarget(rows: List<UiMsg>, target: MessageReactionTarget): List<UiMsg> =
    if (!target.current(rows)) rows else rows.map {
        if (it.localId == target.localId)
            it.copy(messageRef = null, reaction = null, replyTo = null, replyUserRef = null, createdAtMillis = null)
        else it
    }
