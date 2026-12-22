package xyz.fenever.assistant.nativeapp

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response

/** A single stream-open request. The caller, never OkHttp, decides whether a
 * second cursor-bearing request is safe. The supplied credential and origin
 * are immutable; no global preferences or reauth callbacks here. */
internal class ScopedStreamTransport(baseClient: OkHttpClient) {
    private val client = baseClient.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false).build()

    fun open(payload: String, lastEventId: String?, origin: String, token: String,
             current: () -> Boolean): Response {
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
            .apply { if (lastEventId != null) header("Last-Event-ID", lastEventId) }.build()
        if (!current()) throw TaskWriteScopeChanged()
        return client.newCall(request).execute()
    }
}
