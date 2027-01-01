package xyz.fenever.assistant.nativeapp

import java.net.URLEncoder
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject

/**
 * Session wire protocol. The renewable catalogue/export calls retain exactly
 * the caller's identity; message reads/writes/predictions keep the distinct
 * fixed one-shot MessageScope. This class never reads preferences, resolves
 * credentials, follows redirects, renews, retries, or holds an owner itself.
 * Api supplies the existing transports; only the wire paths/DTOs live here.
 */
internal class SessionApi(
    private val json: Json,
    private val call: suspend (String, String, RenewalIdentity?) -> String,
    private val messageRequest: suspend (String, String?, String, MessageScope) -> String,
) {
    private fun enc(value: String) = URLEncoder.encode(value, "UTF-8")

    suspend fun listSessions(identity: RenewalIdentity?): List<SessionSummary> =
        json.decodeFromString<SessionsList>(call("/v1/sessions", "GET", identity)).sessions

    // Read-only request with a private body and the exact fixed account scope.
    suspend fun searchSessionContent(query: String, scope: MessageScope): SessionSearchReply {
        require(query.isNotBlank() && query.length <= 128)
        val body = buildJsonObject { put("query", JsonPrimitive(query.trim())) }.toString()
        val reply = json.decodeFromString<SessionSearchReply>(
            messageRequest("/v1/session-search", body, "POST", scope))
        require(reply.sessions.size <= 50 && reply.sessions.all { it.session_id.isNotBlank() }
            && reply.sessions.map { it.session_id }.distinct().size == reply.sessions.size)
        return reply
    }

    suspend fun createSession(model: String?, identity: RenewalIdentity): SessionDetail =
        json.decodeFromString(call("/v1/sessions" + (if (model.isNullOrEmpty()) ""
            else "?model=" + enc(model)), "POST", identity))

    suspend fun getSession(id: String, identity: RenewalIdentity): SessionDetail =
        json.decodeFromString(call("/v1/sessions/" + enc(id), "GET", identity))

    suspend fun getMessageMetadata(id: String, scope: MessageScope): SessionDetail =
        json.decodeFromString(messageRequest("/v1/sessions/" + enc(id), null, "GET", scope))

    // Explicit opt-in only. Scoped one-shot transport avoids reauth/replay of a possibly billed request.
    suspend fun followUpSuggestions(sessionId: String, messageRef: String,
                                    localHour: Int, scope: MessageScope): FollowUpReply {
        require(sessionId.isNotBlank() && messageRef.isNotBlank())
        val body = buildJsonObject {
            put("session_id", JsonPrimitive(sessionId))
            put("message_ref", JsonPrimitive(messageRef))
            put("local_hour", JsonPrimitive(localHour.coerceIn(0, 23)))
        }.toString()
        return json.decodeFromString(messageRequest("/v1/chat/suggestions", body, "POST", scope))
    }

    suspend fun reactToMessage(id: String, ref: String, emoji: String?,
                               scope: MessageScope): MessageReaction {
        require(ref.isNotBlank() && (emoji == null || emoji in MESSAGE_REACTIONS))
        val body = buildJsonObject { put("emoji", emoji?.let { JsonPrimitive(it) } ?: JsonNull) }.toString()
        return json.decodeFromString(messageRequest(
            "/v1/sessions/" + enc(id) + "/messages/" + enc(ref) + "/reaction", body, "PUT", scope))
    }

    suspend fun deleteSession(id: String, scope: MessageScope) {
        messageRequest("/v1/sessions/" + enc(id), null, "DELETE", scope)
    }
    suspend fun replaceMessages(id: String, messages: List<StoredMessage>, scope: MessageScope) {
        val revision = scope.consumeHistoryRevision(id)
        require(revision.matches(Regex("[0-9a-f]{64}")))
        val arr = JsonArray(messages.map { m ->
            buildJsonObject {
                put("role", JsonPrimitive(m.role))
                put("content", JsonPrimitive(m.content))
                m.message_id?.let { put("message_id", JsonPrimitive(it)) }
                m.message_ref?.let { put("message_ref", JsonPrimitive(it)) }
                m.model?.let { put("model", JsonPrimitive(it)) }
                // 整份历史回写是 PUT 全量替换：这一句不带 trace，服务端落好的过程留痕
                // 就在每一次保存之后被抹平（v0.29.0 落盘回放的命门）。空数组不发——
                // 发出去等于用「没有过程」覆盖掉服务端那一份紧凑 trace。
                m.trace?.let { if (it.isNotEmpty()) put("trace", JsonArray(it)) }
            }
        })
        val path = "/v1/sessions/" + enc(id) + "/messages"
        val body = buildJsonObject {
            put("messages", arr)
            put("base_revision", JsonPrimitive(revision))
        }.toString()
        val ack = json.parseToJsonElement(messageRequest(path, body, "PUT", scope)) as? kotlinx.serialization.json.JsonObject
        check(ack != null && ack["status"] == JsonPrimitive("updated") &&
            ack["count"] == JsonPrimitive(messages.size)) { "历史写入未确认" }
    }
    /* 导出：换一张一次性下载票据。T2.4 起原生不再把票据交给外部浏览器——
       签回的 path 过 ExportName.isTicketPath 门后直接进 DownloadManager 兑换
       （正常链路），或走 Api.fetchTicketBytes 自取字节（≤28 拒权的私有目录兜底）。 */
    suspend fun exportTicket(id: String, identity: RenewalIdentity): ExportTicket =
        json.decodeFromString(call("/v1/sessions/" + enc(id) + "/export-ticket", "POST", identity))

    suspend fun getSessionForExport(id: String, identity: RenewalIdentity): SessionDetail =
        getSession(id, identity)
}
