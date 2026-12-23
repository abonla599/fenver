package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import java.util.concurrent.CancellationException

/** Memory-only; question lease follows TaskCard.sameQuestion, never guessed
 * across legacy refresh without a canonical waiting_since. */
internal data class TaskCardUi(
    val owner: String, val server: String, val taskId: String, val detailJson: String,
    val draft: String = "", val answerAttempt: Any? = null, val error: String = "",
    val questionLease: Any = Any(),
) {
    val busy: Boolean get() = answerAttempt != null
}

/** Main-dispatcher state scoped to mounted account generation, not session. */
internal class InlineTaskCardState(
    val identity: RenewalIdentity,
    private val publish: (TaskCardUi?) -> Unit,
) {
    private var mounted = true
    private var activeRead: Any? = null
    var card: TaskCardUi? = null
        private set
    fun current(now: RenewalIdentity): Boolean = mounted && identity.owner.isNotEmpty() && now == identity
    private fun set(value: TaskCardUi?) { card = value; publish(value) }
    fun clear() { activeRead = null; set(null) }
    fun dispose() { mounted = false; clear() }
    fun rendered(rendered: TaskCardUi, now: RenewalIdentity): TaskCardUi? =
        card?.takeIf { current(now) && it.questionLease === rendered.questionLease }
    fun edit(rendered: TaskCardUi, text: String, now: RenewalIdentity) {
        val latest = rendered(rendered, now) ?: return
        if (!latest.busy) set(latest.copy(draft = text))
    }
    fun replaceAnswerCard(expected: TaskCardUi, next: TaskCardUi, now: RenewalIdentity): Boolean {
        if (!current(now) || card !== expected || expected.questionLease !== next.questionLease) return false
        set(next)
        return true
    }
    suspend fun refresh(
        now: () -> RenewalIdentity, listRaw: suspend () -> String,
        detailRaw: suspend (String) -> String, handleAuthFailure: (Throwable) -> Boolean,
        errorText: (Throwable) -> String,
        hostCurrent: () -> Boolean = { true },
    ) {
        if (!hostCurrent() || !current(now())) return
        val ticket = Any().also { activeRead = it }
        fun valid() = activeRead === ticket && current(now()) && hostCurrent()
        fun failed(e: Exception, expectedTask: String? = null) {
            if (!valid()) return
            if (handleAuthFailure(e)) { clear(); return }
            val latest = card
            if (latest != null && (expectedTask == null || latest.taskId == expectedTask))
                set(latest.copy(error = errorText(e)))
        }
        val list = try { listRaw() }
        catch (e: CancellationException) { throw e }
        catch (e: Exception) { failed(e); return }
        if (!valid()) return
        val id = TaskCard.waitingTaskId(list, identity.owner)
        if (id.isEmpty()) { set(null); return }
        val detail = try { detailRaw(id) }
        catch (e: CancellationException) { throw e }
        catch (e: Exception) { failed(e, id); return }
        if (!valid()) return
        val view = TaskCard.view(detail, false)
        if (!view.visible || view.taskId != id || view.owner != identity.owner) { set(null); return }
        val previous = card?.takeIf { it.taskId == id }
        val same = previous?.takeIf { view.sameQuestion(TaskCard.view(it.detailJson, false)) }
        set(TaskCardUi(identity.owner, identity.server, id, detail,
            draft = same?.draft.orEmpty(), answerAttempt = previous?.answerAttempt,
            questionLease = same?.questionLease ?: Any()))
    }
}
