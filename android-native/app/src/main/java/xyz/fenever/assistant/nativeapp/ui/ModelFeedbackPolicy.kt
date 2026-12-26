package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.ModelFeedbackReceipt
import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal data class ModelFeedbackTarget(val identity: RenewalIdentity, val navigation: SessionReadTicket,
                                        val localId: Long, val messageRef: String, val messageId: String,
                                        val content: String, val rating: Int) {
    fun current(rows: List<UiMsg>, activeIdentity: RenewalIdentity, activeNavigation: SessionReadTicket): Boolean =
        identity == activeIdentity && navigation == activeNavigation &&
            rows.singleOrNull { it.localId == localId }?.let { row ->
                row.messageRef == messageRef && row.messageId == messageId && row.content == content &&
                    canAddressModelFeedback(rows, row)
            } == true
}

internal fun feedbackMessageShape(row: UiMsg) = row.role == "assistant" && !row.transient &&
    !row.isServerEvent && !row.messageRef.isNullOrBlank() && !row.messageId.isNullOrBlank()

internal fun uniqueFeedbackMessageIds(rows: List<UiMsg>): Set<String> =
    rows.filterNot { it.transient }.mapNotNull { it.messageId?.takeIf(String::isNotBlank) }
        .groupingBy { it }.eachCount().filterValues { it == 1 }.keys

internal fun canAddressModelFeedback(rows: List<UiMsg>, row: UiMsg) = feedbackMessageShape(row) &&
    rows.count { !it.transient && it.messageRef == row.messageRef } == 1 &&
    rows.count { !it.transient && it.messageId == row.messageId } == 1

internal fun captureModelFeedback(rows: List<UiMsg>, rendered: UiMsg, identity: RenewalIdentity,
                                  navigation: SessionReadTicket, rating: Int): ModelFeedbackTarget? {
    if ((rating != 1 && rating != -1) || navigation.sessionId.isBlank() ||
        navigation.owner != identity.owner || navigation.server != identity.server) return null
    val row = rows.singleOrNull { it.localId == rendered.localId } ?: return null
    if (row.messageRef != rendered.messageRef || row.messageId != rendered.messageId ||
        row.content != rendered.content || !canAddressModelFeedback(rows, row) || row.feedback == rating) return null
    return ModelFeedbackTarget(identity, navigation, row.localId, row.messageRef!!, row.messageId!!, row.content, rating)
}

internal fun applyModelFeedbackReceipt(rows: List<UiMsg>, target: ModelFeedbackTarget,
                                       receipt: ModelFeedbackReceipt, activeIdentity: RenewalIdentity,
                                       activeNavigation: SessionReadTicket): List<UiMsg>? {
    if (!target.current(rows, activeIdentity, activeNavigation) ||
        receipt.sessionId != target.navigation.sessionId || receipt.messageRef != target.messageRef ||
        receipt.messageId != target.messageId || receipt.rating != target.rating) return null
    return rows.map { row -> if (row.localId == target.localId) row.copy(feedback = receipt.rating) else row }
}
