package xyz.fenever.assistant.nativeapp

import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okhttp3.HttpUrl.Companion.toHttpUrl
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class StagingVerificationTest {
    private val origin = StagingOrigin.parse("https://10.0.2.2:18000")
    private val health = "https://10.0.2.2:18000/health"
    private val login = "https://10.0.2.2:18000/v1/auth/login"

    private fun response(url: String, marker: String? = null, code: Int = 200,
                         duplicate: Boolean = false): Response = Response.Builder()
        .request(Request.Builder().url(url).build())
        .protocol(Protocol.HTTP_1_1).code(code).message("fixture")
        .body("fixture".toResponseBody())
        .apply {
            if (marker != null) addHeader("X-Fenver-Environment", marker)
            if (duplicate) addHeader("X-Fenver-Environment", "staging")
        }.build()

    @Test fun noAuthorityBeforeMatchingHealthThenOnlySameOrigin() {
        val gate = StagingVerification(origin)
        assertFalse(gate.permits(login.toHttpUrl()))
        for (invalid in listOf(response(health), response(health, "prod"), response(health, "dev"),
            response(health, "staging", duplicate = true), response(health, "staging", 302),
            response(login, "staging"), response("https://ai.fenever.xyz/health", "staging"))) {
            invalid.use { assertFalse(gate.completeProbe(it)) }
            assertFalse(gate.permits(login.toHttpUrl()))
        }
        response(health, "staging").use { assertTrue(gate.completeProbe(it)) }
        assertTrue(gate.permits(login.toHttpUrl()))
        assertFalse(gate.permits("https://ai.fenever.xyz/v1/auth/login".toHttpUrl()))
        response(login, "staging", 401).use { assertSame(it, gate.accept(it)) }
    }

    @Test fun unmarkedOrWrongResponseRevokesUntilFreshHealthProbe() {
        val gate = StagingVerification(origin)
        for (invalid in listOf(response(login), response(login, "dev"), response(login, "staging", duplicate = true),
            response("https://ai.fenever.xyz/v1/auth/login", "staging"))) {
            response(health, "staging").use { assertTrue(gate.completeProbe(it)) }
            assertThrows(IOException::class.java) { gate.accept(invalid) }
            assertFalse(gate.permits(login.toHttpUrl()))
            assertThrows(IOException::class.java) { gate.accept(response(login, "staging")) }
        }
        response(health, "staging").use { assertTrue(gate.completeProbe(it)) }
        response(login, "staging").use { assertSame(it, gate.accept(it)) }
    }
}
