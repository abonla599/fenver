package xyz.fenever.assistant.nativeapp

/**
 * An immutable, mount-local reference to a previously revision-checked
 * canonical image. Only a fresh authenticated custom descriptor of exactly
 * the same account/origin/generation and revision can reuse it. Never persist
 * this reference or seed it with picker bytes.
 */
internal class AvatarRevisionImage<T>(
    private val identity: RenewalIdentity,
    private val revision: String,
    private val image: T,
) {
    fun reuse(active: RenewalIdentity, activeRevision: String, custom: Boolean): T? =
        image.takeIf { custom && active == identity && activeRevision == revision }
}
