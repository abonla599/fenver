package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.State
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.ReplyTarget
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import androidx.compose.ui.text.input.TextFieldValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

internal data class QuoteOrigin(val identity: RenewalIdentity, val navigation: SessionReadTicket)

internal class ComposerViewModel : ViewModel() {
    private val input = mutableStateOf(TextFieldValue(""))
    private val pending = mutableStateOf(emptyList<AttItem>())
    val composer = ComposerDraftState(
        { input.value }, { input.value = it }, { pending.value }, { pending.value = it },
        { TextFieldValue("") }, TextFieldValue::text, AttItem::id)
    private val _reply = mutableStateOf<ReplyPresentation<ReplyTarget, QuoteOrigin>?>(null)
    val replyState: State<ReplyPresentation<ReplyTarget, QuoteOrigin>?> = _reply
    val reply = ComposerReplyState<ReplyTarget, MessageScope, QuoteOrigin> { _reply.value = it }
    override fun onCleared() {
        reply.dispose()
        composer.dispose()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore): ComposerViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == ComposerViewModel::class.java)
                    return ComposerViewModel() as T
                }
            })[ComposerViewModel::class.java]
    }
}
