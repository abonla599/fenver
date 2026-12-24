package xyz.fenever.assistant.nativeapp

import xyz.fenever.assistant.core.DeviceContextPayload

/** A private, mounted one-shot sharing authority. No screen acquisition, OS
 * permission, background observation or UI lives here. Local opt-in is false
 * on construction and never persists across a mounted authority. All operations
 * refer to the original credential, including the identity generation. */
internal class DeviceContextConsent(
    internal val scope: MessageScope,
    internal val deviceId: String,
    private val scopeCurrent: (MessageScope) -> Boolean = { it.current() },
    private val now: () -> Long = { System.nanoTime() / 1_000_000L },
) {
    internal class Preview internal constructor(
        val json: String,
        internal val createdAt: Long,
        internal val generation: Long,
        internal val provider: PrivateDeviceProvider?,
        internal val bindingCreatedAt: Long?,
    )
    internal class ShareLease internal constructor(internal val preview: Preview)
    internal class Receipt internal constructor(internal val contextRef: String, internal val receivedAt: Long,
                                                internal val provider: PrivateDeviceProvider?)
    internal class BindingLease internal constructor(internal val provider: PrivateDeviceProvider,
        internal val generation: Long, internal val createdAt: Long)
    internal class ProviderBinding internal constructor(internal val lease: BindingLease, internal val ref: String)
    internal class PrivateLease internal constructor(internal val receipt: Receipt, internal val generation: Long)

    private var enabled = false
    private var generation = 0L
    private var revoking = false
    private var pending: Preview? = null
    private var approved: ShareLease? = null
    private var inFlight: ShareLease? = null
    private var received: Receipt? = null
    private var privateInFlight: PrivateLease? = null
    private var bindingInFlight: BindingLease? = null
    private var binding: ProviderBinding? = null
    private val ttlMillis = DeviceContextPayload.TTL_SECONDS * 1000L

    init { require(DeviceContextPayload.validDeviceId(deviceId)) }

    private fun current() = scopeCurrent(scope)
    internal fun scopeStillCurrent(): Boolean = current()
    private fun fresh(since: Long): Boolean = now().let { it >= since && it - since < ttlMillis }

    /** Future explicit UI opt-in. It gives permission to PREPARE a preview only. */
    @Synchronized fun optIn(explicitUserIntent: Boolean): Boolean {
        if (!explicitUserIntent || !current() || !idle()) return false
        generation++
        clearLocked()
        enabled = true
        return true
    }

    /** Disabling immediately invalidates old previews/receipts and queued or
     * in-flight publication. An accepted ambiguous remote upload is never retried. */
    @Synchronized fun disable() {
        enabled = false
        generation++
        clearLocked()
    }

    private fun clearLocked() {
        pending = null
        approved = null
        received = null
        binding = null
    }

    @Synchronized internal fun canPrepare(): Boolean = enabled && current() && idle()

    /** One explicit metadata-only route preflight. No screen nodes are available
     * to this API; its one-shot lease is tied to the current captured origin. */
    @Synchronized internal fun beginBinding(provider: PrivateDeviceProvider, explicit: Boolean): BindingLease? {
        if (!explicit || !provider.valid() || !canPrepare()) return null
        clearLocked()
        return BindingLease(provider, generation, now()).also { bindingInFlight = it }
    }

    @Synchronized internal fun bindingRequestCurrent(lease: BindingLease): Boolean =
        enabled && current() && bindingInFlight === lease && lease.generation == generation && fresh(lease.createdAt)

    @Synchronized internal fun publishBinding(lease: BindingLease, ref: String): ProviderBinding? {
        if (!bindingRequestCurrent(lease) || !validContextRef(ref)) return null
        bindingInFlight = null
        return ProviderBinding(lease, ref).also { binding = it }
    }

    @Synchronized internal fun finishBinding(lease: BindingLease) {
        if (bindingInFlight === lease) bindingInFlight = null
    }

    @Synchronized internal fun canPrepareBound(expected: ProviderBinding, provider: PrivateDeviceProvider): Boolean =
        canPrepare() && binding === expected && expected.lease.provider == provider &&
            expected.lease.generation == generation && fresh(expected.lease.createdAt)

    @Synchronized internal fun routeDisclosureCurrent(provider: PrivateDeviceProvider): Boolean {
        if (!enabled || !current()) return false
        if (binding?.let { canPrepareBound(it, provider) } == true) return true
        if (listOfNotNull(pending, approved?.preview, inFlight?.preview).any {
                it.provider == provider && it.generation == generation && previewFresh(it) }) return true
        if (received?.let { it.provider == provider && receiptCurrent(it) } == true) return true
        return privateInFlight?.let { it.receipt.provider == provider && privateCurrent(it) } == true
    }

    /** Only current opt-in may create an immutable sanitized preview from data
     * passed by a future explicit caller. Nothing is sent at preview time. */
    @Synchronized fun prepare(capturedAt: Long, pkg: String, title: String, permission: String,
                              nodes: List<DeviceContextPayload.Node>, expectedBinding: ProviderBinding? = null): Preview? {
        if (permission != "accessibility" || !canPrepare()) return null
        if (expectedBinding != null && !canPrepareBound(expectedBinding, expectedBinding.lease.provider)) return null
        val provider = expectedBinding?.lease?.provider
        val boundAt = expectedBinding?.lease?.createdAt
        clearLocked() // The binding is consumed by this one preview; no reuse on failure.
        val built = DeviceContextPayload.build(deviceId, capturedAt, pkg, title, permission, nodes, true,
            provider?.providerId, provider?.model, expectedBinding?.ref)
        if (!built.ok || !current()) return null
        return Preview(built.json, now(), generation, provider, boundAt).also { pending = it }
    }

    /** Only the exact preview object presented to the user may be confirmed. */
    @Synchronized fun confirm(preview: Preview, explicitUserConfirmation: Boolean): ShareLease? {
        if (!enabled || !current() || pending !== preview || !previewFresh(preview)) return null
        pending = null
        if (!explicitUserConfirmation) return null
        return ShareLease(preview).also { approved = it }
    }

    private fun previewFresh(preview: Preview) = fresh(preview.createdAt) &&
        (preview.bindingCreatedAt == null || fresh(preview.bindingCreatedAt))

    /** Claim once, before transport. Failure/unknown delivery consumes this lease. */
    @Synchronized internal fun claim(lease: ShareLease): Boolean {
        if (!enabled || !current() || approved !== lease || !idle() || !previewFresh(lease.preview)) return false
        approved = null
        inFlight = lease
        return true
    }

    @Synchronized internal fun uploadCurrent(lease: ShareLease): Boolean =
        enabled && !revoking && inFlight === lease && lease.preview.generation == generation && current() && previewFresh(lease.preview)

    @Synchronized internal fun publish(lease: ShareLease, ref: String): Receipt? {
        if (!uploadCurrent(lease) || !validContextRef(ref)) return null
        inFlight = null
        return Receipt(ref, lease.preview.createdAt, lease.preview.provider).also { received = it }
    }

    @Synchronized internal fun finish(lease: ShareLease) {
        if (inFlight === lease) inFlight = null
    }

    /** A receipt can only enter the dedicated private sync transport once.
     * It never becomes a generic chat payload or a persisted model/history row. */
    @Synchronized internal fun receiptCurrent(expected: Receipt): Boolean =
        enabled && current() && received === expected && fresh(expected.receivedAt)

    @Synchronized internal fun claimPrivateReceipt(expected: Receipt, provider: PrivateDeviceProvider): PrivateLease? {
        if (!receiptCurrent(expected) || !idle() || expected.provider != provider) return null
        received = null
        return PrivateLease(expected, generation).also { privateInFlight = it }
    }

    @Synchronized internal fun privateCurrent(lease: PrivateLease): Boolean =
        enabled && !revoking && privateInFlight === lease && lease.generation == generation &&
            current() && fresh(lease.receipt.receivedAt)

    @Synchronized internal fun finishPrivate(lease: PrivateLease) {
        if (privateInFlight === lease) privateInFlight = null
    }

    /** Do not let disable/re-enable or replacement race an outstanding POST. */
    @Synchronized internal fun idle(): Boolean = inFlight == null && privateInFlight == null && bindingInFlight == null && !revoking

    /** Revoke is explicit and locally disables immediately. If a POST outcome
     * is still outstanding, the caller must await it and explicitly retry revoke.
     * Otherwise a late POST could follow the DELETE and re-create remote state. */
    @Synchronized internal fun beginRevoke(): Boolean {
        disable()
        if (!current() || !idle()) return false
        revoking = true
        return true
    }

    @Synchronized internal fun revocationCurrent(): Boolean = revoking && current()
    @Synchronized internal fun finishRevoke() { revoking = false }

    companion object {
        internal fun validContextRef(raw: String) = raw.length == 43 && raw.all {
            it in 'A'..'Z' || it in 'a'..'z' || it in '0'..'9' || it == '-' || it == '_'
        }
    }
}
