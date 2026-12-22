package xyz.fenever.assistant.nativeapp

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

/** A response is usable only for the still-current captured task identity. */
internal class TaskWriteScopeChanged : IllegalStateException()

/**
 * Synchronous transport for one task mutation, called on IO by Api. No generic
 * reauth or redirect may adopt another identity or repeat a possibly accepted
 * operation. This class is independent of Android preferences and UI so local JVM
 * tests can exercise the real OkHttp transport.
 */
internal class TaskWriteTransport(baseClient: OkHttpClient) {
    data class Result(val code: Int, val text: String)

    private val client = baseClient.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false).build()

    fun exchange(path: String, body: String?, server: String, token: String,
                 current: () -> Boolean): Result =
        exchangeMethod(path, body, server, token, "POST", current)

    fun exchangeMethod(path: String, body: String?, server: String, token: String,
                       method: String, current: () -> Boolean): Result {
        fun ensureCurrent() {
            if (!current()) throw TaskWriteScopeChanged()
        }
        ensureCurrent()
        val payload = body?.toRequestBody("application/json".toMediaType()) ?: "".toRequestBody(null)
        // Also block HTTP follow-up replays (for example 503 Retry-After: 0).
        val oneShot = object : okhttp3.RequestBody() {
            override fun contentType() = payload.contentType()
            override fun contentLength() = payload.contentLength()
            override fun writeTo(sink: okio.BufferedSink) = payload.writeTo(sink)
            override fun isOneShot() = true
        }
        val req = Request.Builder().url(server.trimEnd('/') + path)
            .header("Authorization", "Bearer " + token)
            .method(method, if (method == "GET") null else oneShot).build()
        ensureCurrent()
        return client.newCall(req).execute().use { response ->
            val text = response.body?.string().orEmpty()
            ensureCurrent()
            Result(response.code, text)
        }
    }
}
