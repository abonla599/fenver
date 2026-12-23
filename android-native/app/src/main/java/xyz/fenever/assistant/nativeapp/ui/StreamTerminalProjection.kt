package xyz.fenever.assistant.nativeapp.ui

/** Domain-only projection: no credentials, Compose, history writes, network or
 * session ownership. Callers must apply it only to the original current turn. */
internal data class StreamTerminalRow(
    val content: String,
    val messageId: String? = null,
    val model: String? = null,
    val transient: Boolean = false,
)
internal data class StreamTerminalNotice(val text: String, val error: Boolean = false)
internal data class StreamTerminalProjection(
    val row: StreamTerminalRow? = null,
    val notice: StreamTerminalNotice? = null,
    val stopped: Boolean = false,
)

/** Failure details are visible only and must never enter model context/history PUT. */
internal fun transientStreamFailure(partialText: String, reason: String) =
    StreamTerminalRow((if (partialText.isNotEmpty()) partialText + "\n\n" else "") + "⚠️ " + reason,
        transient = true)

/**
 * Only the classified server outcome, not a local cancellation or a last text
 * fragment, can materialize a settled assistant row. The history-required gate
 * still lives with the original turn's authority; a projection is not proof
 * that history already contains this turn or permission to write it.
 */
internal fun projectStreamTerminal(outcome: TurnOutcome, partialText: String, fullText: String,
                                   doneId: String?, doneModel: String?, failureReason: String): StreamTerminalProjection {
    val text = partialText.ifEmpty { fullText }
    val model = doneModel?.ifBlank { null }
    return when (outcome) {
        TurnOutcome.SERVER_ERROR -> StreamTerminalProjection(
            row = transientStreamFailure(partialText, failureReason),
            notice = StreamTerminalNotice(failureReason, error = true))
        TurnOutcome.SERVER_CANCELLED -> StreamTerminalProjection(
            row = StreamTerminalRow(text + "\n\n（已停止生成）", doneId, model),
            notice = StreamTerminalNotice("已停止生成"),
            stopped = true)
        TurnOutcome.COMPLETED -> StreamTerminalProjection(
            row = StreamTerminalRow(text, doneId, model))
        TurnOutcome.NOT_STARTED, TurnOutcome.HISTORY_REQUIRED -> StreamTerminalProjection()
    }
}

/** A canonical read success is insufficient; the latest non-transient row must
 * be the exact settled assistant, with a nonblank terminal message id. */
internal fun canonicalHistoryMatchesThisTurn(doneId: String?, latestRole: String?, latestId: String?): Boolean =
    !doneId.isNullOrBlank() && latestRole == "assistant" && latestId == doneId
