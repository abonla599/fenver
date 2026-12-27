package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.longOrNull
import okhttp3.ConnectionPool
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.Closeable
import java.util.concurrent.TimeUnit

/** Dedicated versioned transport. It cannot be activated by a normal send or
 * fallback. Callers must opt in after capability + canonical GET validation.
 * All blocking methods (open/read/cancel) are intended for Dispatchers.IO. */
internal class RegenerationApi(base: OkHttpClient) {
    private val transport = RegenerationTransport(base)

    fun prepare(sessionId: String, grant: HistoryRevision.RetryPermit, scope: MessageScope,
                selected: () -> Boolean): RegenerationCall {
        val userMessageRef = grant.ref
        // Validate IDs before consuming a one-use history grant. No optimistic
        // local token, different owner's permit, or stale projection is usable.
        require(RegenerationIntent.canonicalUuid(sessionId) &&
                RegenerationIntent.canonicalUuid(userMessageRef))
        check(scope.current() && selected())
        val revision = grant.permit.take(scope, sessionId)
        return RegenerationCall(transport, RegenerationIntent(sessionId, userMessageRef, revision),
            scope.server, scope.owner, scope.token) { scope.current() && selected() }
    }
}

/** Fixed-origin, fixed-credential one-shot HTTP exchange, no renewal, redirects,
 * retries or body replay. Scope is rechecked at the network boundary. */
internal class RegenerationTransport(base: OkHttpClient) {
    private class ScopeGuard(val current: () -> Boolean)
    private val client = base.newBuilder()
        .connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS))
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .addNetworkInterceptor { chain ->
            if (chain.request().tag(ScopeGuard::class.java)?.current?.invoke() != true)
                throw TaskWriteScopeChanged()
            chain.proceed(chain.request())
        }.build()

    fun exchange(wire: RegenerationIntent.Request, origin: String, owner: String, token: String,
                 current: () -> Boolean, track: (okhttp3.Call) -> Unit = {}): Response {
        if (!current() || token.isBlank()) throw TaskWriteScopeChanged()
        require(owner.isNotBlank() && owner.all { it.code in 0x21..0x7e })
        val bytes = wire.body.toRequestBody("application/json".toMediaType())
        val oneShot = object : okhttp3.RequestBody() {
            override fun contentType() = bytes.contentType()
            override fun contentLength() = bytes.contentLength()
            override fun writeTo(sink: okio.BufferedSink) = bytes.writeTo(sink)
            override fun isOneShot() = true
        }
        val request = Request.Builder().url(origin.trimEnd('/') + wire.path)
            .header("Authorization", "Bearer $token")
            .header("X-Fenver-Expected-Owner", owner)
            .header("Cache-Control", "no-store")
            .apply {
                wire.lastEventId?.let { header("Last-Event-ID", it) }
                if (!wire.path.endsWith("/cancel")) header("Accept", "text/event-stream")
            }
            .tag(ScopeGuard::class.java, ScopeGuard(current))
            .post(oneShot).build()
        if (!current()) throw TaskWriteScopeChanged()
        val response = client.newCall(request).also(track).execute()
        if (!current()) {
            response.close()
            throw TaskWriteScopeChanged()
        }
        return response
    }
}

/** An exact operation + captured account scope cannot be retargeted later.
 * No methods adopt live preferences. Non-2xx means stop/reconcile (including
 * 404 feature unavailable, 409 conflict, 410 expired), never ordinary send. */
internal class RegenerationCall(
    private val transport: RegenerationTransport,
    private val intent: RegenerationIntent,
    private val server: String,
    private val owner: String,
    private val token: String,
    private val selected: () -> Boolean,
) {
    @Volatile private var retired = false
    @Volatile private var reader: okhttp3.Call? = null
    private fun current() = !retired && selected()

    // Local disposal is never a server cancellation acknowledgement.
    fun retire() {
        retired = true
        reader?.cancel()
    }

    fun open(): RegenerationStream = open(intent.start())
    fun resume(): RegenerationStream = open(intent.resume())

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
            throw ApiException(code, "重生成状态未确认，请刷新会话。")
        }
        return response
    }

    private fun open(wire: RegenerationIntent.Request): RegenerationStream {
        try {
            val response = exchange(wire)
            if (response.body?.contentType()?.let { it.type == "text" && it.subtype == "event-stream" } != true) {
                response.close()
                intent.seal()
                throw StreamNeedHistoryException("重生成接口不可用，请刷新会话。")
            }
            return RegenerationStream(response, intent, wire, ::current)
        } catch (e: Throwable) {
            intent.release(wire)
            throw e
        }
    }

    /** UI observes progress but only a later canonical GET supplies stored rows. */
    suspend fun readTerminal(onStart: suspend () -> Unit): String = open().use { stream ->
        var terminal: String? = null
        while (terminal == null) {
            val frame = stream.nextFrame() ?: throw StreamNeedHistoryException("重试结果未确认。")
            when ((frame["type"] as JsonPrimitive).content) {
                "start" -> onStart()
                "error" -> throw StreamNeedHistoryException("重试失败，请核对会话。")
                "done" -> terminal = (frame["status"] as JsonPrimitive).content
            }
        }
        terminal
    }

    fun cancel() {
        val wire = intent.cancel()
        exchange(wire).use { response ->
            // Bound the acknowledgement and validate its run identity. Never
            // synthesize a terminal assistant row from this control response.
            val body = response.body ?: invalidCancel()
            if (body.contentLength() > 8192 || body.source().request(8193)) invalidCancel()
            val ack = strictPrivateObject(Json, body.string(), 8192) ?: invalidCancel()
            fun text(key: String) = (ack[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
            if (!current() || !intent.acceptCancelAck(text("status"), text("run_id")))
                invalidCancel()
        }
    }

    private fun invalidCancel(): Nothing {
        intent.seal()
        throw StreamNeedHistoryException("重生成停止状态未确认，请刷新会话。")
    }
}

/** Read one complete, identity-verified event at a time. On IO interruption
 * caller may close and explicitly resume with the last accepted cursor. No
 * malformed/mismatched frames enter UI; EOF without terminal is inconclusive. */
internal class RegenerationStream(
    private val response: Response,
    private val intent: RegenerationIntent,
    private val wire: RegenerationIntent.Request,
    private val current: () -> Boolean,
) : Closeable {
    private val source = checkNotNull(response.body).source()
    private var finished = false

    private fun fail(): Nothing {
        intent.seal()
        close()
        throw StreamNeedHistoryException("重生成的运行身份未确认，请刷新会话。")
    }

    fun nextFrame(): JsonObject? {
        if (finished) return null
        var id: String? = null
        var data: String? = null
        while (true) {
            if (!current()) fail()
            if (source.exhausted()) {
                if (id != null || data != null) fail() // partial frame
                return null
            }
            val line = source.readUtf8LineStrict(512L * 1024L)
            if (line.isEmpty()) {
                if (data == null) {
                    if (id != null) fail()
                    continue
                }
                val payload = data
                val frame = strictPrivateObject(Json, payload, 512 * 1024) ?: fail()
                fun string(key: String): String? = (frame[key] as? JsonPrimitive)
                    ?.takeIf { it.isString }?.content
                val type = string("type") ?: fail()
                for (key in listOf("user_message_ref", "message_id", "status")) {
                    if (key in frame && string(key) == null) fail()
                }
                val seq = (frame["seq"] as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull
                if (!current()) fail()
                val accepted = try {
                    intent.accept(wire, id, type, string("run_id"), seq, string("user_message_ref"),
                        string("message_id"), string("status"))
                } catch (_: IllegalStateException) { fail() }
                if (accepted) {
                    finished = type == "done" || type == "error"
                    return frame
                }
                id = null; data = null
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
