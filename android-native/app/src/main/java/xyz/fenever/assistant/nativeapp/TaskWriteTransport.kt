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
    data class Result(val code: Int, val text: String, val cacheControl: String? = null,
                      val usageOwner: String? = null) {
        // Avoid accidental debug stringification of one-shot private response bodies.
        override fun toString() = "TaskWriteTransport.Result(code=$code)"
    }

    private val client = baseClient.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false).build()

    fun exchange(path: String, body: String?, server: String, token: String,
                 current: () -> Boolean): Result =
        exchangeMethod(path, body, server, token, "POST", current)

    fun exchangeMethod(path: String, body: String?, server: String, token: String,
                       method: String, current: () -> Boolean): Result =
        exchangeBound(path, body, server, token, method, null, null, null, current)

    /** Device context verifies the captured authenticated owner on the server.
     * A bare header is not identity: the server compares it to the verified token.
     * Ordinary message/task calls preserve their exact legacy wire shape. */
    fun exchangeExpectedOwner(path: String, body: String?, server: String, token: String,
                              method: String, expectedOwner: String, deviceId: String? = null,
                              maxResponseBytes: Long? = null, current: () -> Boolean): Result {
        require(expectedOwner.isNotBlank() && expectedOwner.all { it.code in 0x21..0x7e })
        require(deviceId == null || (method == "DELETE" && xyz.fenever.assistant.core.DeviceContextPayload.validDeviceId(deviceId)))
        require(maxResponseBytes == null || maxResponseBytes in 1..(1024L * 1024L))
        return exchangeBound(path, body, server, token, method, expectedOwner, deviceId, maxResponseBytes, current)
    }

    private fun exchangeBound(path: String, body: String?, server: String, token: String,
                              method: String, expectedOwner: String?, deviceId: String?, maxResponseBytes: Long?, current: () -> Boolean): Result {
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
            .apply {
                if (expectedOwner != null) header("X-Fenver-Expected-Owner", expectedOwner)
                if (expectedOwner != null && (path == "/v1/me/usage" ||
                        path.startsWith("/v1/me/usage?day=") || path == "/v1/session-archive"))
                    header("Cache-Control", "no-store")
                if (deviceId != null) header("X-Fenver-Device-Id", deviceId)
            }
            .method(method, if (method == "GET") null else oneShot).build()
        ensureCurrent()
        return client.newCall(req).execute().use { response ->
            val responseBody = response.body
            if (maxResponseBytes != null && responseBody != null &&
                (responseBody.contentLength() > maxResponseBytes || responseBody.source().request(maxResponseBytes + 1)))
                throw IllegalStateException("响应超过上限")
            val text = responseBody?.string().orEmpty()
            ensureCurrent()
            val cacheControl = if (expectedOwner != null) response.headers("Cache-Control")
                .takeIf { it.isNotEmpty() }?.joinToString(", ") else null
            val usageOwner = if (expectedOwner != null && (path == "/v1/me/usage" ||
                    path.startsWith("/v1/me/usage?day=")))
                response.headers("X-Fenver-Usage-Owner").singleOrNull() else null
            Result(response.code, text, cacheControl, usageOwner)
        }
    }
}
