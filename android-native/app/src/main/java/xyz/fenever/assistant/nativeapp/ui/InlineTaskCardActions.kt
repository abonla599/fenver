package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CancellationException
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.TaskApi

/** Main-dispatcher actions. The owner is fixed by the ViewModel, while the host
 * callbacks only live for the current invocation. No jobs survive the composable. */
internal class InlineTaskCardActions(
    private val cards: InlineTaskCardState,
    private val tasks: TaskApi,
    private val identityNow: () -> RenewalIdentity,
) {
    init { require(cards.identity == tasks.identity) }

    private fun errorText(e: Throwable): String =
        if (e is ApiException) TaskCard.readError(e.status, e.message.orEmpty())
        else TaskCard.NETWORK_ERROR_TEXT

    suspend fun refresh(hostCurrent: () -> Boolean, handleAuthFailure: (Throwable) -> Boolean) {
        cards.refresh(
            now = identityNow,
            listRaw = tasks::listTasks,
            detailRaw = tasks::getTask,
            handleAuthFailure = handleAuthFailure,
            errorText = ::errorText,
            hostCurrent = hostCurrent,
        )
    }

    suspend fun submit(
        rendered: TaskCardUi,
        hostCurrent: () -> Boolean,
        handleAuthFailure: (Throwable) -> Boolean,
    ) {
        fun current() = hostCurrent() && cards.current(identityNow())
        if (!current()) return
        val cur = cards.rendered(rendered, identityNow()) ?: return
        val text = cur.draft.trim()
        if (cur.busy || text.isEmpty()) return
        val view = TaskCard.view(cur.detailJson, false)
        if (!view.canAnswer || view.taskId != cur.taskId || view.owner != tasks.identity.owner) return

        val attempt = Any()
        if (!cards.replaceAnswerCard(cur, cur.copy(answerAttempt = attempt, error = ""), identityNow())) return
        var cancelled = false
        var failure = ""
        try {
            val response = tasks.answerTask(view.goal, view.taskId, text, view.waitingSince,
                background = TaskCard.isBackground(cur.detailJson))
            if (TaskCard.answerRefused(response)) failure = "回答未采用，请查看最新任务状态。"
        } catch (e: CancellationException) {
            cancelled = true
            throw e
        } catch (e: Exception) {
            if (!current() || cards.card?.answerAttempt !== attempt) return
            if (handleAuthFailure(e)) {
                cards.clear()
                return
            }
            failure = errorText(e)
        } finally {
            // A refresh may have delivered a new question on this task, or removed
            // the card and allowed a new submission. Only release our own attempt.
            val now = cards.card
            if (now != null && now.answerAttempt === attempt && current()) {
                val sameQuestion = now.questionLease === cur.questionLease
                val discard = sameQuestion && !cancelled && failure.isEmpty()
                cards.replaceAnswerCard(now, now.copy(answerAttempt = null,
                    draft = if (discard) "" else now.draft), identityNow())
                if (!cancelled && sameQuestion) {
                    // The server may have accepted a disconnected POST. Re-read, never resend.
                    refresh(hostCurrent, handleAuthFailure)
                    val latest = cards.rendered(cur, identityNow())
                    if (failure.isNotEmpty() && latest != null && latest.error.isEmpty()
                        && !latest.busy && current()) {
                        cards.replaceAnswerCard(latest, latest.copy(error = failure), identityNow())
                    }
                }
            }
        }
    }
}
