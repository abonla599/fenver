package xyz.fenever.assistant.nativeapp.ui

import java.util.UUID

/** The first submission binds a request id and a provider to the normalized goal.
 * Keep both after an uncertain response. A confirmed receipt or an edited goal
 * starts a separate submission. No credentials or task answers are retained. */
internal class TaskCreationDraft(private val nextId: () -> String = { UUID.randomUUID().toString() }) {
    class Request(val goal: String, val requestId: String, val provider: String,
                  val sessionId: String?)

    private var pending: Request? = null

    fun edit(goal: String) {
        if (pending?.goal != goal.trim()) pending = null
    }

    fun prepare(goal: String, provider: String, sessionId: String? = null): Request {
        val target = goal.trim()
        require(target.isNotEmpty())
        // Identical retries keep the original provider AND conversation.
        // A changed conversation must be a separately mounted creation form.
        return pending?.takeIf { it.goal == target }
            ?: Request(target, nextId(), provider, sessionId?.takeIf { it.isNotBlank() })
                .also { pending = it }
    }

    fun clear() { pending = null }
}
