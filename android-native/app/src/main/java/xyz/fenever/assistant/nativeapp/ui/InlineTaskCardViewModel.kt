package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal class InlineTaskCardViewModel(val identity: RenewalIdentity) : ViewModel() {
    private val _card = mutableStateOf<TaskCardUi?>(null)
    val cardState: State<TaskCardUi?> = _card
    val cards = InlineTaskCardState(identity) { _card.value = it }
    val actions = InlineTaskCardActions(cards, Api.tasks(identity), Prefs::requestIdentity)

    override fun onCleared() {
        cards.dispose()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore, identity: RenewalIdentity): InlineTaskCardViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == InlineTaskCardViewModel::class.java)
                    return InlineTaskCardViewModel(identity) as T
                }
            })[InlineTaskCardViewModel::class.java].also { check(it.identity == identity) }
    }
}
