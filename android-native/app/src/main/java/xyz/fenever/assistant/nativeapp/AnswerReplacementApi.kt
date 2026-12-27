package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.longOrNull
import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.Closeable
import java.util.concurrent.TimeUnit

/** Opt-in plain replacement and user-edit streams. Each version has its own
 * authenticated eligibility and grant; neither is a fallback for the other. */
internal class AnswerReplacementApi(base: OkHttpClient) {
    private val transport = RegenerationTransport(base)
    private val eligibility = AnswerReplacementEligibilityTransport(base)

    suspend fun readEligibility(detail: SessionDetail, scope: MessageScope,
                                selected: () -> Boolean, edit: Boolean = false): AnswerReplacementEligibility? {
        val sid = detail.session_id
        val revision = detail.historyRevision ?: return null
        val exact = (if (edit) detail.editSession else detail.replacementSession) == sid
        val fresh = detail.currentChatSession == sid
        if ((!exact && !fresh) || !RegenerationIntent.canonicalUuid(sid) ||
            !revision.matches(Regex("[0-9a-f]{64}"))) return null
        val result = withContext(Dispatchers.IO) {
            fun read(freshContext: Boolean) = eligibility.read(sid, revision, scope.server, scope.owner,
                scope.token, edit = edit, fresh = freshContext) { scope.current() && selected() }
            // Fresh is a separate advertised, read-only offer, never fallback
            // after an ambiguous error or a paid attempt.
            if (exact) {
                val exactReceipt = read(false)
                if (fresh && exactReceipt?.eligible == false) read(true) else exactReceipt
            } else read(true)
        }
        if (!scope.current() || !selected()) throw TaskWriteScopeChanged()
        return result
    }

    /** The same one-use HistoryRevision grant also excludes concurrent v1
     * retry and manual history mutation; no code manufactures a grant here. */
    fun prepare(sessionId: String, grant: HistoryRevision.ReplacementPermit, scope: MessageScope,
                selected: () -> Boolean, editedContent: String? = null): AnswerReplacementCall {
        require(RegenerationIntent.canonicalUuid(sessionId) &&
            RegenerationIntent.canonicalUuid(grant.userRef) &&
            RegenerationIntent.canonicalUuid(grant.assistantRef) && grant.userRef != grant.assistantRef)
        check(scope.current() && selected())
        require(grant.version == replacementVersion(editedContent != null, grant.contextPolicy != null))
        require(grant.contextPolicy == null || grant.contextPolicy == CURRENT_CHAT_POLICY)
        val revision = grant.permit.take(scope, sessionId)
        return AnswerReplacementCall(transport,
            AnswerReplacementIntent(sessionId, grant.userRef, grant.assistantRef, revision,
                editedContent = editedContent, contextPolicy = grant.contextPolicy),
            scope.server, scope.owner, scope.token) { scope.current() && selected() }
    }
}

/** New read-only endpoint, not a generic GET or ordinary send fallback. */
internal class AnswerReplacementEligibilityTransport(base: OkHttpClient) {
    private class ScopeGuard(val current: () -> Boolean)
    private val client = base.newBuilder()
        .connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS))
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .addNetworkInterceptor { chain ->
            if (chain.request().tag(ScopeGuard::class.java)?.current?.invoke() != true)
                throw TaskWriteScopeChanged()
            chain.proceed(chain.request())
        }.build()

    fun read(sid: String, revision: String, origin: String, owner: String, token: String,
             edit: Boolean = false, fresh: Boolean = false, current: () -> Boolean): AnswerReplacementEligibility? {
        require(RegenerationIntent.canonicalUuid(sid) && revision.matches(Regex("[0-9a-f]{64}")))
        require(owner.isNotBlank() && owner.all { it.code in 0x21..0x7e })
        if (!current() || token.isBlank()) throw TaskWriteScopeChanged()
        val version = replacementVersion(edit, fresh)
        val path = "/v1/sessions/$sid/regeneration/$version/eligibility?base_revision=$revision"
        val request = Request.Builder().url(origin.trimEnd('/') + path)
            .header("Authorization", "Bearer $token")
            .header("X-Fenver-Expected-Owner", owner)
            .header("Cache-Control", "no-store")
            .header("Accept", "application/json")
            .tag(ScopeGuard::class.java, ScopeGuard(current)).get().build()
        if (!current()) throw TaskWriteScopeChanged()
        return client.newCall(request).execute().use { response ->
            if (!current()) throw TaskWriteScopeChanged()
            if (response.code == 404) return@use null
            if (response.code != 200) throw ApiException(response.code, "回答重生成资格未确认，请刷新会话。")
            val body = response.body ?: return@use null
            if (response.priorResponse != null || response.cacheResponse != null ||
                response.headers("Cache-Control").singleOrNull()?.trim()?.equals("no-store", true) != true ||
                body.contentType()?.let { it.type == "application" && it.subtype == "json" } != true ||
                body.contentLength() > 8192 || body.source().request(8193)) return@use null
            val parsed = strictPrivateObject(Json, body.string(), 8192) ?: return@use null
            if (!current()) throw TaskWriteScopeChanged()
            parseAnswerReplacementEligibility(sid, revision, parsed, version)
        }
    }
}

internal fun parseAnswerReplacementEligibility(sid: String, revision: String,
                                               frame: JsonObject, expectedVersion: String = ANSWER_REPLACEMENT_VERSION): AnswerReplacementEligibility? {
    fun string(key: String) = (frame[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
    val eligible = (frame["eligible"] as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull
    val keys = setOf("version", "eligible", "base_revision") +
        (if (eligible == true) setOf("user_message_ref", "assistant_message_ref") else emptySet()) +
        (if (isCurrentChatVersion(expectedVersion)) setOf("context_policy") else emptySet())
    if (frame.keys != keys) return null
    return AnswerReplacementEligibility.checked(sid, revision, string("version"), eligible,
        string("base_revision"), string("user_message_ref"), string("assistant_message_ref"),
        expectedVersion, string("context_policy"))
}

/** Fixed captured owner/origin/token and immutable v2 body. No ordinary
 * fallback, history PUT, or implicit retry. Locally retiring is not stopping
 * the server. Unknown outcomes require a fresh authoritative GET. */
internal class AnswerReplacementCall(
    private val transport: RegenerationTransport,
    private val intent: AnswerReplacementIntent,
    private val server: String,
    private val owner: String,
    private val token: String,
    private val selected: () -> Boolean,
) {
    val target get() = intent.target
    val editedContent get() = intent.editedContent
    @Volatile private var retired = false
    @Volatile private var reader: okhttp3.Call? = null
    private fun current() = !retired && selected()

    fun retire() {
        retired = true
        intent.seal()
        reader?.cancel()
    }

    private fun exchange(wire: RegenerationIntent.Request): Response {
        if (!current()) {
            intent.seal()
            throw ApiException(409, "账号或服务器已变化，请刷新会话。")
        }
        val response = try {
            transport.exchange(wire, server, owner, token, ::current) { call ->
                if (!wire.path.endsWith("/cancel")) reader = call
                if (!current()) call.cancel()
            }
        } catch (_: TaskWriteScopeChanged) {
            intent.seal()
            throw ApiException(409, "账号或服务器已变化，请刷新会话。")
        }
        if (!intent.acceptHttpStatus(response.code)) {
            val code = response.code
            response.close()
            throw ApiException(code, "回答重生成状态未确认，请刷新会话。")
        }
        if (response.priorResponse != null || response.cacheResponse != null ||
            response.headers("Cache-Control").singleOrNull()?.trim()?.equals("no-store", true) != true) {
            response.close()
            intent.seal()
            throw StreamNeedHistoryException("回答重生成结果未确认，请刷新会话。")
        }
        return response
    }

    private fun open(wire: RegenerationIntent.Request): AnswerReplacementStream {
        try {
            val response = exchange(wire)
            if (response.body?.contentType()?.let { it.type == "text" && it.subtype == "event-stream" } != true) {
                response.close()
                intent.seal()
                throw StreamNeedHistoryException("回答重生成接口不可用，请刷新会话。")
            }
            return AnswerReplacementStream(response, intent, wire, ::current)
        } catch (e: Throwable) {
            intent.release(wire)
            throw e
        }
    }

    /** These are separate explicit operations. A lost initial response is
     * never converted into another start. Resume requires accepted cursor. */
    fun open(): AnswerReplacementStream = open(intent.start())
    fun resume(): AnswerReplacementStream = open(intent.resume())

    suspend fun readTerminal(onStart: suspend () -> Unit): AnswerReplacementIntent.Terminal =
        readTerminalFrom(open(), onStart)

    suspend fun readResumedTerminal(onStart: suspend () -> Unit): AnswerReplacementIntent.Terminal =
        readTerminalFrom(resume(), onStart)

    private suspend fun readTerminalFrom(stream: AnswerReplacementStream,
                                         onStart: suspend () -> Unit): AnswerReplacementIntent.Terminal =
        stream.use {
            while (current()) {
                val frame = it.nextFrame() ?: throw StreamNeedHistoryException("回答重生成结果未确认。")
                if (frame.type == "start") onStart()
                intent.outcome()?.let { done -> return@use done }
            }
            throw StreamNeedHistoryException("回答重生成结果未确认。")
        }

    // Acknowledgement is not a completed/cancelled terminal or evidence of
    // transcript mutation; do not publish any partial text.
    fun cancel() {
        val wire = intent.cancel()
        exchange(wire).use { response ->
            val body = response.body ?: invalidCancel()
            if (body.contentLength() > 8192 || body.source().request(8193)) invalidCancel()
            val ack = strictPrivateObject(Json, body.string(), 8192) ?: invalidCancel()
            fun text(key: String) = (ack[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
            if (!current() || ack.keys != setOf("status", "run_id") ||
                !intent.acceptCancelAck(text("status"), text("run_id"))) invalidCancel()
        }
    }

    private fun invalidCancel(): Nothing {
        intent.seal()
        throw StreamNeedHistoryException("回答重生成停止状态未确认，请刷新会话。")
    }
}

/** Convert actual JSON scalar types to the strict pure protocol state. No
 * string-to-number/boolean coercion and no advancing cursor on malformed text. */
internal fun parseAnswerReplacementFrame(id: String?, frame: JsonObject): AnswerReplacementIntent.Frame? {
    fun string(key: String): String? = (frame[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
    fun bool(key: String): Boolean? = (frame[key] as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull
    for (key in listOf("type", "run_id", "user_message_ref", "message_id", "status", "text", "full_text")) {
        if (key in frame && string(key) == null) return null
    }
    for (key in listOf("retryable", "resumable")) {
        if (key in frame && bool(key) == null) return null
    }
    // V2 is a plain-only exact versioned contract. No dynamic tool/trace
    // fields, or unrelated identifiers, can be accepted as a cursor.
    val type = string("type") ?: return null
    val fields = setOf("type", "run_id", "seq") + when (type) {
        "start" -> setOf("message_id", "model", "user_message_ref")
        "content" -> setOf("text")
        "cancelled" -> setOf("message_id", "full_text", "message")
        "done" -> setOf("message_id", "full_text", "model", "usage", "status", "resumable", "stopped_reason")
        "error" -> setOf("message", "status", "retryable", "resumable")
        else -> return null
    }
    if (!fields.containsAll(frame.keys)) return null
    if (type in setOf("start", "done") && string("model").isNullOrBlank()) return null
    val seq = (frame["seq"] as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull
    return AnswerReplacementIntent.Frame(type, string("run_id"), seq, id,
        string("user_message_ref"), string("message_id"), string("status"),
        string("text"), string("full_text"), bool("retryable"), bool("resumable"))
}

/** One bounded wire frame at a time; unlike ordinary streaming this has no
 * path to display or persist unconfirmed content. Explicit cursor resume
 * remains possible only after accepted frames and a transport interruption. */
internal class AnswerReplacementStream(
    private val response: Response,
    private val intent: AnswerReplacementIntent,
    private val wire: RegenerationIntent.Request,
    private val current: () -> Boolean,
) : Closeable {
    private val source = checkNotNull(response.body).source()
    private var finished = false

    private fun fail(): Nothing {
        intent.seal()
        close()
        throw StreamNeedHistoryException("回答重生成状态未确认，请刷新会话。")
    }

    fun nextFrame(): AnswerReplacementIntent.Frame? {
        if (finished) return null
        var id: String? = null
        var data: String? = null
        while (true) {
            if (!current()) fail()
            if (source.exhausted()) {
                if (id != null || data != null) fail()
                return null
            }
            val line = source.readUtf8LineStrict(512L * 1024L)
            if (line.isEmpty()) {
                if (data == null) {
                    if (id != null) fail()
                    continue
                }
                val frame = strictPrivateObject(Json, data, 512 * 1024) ?: fail()
                val typed = parseAnswerReplacementFrame(id, frame) ?: fail()
                if (!current()) fail()
                val accepted = try { intent.accept(wire, typed) }
                    catch (_: IllegalStateException) { fail() }
                if (accepted) {
                    finished = intent.outcome() != null
                    return typed
                }
                id = null
                data = null
            } else if (line.startsWith("id:")) {
                if (id != null) fail()
                id = line.substring(3).trim()
            } else if (line.startsWith("data:")) {
                if (data != null) fail()
                data = line.substring(5).trim()
            } else if (!line.startsWith(':')) fail()
        }
    }

    override fun close() {
        finished = true
        try { response.close() } finally { intent.release(wire) }
    }
}
