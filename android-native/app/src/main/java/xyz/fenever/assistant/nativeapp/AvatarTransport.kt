package xyz.fenever.assistant.nativeapp

import okhttp3.Authenticator
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okio.BufferedSink
import java.io.ByteArrayOutputStream

internal const val AVATAR_UPLOAD_LIMIT = 512 * 1024
internal const val AVATAR_IMAGE_LIMIT = 1152 * 1024
private const val AVATAR_META_LIMIT = 4096
internal const val AVATAR_PATH = "/v1/auth/avatar"
internal const val AVATAR_IMAGE_PATH = "$AVATAR_PATH/image"
private const val AVATAR_REVISION_HEADER = "X-Fenver-Avatar-Revision"

internal class AvatarRequestFailed : IllegalStateException()
internal class AvatarResponse(val status: Int, val bytes: ByteArray, val mime: String?, val revision: String?)

/** Fixed first-party path and bearer; no redirect, generic recovery or replay.
 * Both request and response bytes are capped before decode/publication. */
internal class AvatarTransport(base: OkHttpClient) {
    private val client = base.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .authenticator(Authenticator.NONE).proxyAuthenticator(Authenticator.NONE)
        .build()

    fun exchange(path: String, payload: ByteArray?, mime: String?, server: String, token: String,
                 current: () -> Boolean): AvatarResponse {
        val imageRead = path.matches(Regex("/v1/auth/avatar/image\\?revision=(?:p-[a-z0-9_-]{1,48}|r-[0-9a-f]{32})"))
        require(if (payload == null) path == AVATAR_PATH || imageRead
            else (path == AVATAR_PATH && mime == "application/json" && payload.size in 1..AVATAR_META_LIMIT) ||
                (path == AVATAR_IMAGE_PATH && mime == "image/png" && payload.size in 1..AVATAR_UPLOAD_LIMIT))
        fun checkScope() { if (!current() || token.isBlank()) throw AvatarRequestFailed() }
        checkScope()
        val body = payload?.let { bytes ->
            val encoded = bytes.toRequestBody(requireNotNull(mime).toMediaType())
            object : RequestBody() {
                override fun contentType() = encoded.contentType()
                override fun contentLength() = encoded.contentLength()
                override fun writeTo(sink: BufferedSink) = encoded.writeTo(sink)
                override fun isOneShot() = true
            }
        }
        val request = Request.Builder().url(server.trimEnd('/') + path)
            .header("Authorization", "Bearer $token").header("Cache-Control", "no-store")
            .method(if (body == null) "GET" else "PUT", body).build()
        checkScope()
        return client.newCall(request).execute().use { response ->
            val cap = if (body == null && path.startsWith("$AVATAR_IMAGE_PATH?") &&
                response.isSuccessful) AVATAR_IMAGE_LIMIT else AVATAR_META_LIMIT
            val source = response.body
            if (source != null && source.contentLength() > cap) throw AvatarRequestFailed()
            val output = ByteArrayOutputStream()
            source?.byteStream()?.use { input ->
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (output.size() + count > cap) throw AvatarRequestFailed()
                    output.write(buffer, 0, count)
                }
            }
            checkScope()
            AvatarResponse(response.code, output.toByteArray(),
                source?.contentType()?.let { "${it.type}/${it.subtype}" },
                response.header(AVATAR_REVISION_HEADER))
        }
    }
}
