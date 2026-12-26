package xyz.fenever.assistant.nativeapp

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.ConnectionPool
import java.util.concurrent.TimeUnit
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException

/** A single stream-open request. The caller, never OkHttp, decides whether a
 * second cursor-bearing request is safe. The supplied credential and origin
 * are immutable; no global preferences or reauth callbacks here. */
internal class ScopedStreamTransport(baseClient: OkHttpClient) {
    private val client = baseClient.newBuilder()
        // Streaming opens are one-shot: do not consume a pooled socket whose
        // idle lifetime may have expired behind a gateway. Keep the active stream
        // alive, but retire its connection when idle. No automatic replay.
        .connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS))
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .addNetworkInterceptor { chain ->
            // The connection is established, but this request has not yet been
            // sent. Seal before writing any bytes; never classify an attempted
            // HTTP exchange as safely replayable just because no reply arrived.
            val attempt = chain.request().tag(StreamRequestAttempt::class.java)
            if (attempt != null && !attempt.enterNetwork()) throw IOException("Request retired before send")
            chain.proceed(chain.request())
        }.build()

    fun open(payload: String, lastEventId: String?, origin: String, token: String,
             current: () -> Boolean): Response = open(payload, lastEventId, origin, token, null, current)

    fun open(payload: String, lastEventId: String?, origin: String, token: String,
             attempt: StreamRequestAttempt?, current: () -> Boolean): Response {
        if (!current() || token.isEmpty()) throw TaskWriteScopeChanged()
        val bytes = payload.toRequestBody("application/json".toMediaType())
        val oneShot = object : okhttp3.RequestBody() {
            override fun contentType() = bytes.contentType()
            override fun contentLength() = bytes.contentLength()
            override fun writeTo(sink: okio.BufferedSink) = bytes.writeTo(sink)
            override fun isOneShot() = true
        }
        val request = Request.Builder().url(origin.trimEnd('/') + "/v1/chat/stream")
            .header("Authorization", "Bearer " + token).post(oneShot)
            .tag(StreamRequestAttempt::class.java, attempt)
            .apply { if (lastEventId != null) header("Last-Event-ID", lastEventId) }.build()
        if (!current()) throw TaskWriteScopeChanged()
        return client.newCall(request).execute()
    }
}
