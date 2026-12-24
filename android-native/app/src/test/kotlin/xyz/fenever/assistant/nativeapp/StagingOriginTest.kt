package xyz.fenever.assistant.nativeapp

import okhttp3.HttpUrl.Companion.toHttpUrl
import org.junit.Assert.*
import org.junit.Test

class StagingOriginTest {
    @Test fun explicitHttpsOnlyAndCanonicalHost() {
        for (raw in listOf(
            "https://staging.fenever.xyz", "https://10.0.2.2:18000",
            "https://127.0.0.1:18000", "https://172.16.0.1", "https://172.31.255.254",
            "https://192.168.4.2:18443",
        )) assertNotNull(raw, StagingOrigin.parse(raw))

        for (raw in listOf(
            "", "http://10.0.2.2:18000", "https://ai.fenever.xyz", "https://fenever.xyz",
            "https://staging.fenever.xyz.evil.example", "https://other.example",
            "https://172.15.0.1", "https://172.32.0.1", "https://192.169.0.1",
            "https://8.8.8.8", "https://0.0.0.0", "https://[::1]", "https://localhost",
            "https://127.0.0.2", "https://010.0.2.2", "https://10.0.2.256",
            "https://staging.fenever.xyz.", "https://staging.fenever.xyz:443",
            "https://staging.fenever.xyz:00080", "https://staging.fenever.xyz:0",
            "https://staging.fenever.xyz:65536", "https://staging.fenever.xyz/",
            "https://staging.fenever.xyz/auth", "https://staging.fenever.xyz?q=1",
            "https://staging.fenever.xyz#hash", "https://staging.fenever.xyz@ai.fenever.xyz",
            "https://user:pwd@staging.fenever.xyz", "https://10.0.2.2\\@ai.fenever.xyz",
            " https://staging.fenever.xyz", "HTTPS://staging.fenever.xyz",
        )) assertNull(raw, StagingOrigin.parse(raw))
    }

    @Test fun outgoingRequestMustMatchSchemeHostAndPort() {
        val origin = StagingOrigin.parse("https://10.0.2.2:18000")
        assertTrue(StagingOrigin.permits(origin, "https://10.0.2.2:18000/v1/auth/login".toHttpUrl()))
        assertTrue(StagingOrigin.permits(origin, "https://10.0.2.2:18000/v1/auth/avatar/image?revision=r".toHttpUrl()))
        for (raw in listOf(
            "http://10.0.2.2:18000/v1/auth/login", "https://10.0.2.2:18001/v1/auth/login",
            "https://192.168.0.2:18000/v1/auth/login", "https://ai.fenever.xyz/v1/auth/login",
            "https://u:p@10.0.2.2:18000/v1/auth/login",
        )) assertFalse(raw, StagingOrigin.permits(origin, raw.toHttpUrl()))
        assertFalse(StagingOrigin.permits(null, "https://10.0.2.2:18000/health".toHttpUrl()))
    }
}
