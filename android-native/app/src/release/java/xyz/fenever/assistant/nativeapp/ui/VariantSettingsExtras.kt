package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.Composable
import xyz.fenever.assistant.nativeapp.RenewalIdentity

/** Other build variants have no additional settings destinations or rows. */
@Suppress("UNUSED_PARAMETER")
internal object VariantSettingsExtras {
    fun handles(page: String) = false
    fun title(page: String): String? = null
    @Composable fun Entry(onOpenPage: (String?) -> Unit) = Unit
    @Composable fun Page(routeToken: Any, identity: RenewalIdentity,
                         routeCurrent: () -> Boolean, onClose: () -> Unit) = Unit
}
