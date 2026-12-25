package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.State
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.ReplyTarget
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import androidx.compose.ui.text.input.TextFieldValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

internal data class QuoteOrigin(val identity: RenewalIdentity, val navigation: SessionReadTicket)

internal class ComposerViewModel(private val identity: RenewalIdentity, initialSession: String) : ViewModel() {
    private val selected = mutableStateOf<ConversationDraftBucket<TextFieldValue, AttItem>?>(null)
    private fun createBucket(): ConversationDraftBucket<TextFieldValue, AttItem> {
        val input = mutableStateOf(TextFieldValue(""))
        val rows = mutableStateOf(emptyList<DraftAttachmentRow<AttItem>>())
        return ConversationDraftBucket(
            { input.value }, { input.value = it }, { rows.value }, { rows.value = it },
            { TextFieldValue("") }, TextFieldValue::text, AttItem::id, AttItem::name,
            { it.kind == "image" }, { Prefs.requestIdentity() == identity })
    }
    val composer = ConversationDraftBook(initialSession, ::createBucket,
        { selected.value }, { selected.value = it }, { Prefs.requestIdentity() == identity })
    private val _reply = mutableStateOf<ReplyPresentation<ReplyTarget, QuoteOrigin>?>(null)
    val replyState: State<ReplyPresentation<ReplyTarget, QuoteOrigin>?> = _reply
    val reply = ComposerReplyState<ReplyTarget, MessageScope, QuoteOrigin> { _reply.value = it }
    override fun onCleared() {
        reply.dispose()
        composer.dispose()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore, identity: RenewalIdentity, initialSession: String): ComposerViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == ComposerViewModel::class.java)
                    return ComposerViewModel(identity, initialSession) as T
                }
            })[ComposerViewModel::class.java]
    }
}
