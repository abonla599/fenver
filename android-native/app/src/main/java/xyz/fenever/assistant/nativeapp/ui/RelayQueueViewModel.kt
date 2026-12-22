package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateMapOf
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

internal class RelayQueueViewModel : ViewModel() {
    val queue = RelayQueueBuckets(
        mutableStateMapOf<String, List<QueuedMsg>>(), mutableStateMapOf<String, Boolean>(),
        QueuedMsg::id, { it.text.length })
    override fun onCleared() {
        queue.clear()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore): RelayQueueViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == RelayQueueViewModel::class.java)
                    return RelayQueueViewModel() as T
                }
            })[RelayQueueViewModel::class.java]
    }
}
