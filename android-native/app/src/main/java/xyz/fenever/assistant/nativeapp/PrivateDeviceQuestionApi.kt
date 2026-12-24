package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject

/** Raw response is private, never logged or rewrapped as a normal chat result. */
internal class PrivateDeviceResponse(val body: String, val cacheControl: String?) {
    // The dedicated server contract is exactly no-store. Reject missing,
    // repeated or contradictory cache directives rather than interpreting them.
    fun hasNoStore(): Boolean = cacheControl?.trim()?.equals("no-store", true) == true
}

/** Parse only bounded private response objects. JsonObject is a map and
 * would silently coalesce duplicate keys, so scan the top-level keys before
 * parsing. The actual JSON parser still owns all syntax/value validation.
 * Accepted response shapes contain only primitives or an empty trace array. */
internal fun strictPrivateObject(json: Json, raw: String, maxBytes: Int): JsonObject? {
    if (raw.length > maxBytes || raw.toByteArray(Charsets.UTF_8).size > maxBytes) return null
    val keys = mutableSetOf<String>()
    var depth = 0
    var expectKey = false
    var i = 0
    while (i < raw.length) {
        when (val ch = raw[i]) {
            '"' -> {
                val start = i++
                var closed = false
                while (i < raw.length) {
                    val c = raw[i++]
                    if (c == '\\') {
                        if (i == raw.length) return null
                        i++
                    } else if (c == '"') {
                        closed = true
                        break
                    }
                }
                if (!closed) return null
                if (depth == 1 && expectKey) {
                    val key = runCatching { json.parseToJsonElement(raw.substring(start, i)) as? JsonPrimitive }
                        .getOrNull()?.takeIf { it.isString }?.content ?: return null
                    if (!keys.add(key)) return null
                    expectKey = false
                }
                continue
            }
            '{', '[' -> {
                if (depth == 0) {
                    if (ch != '{') return null
                    expectKey = true
                }
                if (++depth > 8) return null
            }
            '}', ']' -> if (--depth < 0) return null
            ',' -> if (depth == 1) expectKey = true
        }
        i++
    }
    if (depth != 0) return null
    val result = runCatching { json.parseToJsonElement(raw) as? JsonObject }.getOrNull() ?: return null
    return result.takeIf { it.keys == keys }
}

/** Exact model named to the user before one-time sharing. No default provider
 * fallback: the selection is frozen until the explicit private question send. */
internal data class PrivateDeviceProvider(val providerId: String, val model: String,
                                          val displayName: String, val thinkingLevel: String? = null) {
    fun valid() = xyz.fenever.assistant.core.DeviceContextPayload.validRouteField(providerId) &&
        xyz.fenever.assistant.core.DeviceContextPayload.validRouteField(model) && displayName.isNotBlank()
}

/** Plain in-memory text only. Not UiMsg, StoredMessage, stream event, trace,
 * recent context, persisted identifier, or recommendation input. */
internal class PrivateDeviceAnswer(val text: String)

internal class PrivateDeviceQuestionApi(
    private val json: Json,
    private val request: suspend (String, MessageScope, () -> Boolean) -> PrivateDeviceResponse,
) {
    /** No generic send/stream/model selection. Exactly the user's current text
     * and the once-confirmed context reference; no prior messages or attachment DTOs. */
    suspend fun ask(consent: DeviceContextConsent, receipt: DeviceContextConsent.Receipt,
                    provider: PrivateDeviceProvider, sessionId: String?, question: String,
                    explicitSend: Boolean, stillHere: () -> Boolean): PrivateDeviceAnswer? {
        val text = question.trim()
        if (!explicitSend || !validQuestion(text) ||
            !provider.valid() || !stillHere()) return null
        val lease = consent.claimPrivateReceipt(receipt, provider) ?: return null
        try {
            fun current() = stillHere() && consent.privateCurrent(lease)
            if (!current()) return null
            val body = buildJsonObject {
                put("provider", JsonPrimitive(provider.providerId))
                put("model", JsonPrimitive(provider.model))
                sessionId?.takeIf { it.isNotBlank() }?.let { put("session_id", JsonPrimitive(it)) }
                provider.thinkingLevel?.takeIf { it.isNotBlank() }?.let { put("thinking_level", JsonPrimitive(it)) }
                put("messages", JsonArray(listOf(buildJsonObject {
                    put("role", JsonPrimitive("user"))
                    put("content", JsonPrimitive(text))
                })))
                put("device_context_ref", JsonPrimitive(lease.receipt.contextRef))
            }.toString()
            val response = request(body, consent.scope, ::current)
            if (!current() || !response.hasNoStore()) return null
            val result = strictPrivateObject(json, response.body, 256 * 1024) ?: return null
            if (!validPrivateShape(result, provider) || !current()) return null
            return PrivateDeviceAnswer((result["reply"] as JsonPrimitive).content)
        } finally {
            // Success, unknown delivery, validation failure and cancellation all consume this exact receipt.
            consent.finishPrivate(lease)
        }
    }

    companion object {
        internal fun validQuestion(raw: String): Boolean =
            raw.isNotBlank() && raw.trim().toByteArray(Charsets.UTF_8).size <= 16 * 1024
    }

    private fun validPrivateShape(result: JsonObject, provider: PrivateDeviceProvider): Boolean {
        if (result.keys != setOf("reply", "message_id", "provider", "model", "trace", "ephemeral", "device_context_used")) return false
        fun string(key: String) = (result[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
        fun truth(key: String) = (result[key] as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull == true
        return !string("reply").isNullOrBlank() && !string("message_id").isNullOrBlank() &&
            string("provider") == provider.providerId && string("model") == provider.model &&
            (result["trace"] as? JsonArray)?.isEmpty() == true && truth("ephemeral") && truth("device_context_used")
    }
}
