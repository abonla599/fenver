package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.*

private val commonFields = setOf("role", "content", "message_ref", "created_at", "reaction")
private val userFields = commonFields + "source_provider_id"
private val answerFields = commonFields + setOf("message_id", "trace", "memory_ids")
private val taskFields = commonFields + setOf("message_id", "task_result_id")
private val automationFields = commonFields + setOf("message_id", "automation_id", "automation_event_id")

internal enum class IdleFields { UNVERIFIED, EVENTS_ONLY, PLAIN }

/** Check keys before ignoreUnknownKeys loses evidence of unsupported row types.
 * Keep ordinary decoding compatible for reopen and existing metadata overlays. */
internal fun Json.decodeMessageMetadata(text: String, expectedSession: String? = null): SessionDetail {
    val document = parseToJsonElement(text)
    val decoded = decodeFromJsonElement<SessionDetail>(document)
    // Project onto the decoded view only. The original rows below retain their
    // exact keys for strict idle admission and legacy history writes.
    val cards = document.jsonObject["readonly_displays"] as? JsonObject
    val detail = if (cards == null || decoded.session_id != expectedSession) decoded else
        decoded.copy(messages = decoded.messages.map { row ->
            val card = row.message_ref?.let { cards[it] as? JsonObject }
            if (card != null && row.role == "assistant" && !row.message_id.isNullOrBlank() &&
                card["message_id"] == JsonPrimitive(row.message_id) && row.readonly_display == null)
                row.copy(readonly_display = card["readonly_display"])
            else row
        })
    val rows = document.jsonObject["messages"]?.jsonArray ?: return detail
    var plain = true
    for (index in rows.indices) {
        val row = detail.messages[index]
        val keys = rows[index].jsonObject.keys
        when {
            row.task_result_id != null -> if (!taskFields.containsAll(keys)) return detail
            row.automation_event_id != null -> if (!automationFields.containsAll(keys)) return detail
            row.role == "user" -> if (!userFields.containsAll(keys)) plain = false
            row.role == "assistant" -> if (!answerFields.containsAll(keys)) plain = false
            else -> plain = false
        }
    }
    detail.idleFields = if (plain) IdleFields.PLAIN else IdleFields.EVENTS_ONLY
    // Only keep the original JSON for plain histories with undated rows.
    // Projection loses field presence, provider IDs and memory IDs.
    if (plain && rows.any { "created_at" !in it.jsonObject }) detail.legacyWire = rows
    return detail
}
