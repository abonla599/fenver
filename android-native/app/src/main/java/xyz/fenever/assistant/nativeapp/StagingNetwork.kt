package xyz.fenever.assistant.nativeapp

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.HttpUrl
import java.io.IOException
import java.util.concurrent.TimeUnit

/** Only the explicit credential-free health check can establish authority.
 * Missing/wrong/duplicate response marker invalidates it before data is used. */
internal class StagingVerification(private val origin: HttpUrl?) {
    @Volatile private var verified = false

    fun reset() { verified = false }

    private fun marked(response: Response): Boolean =
        response.headers.values("X-Fenver-Environment") == listOf("staging")

    fun completeProbe(response: Response): Boolean {
        verified = response.isSuccessful && marked(response) &&
            StagingOrigin.permits(origin, response.request.url) &&
            response.request.url.encodedPath == "/health"
        return verified
    }

    fun permits(url: HttpUrl): Boolean = verified && StagingOrigin.permits(origin, url)

    fun accept(response: Response): Response {
        if (!permits(response.request.url) || !marked(response)) {
            reset()
            response.close()
            throw IOException("测试环境标记已失效，请重新打开测试版")
        }
        return response
    }
}

internal object StagingNetwork {
    val origin = if (BuildConfig.STAGING_ONLY) StagingOrigin.parse(BuildConfig.DEFAULT_BASE_URL) else null
    private val verification = StagingVerification(origin)

    /** No account state, cookies, credentials or redirects. A positive staging
     * marker is required before enabling the staging UI or normal API clients. */
    fun verify(): Boolean {
        verification.reset()
        val endpoint = origin ?: return false
        val request = Request.Builder().url(endpoint.newBuilder().encodedPath("/health").build()).get().build()
        val probe = OkHttpClient.Builder()
            .connectTimeout(5, TimeUnit.SECONDS).readTimeout(5, TimeUnit.SECONDS)
            .callTimeout(10, TimeUnit.SECONDS)
            .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
            .build()
        return try {
            probe.newCall(request).execute().use(verification::completeProbe)
        } catch (_: IOException) {
            false
        }
    }

    fun permits(url: HttpUrl) = verification.permits(url)
    fun accept(response: Response) = verification.accept(response)
}

/** Do not alter ordinary debug/release transport: all derived staging clients
 * inherit the application interceptor, and cross-origin redirects stay off. */
internal fun OkHttpClient.Builder.stagingBoundary(): OkHttpClient.Builder = apply {
    if (BuildConfig.STAGING_ONLY) {
        followRedirects(false).followSslRedirects(false)
        addInterceptor { chain ->
            if (!StagingNetwork.permits(chain.request().url)) throw IOException("测试环境未验证或地址不匹配")
            StagingNetwork.accept(chain.proceed(chain.request()))
        }
    }
}
