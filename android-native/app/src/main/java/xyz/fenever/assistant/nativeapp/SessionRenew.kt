package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Native renewal adapter. Credential storage remains exclusively Prefs/SecretStore;
 * the coordinator never saves tokens itself or reads live credentials after IO. */
object SessionRenew {
    private val json = Json { ignoreUnknownKeys = true }

    private val coordinator = RenewalCoordinator(
        object : RenewalStore {
            override fun current(scope: RenewalScope) = Prefs.renewalCurrent(scope)
            override fun secret(scope: RenewalScope) = Prefs.renewalSecret(scope)
            override fun commit(scope: RenewalScope, token: String, oldSecret: String?,
                                newSecret: String?) = Prefs.commitRenewal(scope, token, oldSecret, newSecret)
            override fun dropExpiredSecret(scope: RenewalScope, oldSecret: String) =
                Prefs.dropExpiredRenewalSecret(scope, oldSecret)
        },
        RenewalExchange { scope, secret ->
            val path = if (secret == null) "/v1/auth/renew" else "/v1/auth/reauth"
            val body = if (secret == null) "{}"
                else buildJsonObject { put("device_secret", JsonPrimitive(secret)) }.toString()
            val (status, text, expires) = Api.ladderCall(scope, path, body,
                if (secret == null) scope.token else null)
            RenewalReply(status, field(text, "token"), field(text, "device_secret"), expires)
        }
    )

    internal fun noteExpiry(scope: RenewalScope, raw: String?, status: Int) =
        coordinator.noteExpiry(scope, raw, status)

    internal fun streamOpen(scope: RenewalScope) = coordinator.streamOpen(scope)
    internal fun streamClose(scope: RenewalScope) = coordinator.streamClose(scope)

    internal fun renewIfDue(scope: RenewalScope? = Prefs.renewalScope()) {
        if (scope != null) coordinator.renewIfDue(scope)
    }

    /** Return only the refreshed capture for this exact originating request. */
    internal fun reauthOnce(scope: RenewalScope): ReauthOutcome = coordinator.reauth(scope)

    private fun field(text: String, name: String): String = runCatching {
        json.parseToJsonElement(text).jsonObject[name]?.jsonPrimitive?.contentOrNull
    }.getOrNull().orEmpty()
}
