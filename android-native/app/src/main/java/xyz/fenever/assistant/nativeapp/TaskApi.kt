package xyz.fenever.assistant.nativeapp

import java.net.URLEncoder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import xyz.fenever.assistant.core.TaskCenter

/**
 * The task center and the inline card use the same wire contract. A page captures
 * its identity once. Only the transport looks up credentials, never the UI.
 */
internal class TaskApi(
    val identity: RenewalIdentity,
    private val read: suspend (String, RenewalIdentity) -> String,
    private val write: suspend (String, String?, RenewalIdentity) -> String,
) {
    private fun encode(value: String) = URLEncoder.encode(value, "UTF-8")
    private fun path(id: String) = "/v1/tasks/" + encode(id)
    private fun body(vararg fields: Pair<String, String?>): String = buildJsonObject {
        for ((key, value) in fields) if (value != null) put(key, value)
    }.toString()

    // Old servers only return an unpaginated list. TaskCard filters that list by owner.
    suspend fun listTasks(): String = read("/v1/tasks", identity)

    // On-demand, owner-filtered discovery, never a background poll or a write.
    suspend fun runningTaskLinks(): String = read("/v1/tasks?mine=true&status=running", identity)

    suspend fun taskPage(offset: Int, status: String): String {
        val filter = if (status.isEmpty()) "" else "&status=" + encode(status)
        return read("/v1/tasks?mine=true&limit=${TaskCenter.PAGE_SIZE}&offset=$offset$filter", identity)
    }

    suspend fun taskActivityPage(offset: Int, status: String, sort: String): String {
        require(sort == "status" || sort == "updated")
        val filter = if (status.isEmpty()) "" else "&status=" + encode(status)
        return read("/v1/tasks?mine=true&limit=${TaskCenter.PAGE_SIZE}&offset=$offset$filter&activity_sort=" +
            encode(sort), identity)
    }

    suspend fun getTask(taskId: String): String = read(path(taskId), identity)

    suspend fun startTask(goal: String, requestId: String, providerId: String,
                          sessionId: String? = null): String =
        write("/v1/tasks", body(
            "goal" to goal, "request_id" to requestId, "expected_user_id" to identity.owner,
            "provider_id" to providerId.takeIf { it.isNotBlank() },
            "session_id" to sessionId?.takeIf { it.isNotBlank() },
        ), identity)

    suspend fun addFollowup(intent: TaskFollowupIntent): String {
        val target = intent.target
        require(target.identity == identity && intent.association == TaskFollowupAssociation.EXPLICIT)
        return write(path(target.taskId) + "/followups", body(
            "request_id" to intent.requestId,
            "session_id" to target.sessionId, "expected_user_id" to identity.owner,
            "expected_provider_id" to target.providerId,
            "expected_attempt_id" to target.attemptId, "message_ref" to intent.messageRef,
            "association" to intent.association.wire,
        ), identity)
    }

    suspend fun resumeTask(taskId: String, checkpoint: String): String =
        write(path(taskId) + "/resume", body("checkpoint_id" to checkpoint), identity)

    suspend fun decideTask(taskId: String, waitingSince: String, allow: Boolean): String =
        write(path(taskId) + "/resume", body(
            "approval_decision" to if (allow) "allow" else "reject",
            "expected_waiting_since" to waitingSince,
        ), identity)

    suspend fun stopTask(taskId: String): String = write(path(taskId) + "/cancel", null, identity)

    // Legacy /orchestrate requires the original goal. Neither protocol logs the answer.
    suspend fun answerTask(goal: String, taskId: String, userAnswer: String, waitingSince: String,
                           background: Boolean): String =
        if (background) write(path(taskId) + "/resume", body(
            "user_answer" to userAnswer, "expected_waiting_since" to waitingSince,
        ), identity)
        else write("/v1/agent/orchestrate", body(
            "goal" to goal, "task_id" to taskId, "user_answer" to userAnswer,
            "expected_waiting_since" to waitingSince.takeIf { it.isNotBlank() },
        ), identity)
}
