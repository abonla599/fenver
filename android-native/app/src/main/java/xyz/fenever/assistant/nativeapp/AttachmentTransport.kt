package xyz.fenever.assistant.nativeapp

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody

internal class AttachmentScopeChanged : IllegalStateException()

/** Fixed origin, explicit immutable credential, one-shot multipart, no generic
 * auth recovery or redirect. Byte response is checked before publication. */
internal class AttachmentTransport(base: OkHttpClient) {
    data class Result(val code: Int, val bytes: ByteArray)
    private val client = base.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .authenticator(okhttp3.Authenticator.NONE).proxyAuthenticator(okhttp3.Authenticator.NONE)
        .build()
    fun exchange(path: String, body: RequestBody?, server: String, token: String,
                 current: () -> Boolean): Result {
        fun ensureCurrent() { if (!current()) throw AttachmentScopeChanged() }
        ensureCurrent()
        val oneShot = body?.let { payload ->
            object : RequestBody() {
                override fun contentType() = payload.contentType()
                override fun contentLength() = payload.contentLength()
                override fun writeTo(sink: okio.BufferedSink) = payload.writeTo(sink)
                override fun isOneShot() = true
            }
        }
        val request = Request.Builder().url(server.trimEnd('/') + path)
            .header("Authorization", "Bearer " + token)
            .method(if (oneShot == null) "GET" else "POST", oneShot).build()
        ensureCurrent()
        return client.newCall(request).execute().use { response ->
            val bytes = response.body?.bytes() ?: ByteArray(0)
            ensureCurrent()
            Result(response.code, bytes)
        }
    }
}
