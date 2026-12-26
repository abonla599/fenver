package xyz.fenever.assistant.nativeapp

import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/** Immutable scope for ONE task on ONE attempt and conversation.
 * The originating authenticated generation is part of the target, not read later
 * from a replacement account. No message text or credentials are stored here. */
internal data class TaskFollowupTarget(
    val identity: RenewalIdentity, val taskId: String, val sessionId: String,
    val providerId: String, val attemptId: String,
) {
    fun matches(now: RenewalIdentity, session: String, provider: String) =
        identity == now && sessionId == session && providerId == provider
}

internal enum class TaskFollowupAssociation(val wire: String) { EXPLICIT("explicit"), AUTO("auto") }

internal data class TaskFollowupChoice(val target: TaskFollowupTarget, val goal: String)

internal data class TaskFollowupRoute(
    val target: TaskFollowupTarget, val association: TaskFollowupAssociation,
)

internal data class TaskFollowupIntent(
    val target: TaskFollowupTarget, val messageRef: String, val requestId: String,
    val association: TaskFollowupAssociation,
)

internal enum class TaskFollowupStatus { RECORDED, INCLUDED }
internal data class TaskFollowupReceipt(val status: TaskFollowupStatus, val replayed: Boolean)

internal sealed interface TaskFollowupOutcome {
    data class Confirmed(val receipt: TaskFollowupReceipt) : TaskFollowupOutcome
    /** No mutation for a stale or unavailable target. */
    data object NotSent : TaskFollowupOutcome
    /** A transport may have opened; never infer rejection or automatically retry. */
    data object Unconfirmed : TaskFollowupOutcome
    /** UI host/account changed; it cannot publish a notice into the replacement scope. */
    data object Stale : TaskFollowupOutcome
}

/** Identical task/message intent IDs for pre-send and post-send selection. */
internal fun explicitPersistedTaskFollowup(target: TaskFollowupTarget, messageRef: String): TaskFollowupIntent? {
    val ref = canonicalUuid(messageRef) ?: return null
    val id = followupRequestId(target, ref)
    return TaskFollowupIntent(target, ref, id, TaskFollowupAssociation.EXPLICIT)
}

private fun followupRequestId(target: TaskFollowupTarget, ref: String) = UUID.nameUUIDFromBytes(
    ("fenver-task-followup-v1:" + target.taskId + ":" + ref).toByteArray(Charsets.UTF_8)
).toString()

private fun canonicalUuid(value: String?): String? {
    val id = value ?: return null
    return id.takeIf { runCatching { UUID.fromString(it).toString() == it }.getOrDefault(false) }
}

/** Consumed once by the exact ordinary SSE turn's server-confirmed start frame.
 * Legacy starts (no user ref), non-start frames and repeated cursors create no
 * task write. A deterministic UUID makes the same task/ref idempotent as well. */
internal class TaskFollowupStartLatch(private val route: TaskFollowupRoute) {
    private var observed = false
    fun take(runId: String, userMessageRef: String?): TaskFollowupIntent? {
        if (observed) return null
        observed = true
        if (canonicalUuid(runId) == null) return null
        val ref = canonicalUuid(userMessageRef) ?: return null
        val id = followupRequestId(route.target, ref)
        return TaskFollowupIntent(route.target, ref, id, route.association)
    }
}

/** Strict parsing of only the new steering envelope. Old servers omit it;
 * that never authorizes an inferred target or a user message identity. */
internal object TaskFollowupWire {
    private fun obj(raw: String): JsonObject? =
        runCatching { Json.parseToJsonElement(raw) as? JsonObject }.getOrNull()
    private fun JsonObject.text(key: String): String? =
        (get(key) as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
    private fun JsonObject.flag(key: String): Boolean? =
        (get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    private fun target(raw: JsonObject, identity: RenewalIdentity, requireAccepting: Boolean): TaskFollowupTarget? {
        if (raw.text("user_id") != identity.owner || identity.owner.isBlank() ||
            identity.server.isBlank() || raw.flag("background") != true) return null
        val steer = raw["steering"] as? JsonObject ?: return null
        if (requireAccepting && (raw.text("status") != "running" ||
                raw.flag("stop_requested") != false || steer.flag("accepts_input") != true)) return null
        return TaskFollowupTarget(
            identity, canonicalUuid(raw.text("task_id")) ?: return null,
            canonicalUuid(steer.text("session_id")) ?: return null,
            steer.text("provider_id")?.takeIf { it.isNotBlank() && it.length <= 128 } ?: return null,
            canonicalUuid(steer.text("attempt_id")) ?: return null,
        )
    }

    fun acceptingTarget(raw: String, identity: RenewalIdentity, expectedTask: String,
                        session: String, provider: String): TaskFollowupTarget? =
        obj(raw)?.let { target(it, identity, requireAccepting = true) }
            ?.takeIf { it.taskId == expectedTask && it.matches(identity, session, provider) }

    private fun receipt(raw: JsonObject, intent: TaskFollowupIntent): TaskFollowupReceipt? {
        if (raw.text("message_ref") != intent.messageRef ||
            raw.text("request_id") != intent.requestId) return null
        val status = when (raw.text("status")) {
            "recorded" -> TaskFollowupStatus.RECORDED
            "included" -> TaskFollowupStatus.INCLUDED
            else -> return null
        }
        return TaskFollowupReceipt(status, raw.flag("replayed") ?: return null)
    }

    /** A list response is display-only. Duplicate task IDs are ambiguous even
     * when only one duplicate appears accepting; never pick either occurrence. */
    fun choices(raw: String, identity: RenewalIdentity, session: String, provider: String): List<TaskFollowupChoice> {
        val rows = (obj(raw)?.get("tasks") as? JsonArray)?.mapNotNull { it as? JsonObject }
            ?: return emptyList()
        val counts = rows.mapNotNull { it.text("task_id") }.groupingBy { it }.eachCount()
        return rows.mapNotNull { row ->
            val target = target(row, identity, requireAccepting = true) ?: return@mapNotNull null
            if (counts[target.taskId] != 1 || !target.matches(identity, session, provider)) return@mapNotNull null
            val goal = row.text("goal")?.trim()?.takeIf { it.isNotBlank() }?.take(120) ?: return@mapNotNull null
            TaskFollowupChoice(target, goal)
        }
    }

    fun receipt(raw: String, intent: TaskFollowupIntent): TaskFollowupReceipt? =
        obj(raw)?.let { receipt(it, intent) }

    /** Preserve the exact owner/attempt even if the task stopped accepting new
     * content. Only a single matching persisted receipt can confirm a lost ACK. */
    fun recoveredReceipt(raw: String, intent: TaskFollowupIntent): TaskFollowupReceipt? {
        val data = obj(raw) ?: return null
        if (target(data, intent.target.identity, requireAccepting = false) != intent.target)
            return null
        val followups = (data["steering"] as? JsonObject)?.get("followups") as? JsonArray ?: return null
        return followups.mapNotNull { (it as? JsonObject)?.let { row -> receipt(row, intent) } }
            .singleOrNull()
    }
}

/** Uses renewable scoped GETs, but mutations use TaskApi's single-attempt write.
 * No semantic guessing or background candidate polling. The user explicitly
 * selects the task; ordinary chat remains independent. */
internal class TaskFollowupRepository(private val api: TaskApi) {
    suspend fun choices(sessionId: String, providerId: String,
                        current: () -> Boolean): List<TaskFollowupChoice>? {
        if (!current() || canonicalUuid(sessionId) == null || providerId.isBlank()) return null
        val raw = api.runningTaskLinks()
        if (!current()) return null
        return TaskFollowupWire.choices(raw, api.identity, sessionId, providerId)
    }

    suspend fun select(taskId: String, sessionId: String, providerId: String,
                       current: () -> Boolean): TaskFollowupTarget? {
        if (!current() || canonicalUuid(taskId) == null || canonicalUuid(sessionId) == null ||
            providerId.isBlank()) return null
        val raw = api.getTask(taskId)
        if (!current()) return null
        return TaskFollowupWire.acceptingTarget(raw, api.identity, taskId, sessionId, providerId)
    }

    suspend fun deliver(intent: TaskFollowupIntent, current: () -> Boolean): TaskFollowupOutcome {
        if (!current() || intent.target.identity != api.identity) return TaskFollowupOutcome.Stale
        if (intent.association != TaskFollowupAssociation.EXPLICIT) return TaskFollowupOutcome.NotSent
        val target = intent.target
        // Verify the selected target immediately before a mutation. The server
        // also compares expected owner/session/provider/attempt atomically.
        val detail = try { api.getTask(target.taskId) }
            catch (e: CancellationException) { throw e }
            catch (_: Exception) { return if (current()) TaskFollowupOutcome.NotSent else TaskFollowupOutcome.Stale }
        if (!current()) return TaskFollowupOutcome.Stale
        if (TaskFollowupWire.acceptingTarget(detail, api.identity, target.taskId,
                target.sessionId, target.providerId) != target) return TaskFollowupOutcome.NotSent
        val response = try { api.addFollowup(intent) }
            catch (e: CancellationException) { throw e }
            // A 409 can be synthesized locally after a credential change
            // even if the server received the mutation. Treat any exception
            // after attempting the write as uncertain until readback.
            catch (_: Exception) { null }
        if (!current()) return TaskFollowupOutcome.Stale
        val receipt = response?.let { TaskFollowupWire.receipt(it, intent) }
        if (receipt != null) return TaskFollowupOutcome.Confirmed(receipt)
        // One read-only recovery is permitted. Replaying the POST is not.
        val canonical = try { api.getTask(target.taskId) }
            catch (e: CancellationException) { throw e }
            catch (_: Exception) { null }
        if (!current()) return TaskFollowupOutcome.Stale
        return canonical?.let { TaskFollowupWire.recoveredReceipt(it, intent) }
            ?.let { TaskFollowupOutcome.Confirmed(it) } ?: TaskFollowupOutcome.Unconfirmed
    }
}
