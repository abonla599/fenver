package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.text.input.TextFieldValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

internal class ComposerViewModel : ViewModel() {
    private val input = mutableStateOf(TextFieldValue(""))
    private val pending = mutableStateOf(emptyList<AttItem>())
    val composer = ComposerDraftState(
        { input.value }, { input.value = it }, { pending.value }, { pending.value = it },
        { TextFieldValue("") }, TextFieldValue::text, AttItem::id)
    override fun onCleared() {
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
