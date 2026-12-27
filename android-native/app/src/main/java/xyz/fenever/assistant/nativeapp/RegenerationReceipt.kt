package xyz.fenever.assistant.nativeapp

import okhttp3.Response
import kotlinx.serialization.json.JsonPrimitive

/** Kept outside JSON. A cache hit, redirect, repeated header or non-session GET
 * cannot advertise a paid operation. */
internal class HistoryHeaders(val revision: String?, val retrySession: String?,
                              val replacementSession: String? = null, val editSession: String? = null,
                              val currentChatSession: String? = null)

internal fun Response.historyHeaders(): HistoryHeaders {
    val revision = historyRevision()
    val sid = request.url.pathSegments.last()
    val authorizedSession = revision != null && request.method == "GET" && cacheResponse == null &&
        request.url.encodedPath == "/v1/sessions/$sid" && request.url.query == null &&
        RegenerationIntent.canonicalUuid(sid) &&
        request.headers("Authorization").singleOrNull()?.let { it.startsWith("Bearer ") && it.drop(7).isNotBlank() } == true
    val retry = authorizedSession && headers("X-Fenver-Regeneration-Stream").singleOrNull() == "plain-text-v1"
    val replace = authorizedSession && headers("X-Fenver-Answer-Replacement-Stream").singleOrNull() == ANSWER_REPLACEMENT_VERSION
    val edit = authorizedSession && headers("X-Fenver-User-Edit-Stream").singleOrNull() == USER_EDIT_VERSION
    val currentChat = authorizedSession && headers("X-Fenver-Current-Chat-Text-Stream").singleOrNull() == CURRENT_CHAT_VERSION
    return HistoryHeaders(revision, sid.takeIf { retry }, sid.takeIf { replace }, sid.takeIf { edit }, sid.takeIf { currentChat })
}

/** Only use with a successfully projected canonical history. Projection checks
 * the owner/session-bound task and automation receipt IDs before publication. */
internal fun SessionDetail.retryRef(): String? =
    RegenerationOfferPolicy.retryRef(session_id, retrySession, historyRevision,
        messages.map { row ->
            RegenerationOfferRow(row.role, row.content, row.message_ref, row.message_id,
                sourceProviderId = (row.source_provider_id as? JsonPrimitive)?.takeIf { it.isString }?.content,
                hasUnsupportedMetadata = row.reply_to != null || row.reply_user_ref != null ||
                    row.attachments != null || row.upload_ids != null,
                taskResultId = row.task_result_id, automationId = row.automation_id,
                automationEventId = row.automation_event_id)
        })
