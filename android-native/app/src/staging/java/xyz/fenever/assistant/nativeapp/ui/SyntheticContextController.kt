package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import xyz.fenever.assistant.core.DeviceContextPayload
import xyz.fenever.assistant.nativeapp.ContextButtonInvocation
import xyz.fenever.assistant.nativeapp.ContextWindowKind
import xyz.fenever.assistant.nativeapp.ContextWindowSnapshot
import xyz.fenever.assistant.nativeapp.ContextWindowTrust
import xyz.fenever.assistant.nativeapp.DeviceContextApi
import xyz.fenever.assistant.nativeapp.DeviceContextConsent
import xyz.fenever.assistant.nativeapp.DeviceContextPrivateFlow
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.PrivateContextOrigin
import xyz.fenever.assistant.nativeapp.PrivateDeviceProvider
import xyz.fenever.assistant.nativeapp.PrivateDeviceQuestionApi
import xyz.fenever.assistant.nativeapp.PrivateDeviceResponse
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.RenewalScope
import java.util.concurrent.atomic.AtomicBoolean

/** STAGING source set only. This fixture has no Android/platform reader, real
 * credentials, network adapter, user-entered content, or external provider. */
internal enum class SyntheticContextStep { Idle, Binding, Bound, Preview, Uploading, Uploaded, Asking, Answer, Failed }
internal data class SyntheticContextView(
    val step: SyntheticContextStep = SyntheticContextStep.Idle,
    val preview: List<String> = emptyList(), val disclosure: String? = null,
    val answer: String? = null, val binds: Int = 0, val uploads: Int = 0, val questions: Int = 0,
)

internal class SyntheticContextController(
    private val routeCurrent: () -> Boolean,
    private val onView: (SyntheticContextView) -> Unit,
    // Test seam: may suspend to simulate a late fixture response. No transport injection.
    private val beforeFixtureResponse: suspend (String) -> Unit = {},
) {
    private var mounted = true
    private var attempt: Attempt? = null
    var view = SyntheticContextView(); private set
    private fun current() = mounted && routeCurrent()
    private fun current(a: Attempt) = current() && attempt === a && a.live.get()
    private fun render(v: SyntheticContextView) { view = v; if (mounted) onView(v) }
    private fun render(a: Attempt, step: SyntheticContextStep, preview: List<String> = emptyList(),
                       disclosure: String? = null, answer: String? = null) {
        if (current(a)) render(SyntheticContextView(step, preview, disclosure, answer,
            a.binds, a.uploads, a.questions))
    }
    private fun fail(a: Attempt) {
        if (attempt !== a) return
        val show = current(a)
        a.clear(); attempt = null
        if (show) render(SyntheticContextView(SyntheticContextStep.Failed,
            binds = a.binds, uploads = a.uploads, questions = a.questions))
        else render(SyntheticContextView())
    }
    fun clear() { val old = attempt; attempt = null; old?.clear(); render(SyntheticContextView()) }
    fun dispose() { mounted = false; clear() }

    suspend fun begin(explicit: Boolean) {
        if (!explicit || !current() || view.step != SyntheticContextStep.Idle || attempt != null) return
        val a = Attempt(::current, beforeFixtureResponse); attempt = a
        render(a, SyntheticContextStep.Binding)
        try {
            if (!a.flow.optIn(true) || !a.flow.prepareProviderBinding(true) || !current(a)) { fail(a); return }
            render(a, SyntheticContextStep.Bound, disclosure = a.flow.providerDisclosure)
        } catch (ce: CancellationException) { fail(a); throw ce }
        catch (_: Exception) { fail(a) }
    }

    /** A fabricated button, not an OS callback or proof of actual window safety. */
    fun preview(explicit: Boolean) {
        val a = attempt ?: return
        if (!explicit || !current(a) || view.step != SyntheticContextStep.Bound) return
        val proof = ContextButtonInvocation(FIXTURE_PACKAGE, true, ContextWindowKind.APPLICATION,
            ContextWindowTrust.VERIFIED_NON_SECURE, true, true)
        val p = a.flow.fromExplicitButton(proof) { fixedSnapshot() } ?: run { fail(a); return }
        val texts = visibleTexts(p.json) ?: run { fail(a); return }
        a.preview = p
        render(a, SyntheticContextStep.Preview, texts, a.flow.providerDisclosure)
    }

    suspend fun confirm(explicit: Boolean) {
        val a = attempt ?: return
        if (!current(a) || view.step != SyntheticContextStep.Preview) return
        if (!explicit) { clear(); return }
        val p = a.preview ?: return
        a.preview = null
        render(a, SyntheticContextStep.Uploading, view.preview, view.disclosure)
        try {
            if (!a.flow.confirmUpload(p, true) || !current(a)) { fail(a); return }
            render(a, SyntheticContextStep.Uploaded, disclosure = a.flow.providerDisclosure)
        } catch (ce: CancellationException) { fail(a); throw ce }
        catch (_: Exception) { fail(a) }
    }

    suspend fun ask(explicit: Boolean) {
        val a = attempt ?: return
        if (!explicit || !current(a) || view.step != SyntheticContextStep.Uploaded) return
        render(a, SyntheticContextStep.Asking, disclosure = a.flow.providerDisclosure)
        try {
            val result = a.flow.sendQuestion(FIXTURE_QUESTION, true)
            if (result == null || !current(a)) { fail(a); return }
            // Only the fixture answer can appear; never expose wire IDs or payload JSON.
            if (result.text != FIXTURE_ANSWER) { fail(a); return }
            render(a, SyntheticContextStep.Answer, answer = result.text)
            a.clear(); attempt = null // authority is exhausted; Answer cannot dispatch again
        } catch (ce: CancellationException) { fail(a); throw ce }
        catch (_: Exception) { fail(a) }
    }

    private class Attempt(private val hostCurrent: () -> Boolean,
                          private val beforeResponse: suspend (String) -> Unit) {
        val live = AtomicBoolean(true)
        private val identity = RenewalIdentity("synthetic-owner", "https://synthetic.invalid", 1)
        private val scope = MessageScope(identity.owner, identity.server, RenewalScope(identity, "fixture-not-a-credential"))
        private val origin = PrivateContextOrigin(identity, Any(), "synthetic-session", 1, PROVIDER)
        private val consent = DeviceContextConsent(scope, "synthetic-device-id-01", { it === scope && current() })
        var preview: DeviceContextConsent.Preview? = null
        var binds = 0; private set
        var uploads = 0; private set
        var questions = 0; private set
        private fun current() = live.get() && hostCurrent()
        private fun gate(callCurrent: () -> Boolean) {
            if (!current() || !callCurrent()) throw CancellationException("Synthetic fixture closed")
        }
        private val context = DeviceContextApi(Json) { path, body, method, captured, device, callCurrent ->
            gate(callCurrent); check(captured === scope && device == null && method == "POST")
            val obj = Json.parseToJsonElement(checkNotNull(body)) as JsonObject
            val reply = when (path) {
                "/v1/device/context/provider-binding" -> {
                    check(binds == 0 && obj.keys == setOf("provider", "model"))
                    check(obj["provider"] == JsonPrimitive(PROVIDER.providerId) && obj["model"] == JsonPrimitive(PROVIDER.model))
                    binds++; """{"binding_ref":"$BINDING"}"""
                }
                "/v1/device/context" -> {
                    check(binds == 1 && uploads == 0 && obj["binding_ref"] == JsonPrimitive(BINDING))
                    check(obj["share_intent"] == JsonPrimitive(true) && obj["provider"] == JsonPrimitive(PROVIDER.providerId) && obj["model"] == JsonPrimitive(PROVIDER.model))
                    check(visibleTexts(body)?.contains(DeviceContextPayload.REDACTED) == true && !body.contains(FAKE_SECRET))
                    uploads++; """{"ok":true,"ttl_seconds":300,"context_ref":"$RECEIPT"}"""
                }
                else -> error("Unknown synthetic operation")
            }
            beforeResponse(path); gate(callCurrent)
            PrivateDeviceResponse(reply, "no-store")
        }
        private val privateApi = PrivateDeviceQuestionApi(Json) { body, captured, callCurrent ->
            gate(callCurrent); check(captured === scope && uploads == 1 && questions == 0)
            val obj = Json.parseToJsonElement(body) as JsonObject
            check(obj.keys == setOf("provider", "model", "session_id", "messages", "device_context_ref"))
            check(obj["provider"] == JsonPrimitive(PROVIDER.providerId) && obj["model"] == JsonPrimitive(PROVIDER.model) && obj["device_context_ref"] == JsonPrimitive(RECEIPT))
            check(obj["messages"] == JsonArray(listOf(JsonObject(mapOf("role" to JsonPrimitive("user"), "content" to JsonPrimitive(FIXTURE_QUESTION))))))
            questions++; beforeResponse("private-question"); gate(callCurrent)
            PrivateDeviceResponse("""{"reply":"$FIXTURE_ANSWER","message_id":"synthetic-answer","provider":"${PROVIDER.providerId}","model":"${PROVIDER.model}","trace":[],"ephemeral":true,"device_context_used":true}""", "no-store")
        }
        val flow = DeviceContextPrivateFlow(consent, context, privateApi, origin) { origin.takeIf { current() } }
        fun clear() { live.set(false); preview = null; flow.abandon() }
    }

    companion object {
        private const val FIXTURE_PACKAGE = "test.fenver.synthetic"
        internal const val FIXTURE_QUESTION = "这张合成页面显示什么？"
        internal const val FIXTURE_ANSWER = "合成测试页面显示检查已完成；可编辑虚构内容已脱敏。"
        private const val FAKE_SECRET = "SYNTHETIC_SECRET_CANARY_ONLY"
        private val BINDING = "b".repeat(43)
        private val RECEIPT = "r".repeat(43)
        private val PROVIDER = PrivateDeviceProvider("synthetic-provider", "synthetic-model", "本地模拟服务商（不联网）")
        private fun fixedSnapshot() = ContextWindowSnapshot(1, FIXTURE_PACKAGE, "固定合成测试页面",
            listOf(DeviceContextPayload.Node().apply { text = "合成页面：检查已完成" },
                DeviceContextPayload.Node().apply { text = FAKE_SECRET; editable = true; password = true }))
        private fun visibleTexts(raw: String): List<String>? = runCatching {
            val root = Json.parseToJsonElement(raw) as JsonObject
            (root["nodes"] as JsonArray).map { ((it as JsonObject)["text"] as JsonPrimitive).content }
        }.getOrNull()?.takeIf { it.none { text -> text.contains(FAKE_SECRET) } }
    }
}
