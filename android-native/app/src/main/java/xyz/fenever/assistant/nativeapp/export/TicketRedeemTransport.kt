package xyz.fenever.assistant.nativeapp.export

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import xyz.fenever.assistant.core.ExportName
import java.io.IOException
import java.util.concurrent.atomic.AtomicBoolean

/** Anonymous, one-use capability redemption. Never send a ticket to an
 * origin other than its captured signing origin, follow a redirect, or
 * automatically repeat a possibly consumed ticket on HTTP follow-up. */
internal class TicketRedeemTransport(base: OkHttpClient) {
    private class Attempt(val current: () -> Boolean) { val sent = AtomicBoolean(false) }
    private val client = base.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .addNetworkInterceptor { chain ->
            val attempt = chain.request().tag(Attempt::class.java)
                ?: throw IOException("missing export redemption attempt")
            if (!attempt.current()) throw IOException("export scope changed before wire dispatch")
            if (!attempt.sent.compareAndSet(false, true))
                throw IOException("export ticket redemption already attempted")
            chain.proceed(chain.request())
        }.build()

    fun fetch(origin: String, path: String, current: () -> Boolean): Response {
        if (!ExportName.isTicketPath(path)) throw IllegalStateException("服务端给的票据形状不对")
        if (!current()) throw IllegalStateException("导出所属账号或服务器已变化，请刷新后重试")
        val request = Request.Builder().url(origin.trimEnd('/') + path)
            .tag(Attempt::class.java, Attempt(current)).get().build()
        if (!current()) throw IllegalStateException("导出所属账号或服务器已变化，请刷新后重试")
        return client.newCall(request).execute()
    }
}
