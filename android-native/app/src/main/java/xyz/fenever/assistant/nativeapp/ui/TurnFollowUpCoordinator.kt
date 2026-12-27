package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import xyz.fenever.assistant.nativeapp.FollowUpReply

/**
 * A mounted owner/server's continuation state. The chat host still controls
 * navigation, canonical history proof, foreground/IME visibility and composer
 * writes. This coordinator alone owns local-vs-paid eligibility, attempt
 * reservation, response guards and the bounded sanitized model cache.
 *
 * No credential lookup, history persistence, automatic retry, or automatic
 * send happens here. The host supplies its original scoped transport and live
 * authority predicates, and resets the coordinator when owner/server changes.
 * Calls remain on the host's composition coroutine/main-state boundary.
 */
internal class TurnFollowUpCoordinator {
    private data class Ready(
        val local: Triple<String, Int, Long>? = null,
        val model: Triple<String, Int, Long>? = null,
    )

    private var ready by mutableStateOf(Ready())
    private val predictionAttempted = mutableSetOf<String>()
    private val predictionCache = mutableStateMapOf<String, List<String>>()

    /** Reopened histories may lack terminal proof: this grants no new model proof. */
    fun recordReopened(sessionId: String, epoch: Int, last: UiMsg?) {
        ready = ready.copy(local = last?.let { Triple(sessionId, epoch, it.localId) })
    }

    /** Called only after the host verifies this exact turn in persisted history. */
    fun recordSettled(sessionId: String, epoch: Int, last: UiMsg?) {
        val proof = last?.let { Triple(sessionId, epoch, it.localId) }
        ready = Ready(local = proof, model = proof)
    }

    fun finalAssistant(sessionId: String, sessionEpoch: Int, messages: List<UiMsg>): UiMsg? =
        messages.lastOrNull()?.takeIf {
            ready.local == Triple(sessionId, sessionEpoch, it.localId) &&
                !it.isServerEvent && completedAssistantForFollowUp(it.role, it.content, it.transient)
        }

    fun finalUser(messages: List<UiMsg>, finalAssistant: UiMsg?): UiMsg? =
        if (finalAssistant != null && !finalAssistant.isServerEvent)
            lastMatchingBeforeTail(messages) { it.role == "user" && !it.transient && !it.isServerEvent }
        else null

    fun modelKey(sessionId: String, sessionEpoch: Int, finalAssistant: UiMsg?): String? {
        val candidate = finalAssistant ?: return null
        val proof = Triple(sessionId, sessionEpoch, candidate.localId)
        if (ready.model != proof || ready.local != proof || candidate.isServerEvent ||
            !completedAssistantForFollowUp(candidate.role, candidate.content, candidate.transient)) return null
        return candidate.messageRef?.takeIf { it.isNotBlank() }
            ?.let { ref -> "turn:$sessionId:$ref" }
    }

    /**
     * The attempt is consumed before acquiring credentials, as previously:
     * invalid scope, unsupported server, timeout, cancellation or opt-out
     * must never lead to a second possibly billable call for this turn.
     */
    suspend fun <S> requestPrediction(
        key: String, sid: String, ref: String, modelSuggestionsOn: Boolean,
        captureScope: () -> S, scopeCurrent: (S) -> Boolean,
        request: suspend (String, String, S) -> FollowUpReply,
        currentPredictionKey: () -> String?, modelEnabledNow: () -> Boolean,
    ) {
        if (!modelSuggestionsOn || !predictionAttempted.add(key)) return
        val requestScope = captureScope()
        if (!scopeCurrent(requestScope)) return
        val reply = try {
            request(sid, ref, requestScope)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            return // Unsupported/old server/offline: keep local suggestions.
        }
        if (currentPredictionKey() != key || !scopeCurrent(requestScope) || !modelEnabledNow()) return
        val clean = safeFollowUpPhrases(reply.suggestions)
        if (reply.source == "model" && clean.size >= 2) {
            if (predictionCache.size >= 64) predictionCache.keys.firstOrNull()?.let { predictionCache.remove(it) }
            predictionCache[key] = clean
        }
    }

    fun cachedModelPrompts(modelSuggestionsOn: Boolean, turnPredictionKey: String?): List<String>? =
        if (modelSuggestionsOn && turnPredictionKey != null) predictionCache[turnPredictionKey] else null
}
