package xyz.fenever.assistant.nativeapp.ui

import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.UUID
import xyz.fenever.assistant.nativeapp.StoredMessage
import xyz.fenever.assistant.nativeapp.ScheduledAutomationTarget

/** The result identity is an additive server-owned field, never an authored client
 * message. Its deterministic server receipt ref binds the row to this exact
 * authenticated owner/session. The GET's original authority is checked by the host. */
internal data class TaskResultScope(val owner: String, val sessionId: String) {
    fun expectedRef(taskId: String): String? {
        if (owner.isBlank() || sessionId.isBlank() || !canonicalTaskId(taskId)) return null
        return scopedRef(listOf("fenver-task-result", owner, sessionId, taskId))
    }

    fun expectedAutomationRef(automationId: String, eventId: String): String? {
        if (owner.isBlank() || sessionId.isBlank() || automationId == eventId ||
            !canonicalAutomationId(automationId) || !canonicalAutomationId(eventId)) return null
        // The server's durable event identity is scoped to the canonical owner/session;
        // automation ID and event ID are independently valid v5 protocol identifiers.
        return scopedRef(listOf("fenver-automation", owner, sessionId, eventId))
    }

    /** Only the actual creation receipt gets a detail button. A periodic run,
     * model text describing a success, or a replaced local row is not one. */
    fun confirmedAutomationTarget(row: UiMsg): ScheduledAutomationTarget? {
        val automation = row.automationId ?: return null
        val event = row.automationEventId ?: return null
        val ref = expectedAutomationRef(automation, event) ?: return null
        if (event != scopedRef(listOf("automation-confirmed", automation)) ||
            row.role != "assistant" || row.transient || row.content.isBlank() ||
            row.taskResultId != null || row.replyTo != null || row.replyUserRef != null ||
            row.messageRef != ref || row.messageId != ref) return null
        return ScheduledAutomationTarget(automation, sessionId)
    }

    private fun scopedRef(parts: List<String>): String {
        // Server protocol: uuid5(NAMESPACE_URL, json.dumps(parts, ensure_ascii=False)).
        val namespace = UUID.fromString("6ba7b811-9dad-11d1-80b4-00c04fd430c8")
        val namespaceBytes = ByteBuffer.allocate(16).putLong(namespace.mostSignificantBits)
            .putLong(namespace.leastSignificantBits).array()
        val name = parts.joinToString(", ", "[", "]") { pythonJsonString(it) }
        val digest = MessageDigest.getInstance("SHA-1").apply {
            update(namespaceBytes)
            update(name.toByteArray(Charsets.UTF_8))
        }.digest()
        digest[6] = ((digest[6].toInt() and 0x0f) or 0x50).toByte()
        digest[8] = ((digest[8].toInt() and 0x3f) or 0x80).toByte()
        val bytes = ByteBuffer.wrap(digest)
        return UUID(bytes.long, bytes.long).toString()
    }
}

private fun canonicalTaskId(raw: String): Boolean {
    val id = runCatching { UUID.fromString(raw) }.getOrNull() ?: return false
    return id.toString() == raw && id.version() == 4 && id.variant() == 2
}

private fun canonicalAutomationId(raw: String): Boolean {
    val id = runCatching { UUID.fromString(raw) }.getOrNull() ?: return false
    return id.toString() == raw && id.version() == 5 && id.variant() == 2
}

// The receipt algorithm uses Python's default JSON separators and unescaped
// Unicode, not an arbitrary serialization of the name. Control escaping matches
// ensure_ascii=False; there is no lookup of credentials or network input here.
private fun pythonJsonString(s: String): String = buildString {
    append('"')
    for (ch in s) when (ch) {
        '"' -> append("\\\"")
        '\\' -> append("\\\\")
        '\b' -> append("\\b")
        '\u000c' -> append("\\f")
        '\n' -> append("\\n")
        '\r' -> append("\\r")
        '\t' -> append("\\t")
        else -> if (ch.code < 32) {
            append("\\u")
            append(ch.code.toString(16).padStart(4, '0'))
        } else append(ch)
    }
    append('"')
}

/** A marker must validate even on an authoritative reload. A task result
 * cannot alias an existing result, ordinary message ID, or message reference. */
internal fun validTaskResultRows(stored: List<StoredMessage>, scope: TaskResultScope?): Boolean {
    val results = stored.filter { it.task_result_id != null }
    if (results.isEmpty()) return true
    if (scope == null) return false
    val ids = HashSet<String>()
    val messageIds = stored.mapNotNull { it.message_id }.groupingBy { it }.eachCount()
    val refs = stored.mapNotNull { it.message_ref }.groupingBy { it }.eachCount()
    return results.all { row ->
        val taskId = row.task_result_id ?: return@all false
        val ref = scope.expectedRef(taskId) ?: return@all false
        ids.add(taskId) && row.role == "assistant" && row.content.isNotBlank() &&
            row.reply_to == null && row.reply_user_ref == null &&
            row.message_id == ref && row.message_ref == ref &&
            messageIds[ref] == 1 && refs[ref] == 1
    }
}


/** Ordinary history cannot author scheduled-action notices. A server result may
 * be either one task receipt or one scheduled event, never both. Distinct events
 * of the same confirmed automation may append independently. */
internal fun validAutomationRows(stored: List<StoredMessage>, scope: TaskResultScope?): Boolean {
    val notices = stored.filter { it.automation_id != null || it.automation_event_id != null }
    if (notices.isEmpty()) return true
    if (scope == null) return false
    val events = HashSet<String>()
    val messageIds = stored.mapNotNull { it.message_id }.groupingBy { it }.eachCount()
    val refs = stored.mapNotNull { it.message_ref }.groupingBy { it }.eachCount()
    return notices.all { row ->
        val aid = row.automation_id ?: return@all false
        val event = row.automation_event_id ?: return@all false
        val ref = scope.expectedAutomationRef(aid, event) ?: return@all false
        events.add(event) && row.task_result_id == null &&
            row.role == "assistant" && row.content.isNotBlank() &&
            row.reply_to == null && row.reply_user_ref == null &&
            row.message_id == ref && row.message_ref == ref &&
            messageIds[ref] == 1 && refs[ref] == 1
    }
}
