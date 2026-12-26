package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.State
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.ReplyTarget
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.PlainAccountDraft
import xyz.fenever.assistant.nativeapp.accountDraftHandoff
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

internal data class QuoteOrigin(val identity: RenewalIdentity, val navigation: SessionReadTicket)

internal class ComposerViewModel(private val identity: RenewalIdentity, initialSession: String) : ViewModel() {
    // Publish an exact activation, not just the bucket reference. A focus
    // ABA may return to the same bucket within a single frame.
    private val selected = mutableStateOf<DraftEditorActivation<TextFieldValue, AttItem>?>(null)
    private fun createBucket(): ConversationDraftBucket<TextFieldValue, AttItem> {
        val input = mutableStateOf(TextFieldValue(""))
        val rows = mutableStateOf(emptyList<DraftAttachmentRow<AttItem>>())
        return ConversationDraftBucket(
            { input.value }, { input.value = it }, { rows.value }, { rows.value = it },
            { TextFieldValue("") }, TextFieldValue::text, AttItem::id, AttItem::name,
            { it.kind == "image" }, { Prefs.requestIdentity() == identity })
    }
    val composer = ConversationDraftBook(initialSession, ::createBucket,
        { selected.value?.bucket }, { selected.value = DraftEditorActivation(it) }, { Prefs.requestIdentity() == identity })
    private val handoffKey = Prefs.draftAccountKey(identity)
    private val handoffLease = handoffKey?.let { key ->
        composer.restoreOrdinaryDraftValues(accountDraftHandoff.take(key).mapValues { (_, d) ->
            TextFieldValue(d.text, selection = TextRange(d.start, d.end))
        })
        accountDraftHandoff.register(key) {
            if (Prefs.draftAccountKey(identity) != key) emptyMap()
            else composer.ordinaryDraftValues().mapValues { (_, d) ->
                PlainAccountDraft(d.text, d.selection.start, d.selection.end)
            }
        }
    }
    fun captureForAccountAddition() {
        handoffKey?.takeIf { Prefs.draftAccountKey(identity) == it }?.let(accountDraftHandoff::capture)
    }
    private val _reply = mutableStateOf<ReplyPresentation<ReplyTarget, QuoteOrigin>?>(null)
    val replyState: State<ReplyPresentation<ReplyTarget, QuoteOrigin>?> = _reply
    val reply = ComposerReplyState<ReplyTarget, MessageScope, QuoteOrigin> {
        if (it == null) composer.closeReply()
        _reply.value = it
    }
    fun selectReply(target: ReplyTarget, scope: MessageScope, origin: QuoteOrigin): Boolean {
        if (!scope.current() || scope.renewal?.identity != origin.identity ||
            !composer.selectReply(origin.navigation.sessionId, target.message_ref)) return false
        reply.select(target, scope, origin)
        return true
    }
    override fun onCleared() {
        accountDraftHandoff.retire(handoffLease)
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
