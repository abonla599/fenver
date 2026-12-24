package xyz.fenever.assistant.nativeapp

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** A build-time test origin; only literal private IPv4 or the reserved staging
 * hostname. Never accept ambiguous authority, credentials, paths or production. */
internal object StagingOrigin {
    fun parse(raw: String): HttpUrl? {
        if (!Regex("https://[a-z0-9.]+(:[0-9]{1,5})?").matches(raw)) return null
        val endpoint = raw.toHttpUrlOrNull() ?: return null
        val host = endpoint.host
        val octets = host.split('.').mapNotNull { it.toIntOrNull() }
        val privateIp = octets.size == 4 && octets.all { it in 0..255 } &&
            octets.joinToString(".") == host &&
            (octets[0] == 10 || (octets[0] == 172 && octets[1] in 16..31) ||
                (octets[0] == 192 && octets[1] == 168) || host == "127.0.0.1")
        if (!privateIp && host != "staging.fenever.xyz") return null
        if (raw != endpoint.toString().removeSuffix("/")) return null
        return endpoint
    }

    fun permits(origin: HttpUrl?, url: HttpUrl): Boolean =
        origin != null && url.scheme == "https" &&
            url.host == origin.host && url.port == origin.port &&
            url.username.isEmpty() && url.password.isEmpty()
}
