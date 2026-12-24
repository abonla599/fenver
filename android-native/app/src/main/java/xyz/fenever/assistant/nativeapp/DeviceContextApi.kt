package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.buildJsonObject
import xyz.fenever.assistant.core.DeviceContextPayload

/** Metadata only. The server returns no text, device IDs or context_ref here. */
internal data class DeviceContextMetadata(val enabled: Boolean, val active: Boolean,
                                          val snapshotCount: Int, val lastReceivedAgeSeconds: Int?,
                                          val expiresInSeconds: Int?)

/** One-shot wire adapter. The production transport is exact-scope/no-replay.
 * Errors are deliberately generic; never echo a server body or snapshot. */
internal class DeviceContextApi(
    private val json: Json,
    private val request: suspend (String, String?, String, MessageScope, String?, () -> Boolean) -> PrivateDeviceResponse,
) {
    private fun objectBody(raw: String): JsonObject {
        require(raw.length <= 4096) { "设备上下文回执无效" }
        return runCatching { json.parseToJsonElement(raw).jsonObject }.getOrElse {
            throw IllegalArgumentException("设备上下文回执无效")
        }
    }
    private fun JsonObject.bool(key: String): Boolean? = (get(key) as? JsonPrimitive)
        ?.takeUnless { it.isString }?.booleanOrNull
    private fun JsonObject.int(key: String): Int? = (get(key) as? JsonPrimitive)
        ?.takeUnless { it.isString }?.intOrNull
    private fun JsonObject.string(key: String): String? = (get(key) as? JsonPrimitive)
        ?.takeIf { it.isString }?.content

    /** Metadata-only route preflight: never transmit a node, screenshot, question or context ref. */
    suspend fun bindProvider(consent: DeviceContextConsent, provider: PrivateDeviceProvider,
                             explicit: Boolean, stillHere: () -> Boolean): DeviceContextConsent.ProviderBinding? {
        if (!stillHere() || !provider.valid()) return null
        val body = buildJsonObject {
            put("provider", JsonPrimitive(provider.providerId))
            put("model", JsonPrimitive(provider.model))
        }.toString()
        if (body.toByteArray(Charsets.UTF_8).size > 4096) return null
        val lease = consent.beginBinding(provider, explicit) ?: return null
        try {
            fun current() = stillHere() && consent.bindingRequestCurrent(lease)
            if (!current()) return null
            val response = request("/v1/device/context/provider-binding", body, "POST", consent.scope, null, ::current)
            if (!current() || !response.hasNoStore()) return null
            val result = objectBody(response.body)
            if (result.keys != setOf("binding_ref")) return null
            val ref = result.string("binding_ref")?.takeIf { DeviceContextConsent.validContextRef(it) } ?: return null
            return consent.publishBinding(lease, ref)
        } finally {
            consent.finishBinding(lease)
        }
    }

    suspend fun upload(consent: DeviceContextConsent, lease: DeviceContextConsent.ShareLease,
                       stillHere: () -> Boolean = { true }): DeviceContextConsent.Receipt? {
        if (!stillHere() || !consent.claim(lease)) return null
        try {
            if (!stillHere() || !consent.uploadCurrent(lease)) return null
            val response = request("/v1/device/context", lease.preview.json, "POST", consent.scope, null) {
                stillHere() && consent.uploadCurrent(lease)
            }
            if (!response.hasNoStore()) return null
            val result = objectBody(response.body)
            if (result.keys != setOf("ok", "ttl_seconds", "context_ref") || result.bool("ok") != true ||
                result.int("ttl_seconds") != DeviceContextPayload.TTL_SECONDS) return null
            val ref = result.string("context_ref") ?: return null
            if (!DeviceContextConsent.validContextRef(ref)) return null
            if (!stillHere()) { consent.disable(); return null }
            return consent.publish(lease, ref)
        } finally {
            consent.finish(lease)
        }
    }

    suspend fun metadata(scope: MessageScope, stillCurrent: () -> Boolean = scope::current): DeviceContextMetadata? {
        if (!stillCurrent()) return null
        val response = request("/v1/device/context", null, "GET", scope, null, stillCurrent)
        if (!stillCurrent() || !response.hasNoStore()) return null
        val result = objectBody(response.body)
        if (!stillCurrent() || result.keys != setOf("enabled", "active", "snapshot_count",
                "last_received_age_seconds", "expires_in_seconds")) return null
        val enabled = result.bool("enabled") ?: return null
        val active = result.bool("active") ?: return null
        val count = result.int("snapshot_count")?.takeIf { it in 0..16 } ?: return null
        val age = result.int("last_received_age_seconds")
        val expires = result.int("expires_in_seconds")
        if (age == null && result["last_received_age_seconds"] != JsonNull) return null
        if (expires == null && result["expires_in_seconds"] != JsonNull) return null
        if (age != null && age < 0 || expires != null && expires !in 0..DeviceContextPayload.TTL_SECONDS) return null
        if (active && (!enabled || count == 0 || age == null || expires == null)) return null
        return DeviceContextMetadata(enabled, active, count, age, expires)
    }

    /** Revoke exactly this device, including when local opt-in is now off.
     * Invalidation occurs before transport, and no old receipt can revive. */
    suspend fun revoke(consent: DeviceContextConsent, stillCurrent: () -> Boolean = consent.scope::current): Boolean {
        if (!consent.beginRevoke()) return false
        try {
            fun current() = stillCurrent() && consent.revocationCurrent()
            if (!current() || !DeviceContextPayload.validDeviceId(consent.deviceId)) return false
            val response = request("/v1/device/context", null, "DELETE", consent.scope, consent.deviceId, ::current)
            if (!current() || !response.hasNoStore()) return false
            val result = objectBody(response.body)
            return current() && result.keys == setOf("ok", "revoked") && result.bool("ok") == true &&
                result.int("revoked")?.let { it in 0..1 } == true
        } finally {
            consent.finishRevoke()
        }
    }
}
