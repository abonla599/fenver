package xyz.fenever.assistant.nativeapp

import xyz.fenever.assistant.core.DeviceContextPayload
import java.util.concurrent.atomic.AtomicBoolean

/** Synthetic C3.2 button adapter seam. There is intentionally NO Android
 * AccessibilityService, platform registration, event subscription, actual
 * window acquisition, OS settings launch, or device action in this slice.
 * Public Android APIs cannot establish FLAG_SECURE for arbitrary foreign windows;
 * UNKNOWN must never be treated as a verified non-secure target. */
internal enum class ContextWindowTrust { VERIFIED_NON_SECURE, SECURE, UNKNOWN }
internal enum class ContextWindowKind { APPLICATION, SYSTEM_OR_OVERLAY, UNKNOWN }

/** The future genuine system button callback would create one invocation.
 * Currently only synthetic tests supply it; no platform callback is registered.
 * Consume regardless of outcome, so a repeat cannot read the screen again. */
internal class ContextButtonInvocation(
    val packageName: String, val foreground: Boolean, val kind: ContextWindowKind,
    val trust: ContextWindowTrust, val osPermissionGranted: Boolean,
    val explicitSystemButton: Boolean,
) {
    private val used = AtomicBoolean(false)
    internal fun consume() = used.compareAndSet(false, true)
}

/** A caller-provided ephemeral value, never saved or logged. The raw nodes are
 * accepted only after the button and safety gates, then immediately sanitized
 * by DeviceContextPayload; only the immutable sanitized preview survives. */
internal class ContextWindowSnapshot(val capturedAt: Long, val packageName: String, val title: String,
                                     val nodes: List<DeviceContextPayload.Node>)

/** Captured chat host/selection generation, not the chat messages. */
internal data class PrivateContextOrigin(val identity: RenewalIdentity, val host: Any,
                                         val sessionId: String, val sessionEpoch: Int,
                                         val provider: PrivateDeviceProvider)

/** Minimal isolated one-shot workflow for tests and a future verified adapter.
 * The normal chat UI has no reference to this class. Opt-in starts false;
 * trust proof, explicit preview confirmation and explicit separate question send
 * are distinct steps. Never publish the private answer to general chat history. */
internal class DeviceContextPrivateFlow(
    private val consent: DeviceContextConsent,
    private val contextApi: DeviceContextApi,
    private val privateApi: PrivateDeviceQuestionApi,
    private val origin: PrivateContextOrigin,
    // Future adapter must publish an immutable thread-safe snapshot; transport checks it on IO.
    private val currentOrigin: () -> PrivateContextOrigin?,
) {
    @Volatile private var abandoned = false
    private var receipt: DeviceContextConsent.Receipt? = null
    private var binding: DeviceContextConsent.ProviderBinding? = null

    private fun current(): Boolean {
        val active = currentOrigin() ?: return false
        return !abandoned && active.identity == origin.identity && active.host === origin.host &&
            active.sessionId == origin.sessionId && active.sessionEpoch == origin.sessionEpoch &&
            active.provider == origin.provider && origin.provider.valid() &&
            consent.scope.renewal?.identity == origin.identity && consent.scopeStillCurrent()
    }

    /** Display this exact provider disclosure before preview confirmation, and
     * again before sending the separate current-text private question. */
    val providerDisclosure: String? get() = if (!current() || !consent.routeDisclosureCurrent(origin.provider)) null else
        "本次私密问题会将已预览的脱敏屏幕文字及你输入的问题发送到 ${origin.provider.displayName}（${origin.provider.model}）。" +
            "模型服务商可能保留数据，Fenver 无法控制其保留政策。结果不进入普通聊天历史；不要分享敏感资料。"

    fun optIn(explicitUserIntent: Boolean): Boolean {
        if (!current() || !consent.optIn(explicitUserIntent)) return false
        binding = null; receipt = null
        return true
    }

    /** Obtain exact current route proof BEFORE any disclosure or raw reader.
     * This is a separate explicitly initiated metadata-only request. */
    suspend fun prepareProviderBinding(explicitIntent: Boolean): Boolean {
        if (!current() || !explicitIntent) return false
        binding = null; receipt = null
        val resolved = contextApi.bindProvider(consent, origin.provider, explicitIntent, ::current) ?: return false
        if (!current() || !consent.canPrepareBound(resolved, origin.provider)) { abandon(); return false }
        binding = resolved
        return true
    }

    private fun allowed(proof: ContextButtonInvocation): Boolean {
        val name = proof.packageName
        return proof.explicitSystemButton && proof.osPermissionGranted && proof.foreground &&
            proof.kind == ContextWindowKind.APPLICATION && proof.trust == ContextWindowTrust.VERIFIED_NON_SECURE &&
            name.isNotBlank() && name != "android" && name != "com.android.systemui" &&
            !name.startsWith("xyz.fenever.assistant") && name != DeviceContextPayload.REDACTED &&
            DeviceContextPayload.packageText(name) == name
    }

    /** readOnce is never called for missing/unknown proof, protected/system/own
     * app, stale scope or local opt-out. No polling or background trigger. */
    fun fromExplicitButton(proof: ContextButtonInvocation,
                           readOnce: () -> ContextWindowSnapshot?): DeviceContextConsent.Preview? {
        if (!proof.consume() || !current() || !allowed(proof)) return null
        val exactBinding = binding ?: return null
        if (!consent.canPrepareBound(exactBinding, origin.provider)) { binding = null; return null }
        binding = null; receipt = null
        val raw = try { readOnce() } catch (_: Exception) { null } ?: return null
        if (!current() || raw.packageName != proof.packageName) return null
        return consent.prepare(raw.capturedAt, raw.packageName, raw.title, "accessibility", raw.nodes, exactBinding)
    }

    suspend fun confirmUpload(preview: DeviceContextConsent.Preview, explicitPreviewConfirmation: Boolean): Boolean {
        if (!current()) { abandon(); return false }
        if (preview.provider != origin.provider || preview.bindingCreatedAt == null) return false
        val lease = consent.confirm(preview, explicitPreviewConfirmation) ?: return false
        val result = contextApi.upload(consent, lease, ::current) ?: return false
        if (!current() || !consent.receiptCurrent(result)) { abandon(); return false }
        receipt = result
        return true
    }

    /** Upload alone never asks a model. The explicit question button is the
     * sole private-sync entry, not chat sendNow, relay, retry or recommendations. */
    suspend fun sendQuestion(text: String, explicitOneTimeSend: Boolean): PrivateDeviceAnswer? {
        if (!current()) { abandon(); return null }
        val uploaded = receipt ?: return null
        if (!explicitOneTimeSend || !PrivateDeviceQuestionApi.validQuestion(text)) return null
        // Do not restore this receipt on transport failure or unknown delivery.
        receipt = null
        return privateApi.ask(consent, uploaded, origin.provider, origin.sessionId,
            text, explicitOneTimeSend, ::current)?.takeIf { current() }
    }

    /** Future UI must call this on lifecycle/account/session departure, even if
     * the remote request was already accepted. Local publication is revoked. */
    fun abandon() {
        abandoned = true
        receipt = null; binding = null
        consent.disable()
    }
}
