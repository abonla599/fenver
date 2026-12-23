package xyz.fenever.assistant.nativeapp

import java.io.File
import java.net.Proxy
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import xyz.fenever.assistant.core.DeviceContextPayload

/** Test-only driver of the exact production C3.2 pure JVM flow and HTTP transport.
 * Does not access Android, actual provider accounts, or ordinary chat UI/history. */
private fun JsonObject.text(key: String): String = getValue(key).jsonPrimitive.content

fun main(args: Array<String>) = runBlocking {
    require(args.size == 1) { "expected path to synthetic readiness JSON" }
    val fixture = Json.parseToJsonElement(File(args.single()).readText()).jsonObject
    val server = fixture.text("base_url")
    require(Regex("^http://127\\.0\\.0\\.1:[0-9]{1,5}$").matches(server)) { "localhost fixture required" }
    val owner = fixture.text("owner")
    val token = fixture.text("token")
    val providerId = fixture.text("provider_id")
    val model = fixture.text("model")
    val sid = fixture.text("session_id")
    require(owner.isNotBlank() && token.isNotBlank() && providerId.isNotBlank() && model.isNotBlank() && sid.isNotBlank())
    val identity = RenewalIdentity(owner, server, 1L)
    val scope = MessageScope(owner, server, RenewalScope(identity, token))
    val provider = PrivateDeviceProvider(providerId, model, "Synthetic selected provider")
    val origin = PrivateContextOrigin(identity, Any(), sid, 1, provider)
    var mounted = true
    val deviceId = DeviceContextPayload.newDeviceId()
    val consent = DeviceContextConsent(scope, deviceId, { it === scope && mounted })
    val transport = TaskWriteTransport(OkHttpClient.Builder().proxy(Proxy.NO_PROXY)
        .connectTimeout(3, TimeUnit.SECONDS).readTimeout(10, TimeUnit.SECONDS)
        .callTimeout(15, TimeUnit.SECONDS).build())
    var contextUploads = 0
    var bindingPreflights = 0
    var privateRequests = 0
    var questionWire: String? = null
    val contextApi = DeviceContextApi(Json) { path, body, method, captured, device, current ->
        require(captured === scope && (path == "/v1/device/context" || path == "/v1/device/context/provider-binding"))
        if (path.endsWith("/provider-binding")) {
            check(method == "POST" && device == null)
            val bindingRequest = Json.parseToJsonElement(body!!).jsonObject
            check(bindingRequest.keys == setOf("provider", "model"))
            check(bindingRequest.text("provider") == providerId && bindingRequest.text("model") == model)
            bindingPreflights++
        } else if (method == "POST") {
            val bound = Json.parseToJsonElement(body!!).jsonObject
            check(bound.text("provider") == providerId && bound.text("model") == model)
            check(DeviceContextConsent.validContextRef(bound.text("binding_ref")))
            contextUploads++
        }
        val result = transport.exchangeExpectedOwner(path, body, captured.server, captured.token,
            method, captured.owner, device, maxResponseBytes = 4096L, current = current)
        check(result.code in 200..299) { "actual ASGI context request failed: HTTP ${result.code}" }
        PrivateDeviceResponse(result.text, result.cacheControl)
    }
    val privateApi = PrivateDeviceQuestionApi(Json) { body, captured, current ->
        require(captured === scope)
        privateRequests++
        questionWire = body
        val result = transport.exchangeExpectedOwner("/v1/chat", body, captured.server, captured.token,
            "POST", captured.owner, maxResponseBytes = 256L * 1024L, current = current)
        check(result.code in 200..299) { "actual ASGI private sync request failed: HTTP ${result.code}" }
        PrivateDeviceResponse(result.text, result.cacheControl)
    }
    fun read(path: String): JsonObject {
        val result = transport.exchangeExpectedOwner(path, null, server, token, "GET", owner,
            maxResponseBytes = 256L * 1024L) { mounted }
        check(result.code == 200) { "actual ASGI read failed: HTTP ${result.code}" }
        return Json.parseToJsonElement(result.text).jsonObject
    }
    val historyBefore = read("/v1/sessions/$sid")
    val initialStatus = contextApi.metadata(scope) { mounted } ?: error("invalid actual metadata shape")
    check(initialStatus.enabled && !initialStatus.active && initialStatus.snapshotCount == 0)
    val flow = DeviceContextPrivateFlow(consent, contextApi, privateApi, origin, { if (mounted) origin else null })
    check(!flow.optIn(false))
    check(flow.optIn(true))
    check(flow.providerDisclosure == null)
    check(!flow.prepareProviderBinding(false))
    var reads = 0
    val canary = DeviceContextPayload.Node().apply { text = "SyntheticScreenCanaryQZ" }
    val secret = DeviceContextPayload.Node().apply { text = "SensitiveScreenSecretQZ"; password = true }
    val editor = DeviceContextPayload.Node().apply { text = "TypedSyntheticSecretQZ"; editable = true }
    fun snapshot(): ContextWindowSnapshot {
        reads++
        return ContextWindowSnapshot(1L, "example.synthetic", "Synthetic window", listOf(canary, secret, editor))
    }
    fun button(trust: ContextWindowTrust) = ContextButtonInvocation("example.synthetic", true,
        ContextWindowKind.APPLICATION, trust, true, true)
    check(flow.fromExplicitButton(button(ContextWindowTrust.UNKNOWN), ::snapshot) == null)
    check(flow.fromExplicitButton(button(ContextWindowTrust.SECURE), ::snapshot) == null)
    check(flow.fromExplicitButton(button(ContextWindowTrust.VERIFIED_NON_SECURE), ::snapshot) == null)
    check(reads == 0 && bindingPreflights == 0)
    check(flow.prepareProviderBinding(true))
    check(bindingPreflights == 1 && flow.providerDisclosure != null)
    val trigger = button(ContextWindowTrust.VERIFIED_NON_SECURE)
    val preview = checkNotNull(flow.fromExplicitButton(trigger, ::snapshot))
    check(flow.fromExplicitButton(trigger, ::snapshot) == null && reads == 1)
    check(preview.json.contains("SyntheticScreenCanaryQZ"))
    check(!preview.json.contains("SensitiveScreenSecretQZ") && !preview.json.contains("TypedSyntheticSecretQZ"))
    check(preview.json.contains(DeviceContextPayload.REDACTED))
    check(contextUploads == 0 && privateRequests == 0)
    check(flow.sendQuestion("Question before confirmation", true) == null)
    check(flow.confirmUpload(preview, true))
    check(contextUploads == 1 && privateRequests == 0)
    check(!flow.confirmUpload(preview, true))
    val uploaded = contextApi.metadata(scope) { mounted } ?: error("invalid uploaded metadata")
    check(uploaded.active && uploaded.snapshotCount == 1)
    check(flow.sendQuestion("Not explicitly sent", false) == null)
    check(flow.sendQuestion(" ", true) == null)
    val answer = checkNotNull(flow.sendQuestion("Synthetic explicit question only", true))
    check(answer.text == "SyntheticScreenCanaryQZ")
    check(privateRequests == 1)
    check(flow.sendQuestion("Do not repeat", true) == null && privateRequests == 1)
    val body = checkNotNull(questionWire)
    val sent = Json.parseToJsonElement(body).jsonObject
    check(sent.keys == setOf("provider", "model", "session_id", "messages", "device_context_ref"))
    check(!body.contains("SyntheticScreenCanaryQZ") && !body.contains("SensitiveScreenSecretQZ"))
    // Deliberately attempt exactly one synthetic server-side reuse, independent of
    // the production local lease. This is an adversarial test, NOT an app retry path.
    val reuse = transport.exchangeExpectedOwner("/v1/chat", body, server, token, "POST", owner,
        maxResponseBytes = 4096L) { mounted }
    check(reuse.code == 404) { "actual server accepted one-time ref reuse: HTTP ${reuse.code}" }
    check((contextApi.metadata(scope) { mounted })?.snapshotCount == 0)
    val evidence = read("/v1/__fixture/evidence")
    for (key in listOf("private_provider_payload_safe", "private_provider_route_safe", "session_unchanged",
            "disk_canary_absent", "egress_guard_installed", "synthetic_only"))
        check(evidence[key]?.jsonPrimitive?.booleanOrNull == true) { "fixture evidence failed: $key" }
    for ((key, expect) in mapOf("model_calls" to 1, "model_builds" to 1, "usage_calls" to 1,
            "history_count" to 0, "tool_attempts" to 0, "nonloopback_block_count" to 1))
        check(evidence[key]?.jsonPrimitive?.intOrNull == expect) { "fixture counter failed: $key" }
    val historyAfter = read("/v1/sessions/$sid")
    check(historyBefore == historyAfter) { "ordinary ASGI session history changed during private question" }
    flow.abandon()
    mounted = false
    // No private body, ref, key, node or answer is included in result evidence.
    println("ACTUAL_LOCALHOST_SYNTHETIC_FLOW_PASS binding_preflights=$bindingPreflights context_uploads=$contextUploads private_requests=$privateRequests adversarial_ref_reuse_http=${reuse.code} history_unchanged=true raw_sensitive_absent=true")
}
