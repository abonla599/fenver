package xyz.fenever.assistant.nativeapp

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okio.Buffer
import okio.BufferedSink
import okio.ForwardingSink
import okio.buffer
import java.io.IOException

internal class AttachmentScopeChanged : IOException()

private const val ATTACHMENT_WRITE_CHUNK_BYTES = 64L * 1024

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
                override fun writeTo(sink: BufferedSink) {
                    // The selection can be retired after dispatch or while a
                    // large multipart body is being written. Never hand the
                    // next bounded chunk to transport under a stale lease.
                    // Bytes already forwarded cannot be recalled.
                    ensureCurrent()
                    val guarded = object : ForwardingSink(sink) {
                        override fun write(source: Buffer, byteCount: Long) {
                            var remaining = byteCount
                            while (remaining > 0) {
                                ensureCurrent()
                                val next = minOf(remaining, ATTACHMENT_WRITE_CHUNK_BYTES)
                                super.write(source, next)
                                remaining -= next
                            }
                        }
                        override fun flush() {
                            ensureCurrent()
                            super.flush()
                        }
                    }.buffer()
                    payload.writeTo(guarded)
                    ensureCurrent()
                    // Emit only the wrapper's remaining buffer. The HTTP
                    // exchange still owns the underlying sink and its close.
                    guarded.emit()
                    ensureCurrent()
                }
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
