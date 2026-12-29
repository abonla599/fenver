package xyz.fenever.assistant.nativeapp

import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException
import java.io.InterruptedIOException
import java.net.ProtocolException
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLException

/** Read-only canonical session metadata, bound to the original credential and URL.
 * A stale intermediary may fail an idle pooled connection. One explicitly fresh
 * GET is safe; never retry a write, status response, trust error or changed scope. */
internal class ScopedMetadataRead(baseClient: OkHttpClient) {
    data class Result(val code: Int, val text: String, val headers: HistoryHeaders) {
        val revision get() = headers.revision
        override fun toString() = "ScopedMetadataRead.Result(code=$code)"
    }
    private val first = baseClient.newBuilder().followRedirects(false).followSslRedirects(false)
        .retryOnConnectionFailure(false).build()
    private val fresh = first.newBuilder().connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS)).build()

    fun read(path: String, server: String, token: String, current: () -> Boolean): Result {
        require(admits(path, null, "GET"))
        fun ensureCurrent() { if (token.isBlank() || !current()) throw TaskWriteScopeChanged() }
        ensureCurrent()
        val request = Request.Builder().url(server.trimEnd('/') + path)
            .header("X-Fenver-Readonly-Display", "calculator-v1")
            .header("Authorization", "Bearer " + token).get().build()
        fun once(client: OkHttpClient): Result {
            ensureCurrent()
            return client.newCall(request).execute().use { response ->
                val body = response.body?.string().orEmpty()
                ensureCurrent()
                Result(response.code, body, response.historyHeaders())
            }
        }
        return try { once(first) } catch (e: IOException) {
            if (e is SSLException || e is ProtocolException || e is InterruptedIOException) throw e
            ensureCurrent()
            once(fresh)
        }
    }

    companion object {
        fun admits(path: String, body: String?, method: String): Boolean =
            method == "GET" && body == null && path.startsWith("/v1/sessions/") &&
                path.removePrefix("/v1/sessions/").matches(Regex("[A-Za-z0-9_-]{1,128}"))
    }
}
