package xyz.fenever.assistant.nativeapp

import android.graphics.Bitmap
import xyz.fenever.assistant.nativeapp.ui.AvatarPreset

// Standalone JVM fixtures outside Android source sets. Only the controller's
// platform and repository boundaries are substituted.
internal class AvatarDescriptor(val revision: String, val preset_id: String = "moon",
                                val custom: Boolean = true, val editable: Boolean = true)
internal class LoadedAvatar(val descriptor: AvatarDescriptor?, val image: Bitmap? = null,
                            val imageUnavailable: Boolean = false)
internal sealed interface AvatarChoice {
    class Preset(val value: AvatarPreset) : AvatarChoice
    class Photo(val preview: Bitmap) : AvatarChoice
}
internal object Prefs {
    lateinit var active: RenewalIdentity
    val writes = mutableListOf<RenewalIdentity>()
    fun requestIdentity() = active
    fun cachedAvatar(identity: RenewalIdentity): AvatarDescriptor? = null
    fun rememberAvatar(identity: RenewalIdentity, descriptor: AvatarDescriptor) { writes += identity }
}
internal object AvatarRepository {
    lateinit var load: suspend (RenewalIdentity, AvatarRevisionImage<Bitmap>?) -> LoadedAvatar
    lateinit var save: suspend (RenewalIdentity, AvatarChoice) -> LoadedAvatar
}
