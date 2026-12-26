package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.*

internal data class ModelFeedbackReceipt(val sessionId: String, val messageRef: String,
                                         val messageId: String, val rating: Int, val replayed: Boolean)

/** One scoped mutation. An old server cannot silently accept the legacy, unscoped action. */
internal class ScopedModelFeedbackApi(private val request: suspend (String, String) -> String) {
    suspend fun submit(sessionId: String, messageRef: String, messageId: String,
                       rating: Int): ModelFeedbackReceipt {
        require(listOf(sessionId, messageRef, messageId).all { it.isNotBlank() })
        require(rating == 1 || rating == -1)
        val payload = buildJsonObject {
            put("session_id", sessionId); put("message_ref", messageRef)
            put("message_id", messageId); put("rating", rating)
        }.toString()
        val json = Json.parseToJsonElement(request("/v1/feedback/scoped", payload)).jsonObject
        fun text(key: String) = (json[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
        val rawRating = (json["rating"] as? JsonPrimitive)?.takeUnless { it.isString }?.intOrNull
        val replayed = (json["replayed"] as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull
        check(text("status") == "success" && text("session_id") == sessionId &&
            text("message_ref") == messageRef && text("message_id") == messageId &&
            rawRating == rating && replayed != null) { "反馈回执不匹配" }
        return ModelFeedbackReceipt(sessionId, messageRef, messageId, rating, replayed)
    }
}
